"""
campaign.py — 模糊测试主循环

在后台线程中运行，依次执行：选种子 → 变异 → 执行 → 分类 → 入库 → 保存。
支持停止标志，首次异常后做额外确认，稳定结果生成 Finding，不稳定记为 flaky。
"""

from __future__ import annotations

import random
import threading
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from app.classifier import classify, compute_fingerprint, make_title
from app.corpus import Corpus
from app.executor import run_target
from app.minimizer import minimize
from app.models import (
    CampaignConfig,
    ExecutionResult,
    Finding,
    TargetSpec,
)
from app.mutation import DEFAULT_SEEDS, mutate
from app.storage import RunStorage
from app.discovery import build_command
from app.reporter import generate_finding_report, generate_summary_report


# ---------------------------------------------------------------------------
# 回调类型
# ---------------------------------------------------------------------------
LogCallback = Callable[[str], None]
FindingCallback = Callable[[Finding], None]
StateCallback = Callable[[str], None]       # 状态机通知
ProgressCallback = Callable[[int, int], None]  # (current, total)


class Campaign:
    """
    一次完整的模糊测试 Campaign。

    状态机：
      idle → preparing → running → confirming → minimizing → finished
                                → stopping → stopped
                                → failed
    """

    def __init__(
        self,
        target: TargetSpec,
        config: CampaignConfig,
        storage: RunStorage,
        on_log: Optional[LogCallback] = None,
        on_finding: Optional[FindingCallback] = None,
        on_state: Optional[StateCallback] = None,
        on_progress: Optional[ProgressCallback] = None,
    ):
        self.target = target
        self.config = config
        self.storage = storage

        self._on_log = on_log or (lambda msg: print(msg))
        self._on_finding = on_finding or (lambda f: None)
        self._on_state = on_state or (lambda s: None)
        self._on_progress = on_progress or (lambda c, t: None)

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state = "idle"

        # 运行时状态
        self._rng = random.Random(config.random_seed)
        self._corpus = Corpus()
        self._case_counter = 0
        self._mutation_counter = 0
        self._program_errors: List[dict] = []
        self._finding_counter = 0

        # fingerprint → {count, confirmed}  用于追踪 flaky
        self._pending: Dict[str, dict] = {}

    # ------------------------------------------------------------------
    # 公共接口
    # ------------------------------------------------------------------

    def start(self):
        """在后台线程启动 Campaign。"""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """请求停止，不删除已有数据。"""
        self._stop_event.set()
        self._set_state("stopping")

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # ------------------------------------------------------------------
    # 内部：状态机
    # ------------------------------------------------------------------

    def _set_state(self, state: str):
        self._state = state
        self._on_state(state)

    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self._on_log(f"[{ts}] {msg}")

    # ------------------------------------------------------------------
    # 内部：主循环
    # ------------------------------------------------------------------

    def _run(self):
        try:
            self._set_state("preparing")
            self._prepare()
            self._set_state("running")
            self._main_loop()
        except Exception as exc:
            self._log(f"[ERROR] Campaign 崩溃: {exc}")
            try:
                self._save_summary(status="failed", error=str(exc))
                generate_summary_report(self.storage, self.storage.all_findings(), self._mutation_counter, len(self._corpus), self._program_errors)
            except Exception as report_exc:
                self._log(f"[ERROR] 保存失败报告失败: {report_exc}")
            self._set_state("failed")
            return

        try:
            self._save_summary(status="stopped" if self._stop_event.is_set() else "finished")
            generate_summary_report(self.storage, self.storage.all_findings(), self._mutation_counter, len(self._corpus), self._program_errors)
            self._log("Campaign 完成。")
            self._set_state("stopped" if self._stop_event.is_set() else "finished")
        except Exception as exc:
            self._log(f"[ERROR] 保存报告失败: {exc}")
            self._set_state("failed")

    def _prepare(self):
        """初始化语料库，保存 campaign 元信息。"""
        self._corpus.add_seeds(self.config.seed_inputs or DEFAULT_SEEDS)
        self._log(f"语料库初始化完成，共 {len(self._corpus)} 个种子。")
        self.storage.save_campaign(self.target, self.config)
        self.storage.save_corpus(self._corpus.to_list())
        self._log(f"运行目录: {self.storage.run_dir}")

    def _build_oracle(self, case_id_offset: int = 0):
        """构建一个 oracle 函数供最小化器使用。"""
        def oracle(input_text: str) -> ExecutionResult:
            return self._execute_one(input_text, phase="minimization")
        return oracle

    def _execute_one(self, input_text: str, *, phase: str = "mutation", mutation_info: Optional[dict] = None) -> ExecutionResult:
        """执行一次测试，保存案例，更新计数。"""
        self._case_counter += 1
        cmd = build_command(
            self.target.entry_path,
            self.target.entry_kind,
            self.target.fixed_args,
        )
        result = run_target(
            case_id=self._case_counter,
            input_text=input_text,
            command=cmd,
            input_mode=self.target.input_mode,
            timeout_seconds=self.config.timeout_seconds,
            work_dir=self.target.entry_path.parent,
            cancel_event=self._stop_event,
        )
        classification = "cancelled" if result.cancelled else ("launch_error" if result.launch_error else classify(result))
        self.storage.append_case(result, mutation_info, phase=phase, classification=classification)
        if result.launch_error:
            self._program_errors.append({"case_id": result.case_id, "return_code": None, "stderr": result.stderr})
            raise RuntimeError(f"无法启动目标: {result.launch_error}")
        return result

    def _main_loop(self):
        config = self.config

        for i in range(config.max_cases):
            if self._stop_event.is_set():
                break

            # 进度回调
            self._on_progress(i + 1, config.max_cases)

            # 1. 从语料库选种子
            entry = self._corpus.sample(self._rng)
            seed_text = entry.input_text if entry else ""

            # 2. 变异
            mutated, op_name = mutate(
                seed_text,
                self._rng,
                config.max_input_bytes,
            )

            mutation_info = {
                "case_id": self._case_counter + 1,
                "parent_case_id": entry.source_case_id if entry else -1,
                "seed_input": seed_text,
                "mutation": op_name,
                "input": mutated,
            }

            # 3. 执行
            result = self._execute_one(mutated, mutation_info=mutation_info)
            self._mutation_counter += 1
            if result.cancelled or self._stop_event.is_set():
                break

            # 4. 分类
            kind = classify(result)
            self._log(
                f"Case #{result.case_id} [{op_name}] "
                f"→ {kind} (rc={result.return_code}, {result.duration_ms}ms) input={mutated!r}"
            )

            # 5. 正常行为 → 尝试加入语料库
            if kind == "normal":
                added = self._corpus.try_add(
                    mutated, result,
                    generation=(entry.generation + 1 if entry else 1),
                )
                if added:
                    self._log(f"  新行为指纹，已加入语料库（共 {len(self._corpus)} 条）")
                self.storage.save_corpus(self._corpus.to_list())
                continue

            if kind == "program_error":
                # 普通非零退出，记录日志但不加入 Bug 列表
                self._program_errors.append({"case_id": result.case_id, "return_code": result.return_code, "stderr": result.stderr})
                continue

            # 6. 发现疑似 Bug → 验证
            fp = compute_fingerprint(kind, result)
            self._set_state("confirming")
            self._handle_potential_bug(kind, fp, mutated, result)
            if not self._stop_event.is_set():
                self._set_state("running")

    def _handle_potential_bug(
        self,
        kind: str,
        fp: str,
        input_text: str,
        first_result: ExecutionResult,
    ):
        """
        对疑似 Bug 进行稳定性验证：
        - 至少 2 次（含首次）得到相同 kind+fp → 稳定 Bug
        - 否则标为 flaky
        """
        # 检查是否已有此指纹的 Finding
        existing = self.storage.get_finding(fp)
        if existing:
            existing.occurrence_count += 1
            if not existing.is_confirmed:
                existing.confirmation_count += 1
                existing.reproduction_result = first_result
                if existing.confirmation_count >= 2:
                    existing.is_confirmed = True
                    self._set_state("minimizing")
                    min_input, min_log = self._minimize_finding(existing, input_text)
                    existing.minimized_input = min_input
                    self.storage.save_minimization_log(existing.finding_id, min_log)
            self.storage.upsert_finding(existing)
            self.storage.save_finding_artifacts(existing)
            generate_finding_report(existing, self.storage.get_finding_dir(existing.finding_id))
            self._on_finding(existing)
            self._log(f"  已知 Bug（{fp[:40]}...），出现次数 +1 = {existing.occurrence_count}")
            return

        # 额外验证
        confirmed_results: List[ExecutionResult] = [first_result]
        for _ in range(self.config.confirm_runs):
            if self._stop_event.is_set():
                break
            verify_result = self._execute_one(input_text, phase="confirmation")
            if verify_result.cancelled or self._stop_event.is_set():
                break
            v_kind = classify(verify_result)
            v_fp = compute_fingerprint(v_kind, verify_result) if v_kind not in ("normal", "program_error") else ""
            if v_kind == kind and v_fp == fp:
                confirmed_results.append(verify_result)

        self._log(
            f"  验证结果: {len(confirmed_results)}/{self.config.confirm_runs + 1} 次复现"
        )

        is_confirmed = len(confirmed_results) >= 2
        reproduction_result = confirmed_results[-1] if len(confirmed_results) > 1 else None

        self._finding_counter += 1
        finding_id = f"finding-{self._finding_counter:03d}"
        title = make_title(kind, first_result)

        finding = Finding(
            finding_id=finding_id,
            kind=kind,
            fingerprint=fp,
            title=title,
            original_input=input_text,
            minimized_input=None,
            occurrence_count=1,
            confirmation_count=len(confirmed_results),
            first_case_id=first_result.case_id,
            first_result=first_result,
            reproduction_result=reproduction_result,
            is_confirmed=is_confirmed,
        )

        if is_confirmed and not self._stop_event.is_set():
            self._log(f"  [CONFIRMED] Stable Bug: {title}")
            # 最小化
            self._set_state("minimizing")
            min_input, min_log = self._minimize_finding(finding)
            finding.minimized_input = min_input
            self.storage.save_minimization_log(finding_id, min_log)
            self._log(f"  Minimized: {repr(min_input)[:80]}")
        elif not is_confirmed:
            self._log(f"  [FLAKY] Bug: {title} ({len(confirmed_results)} reproductions)")
            finding.is_confirmed = False

        self.storage.upsert_finding(finding)
        self.storage.save_finding_artifacts(finding)
        generate_finding_report(finding, self.storage.get_finding_dir(finding.finding_id))
        self._on_finding(finding)

    def _minimize_finding(self, finding: Finding, input_text: Optional[str] = None):
        """对 Finding 的输入进行最小化。"""
        oracle = self._build_oracle()
        return minimize(
            original_input=finding.original_input if input_text is None else input_text,
            oracle=oracle,
            target_kind=finding.kind,
            target_fp=finding.fingerprint,
            budget=self.config.minimize_budget,
            should_stop=self._stop_event.is_set,
        )

    def _save_summary(self, *, status=None, error=None):
        """保存最终摘要 JSON。"""
        all_findings = self.storage.all_findings()
        confirmed = [f for f in all_findings if f.is_confirmed]
        flaky = [f for f in all_findings if not f.is_confirmed]
        data = {
            "run_id": self.storage.run_id,
            "status": status,
            "error": error,
            "total_cases": self._mutation_counter,
            "total_executions": self._case_counter,
            "total_findings": len(all_findings),
            "confirmed_findings": len(confirmed),
            "flaky_findings": len(flaky),
            "program_errors": self._program_errors,
            "corpus_size": len(self._corpus),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
        self.storage.save_summary(data)
