"""
storage.py — 持久化存储模块

负责管理运行目录（data/runs/<run_id>/），写入 campaign.json、cases.jsonl、
findings.json、corpus.json 等文件，保证原子性（数据不因崩溃丢失）。
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.models import ExecutionResult, Finding, CampaignConfig, TargetSpec


def _path_default(obj):
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def _dumps(obj: Any) -> str:
    return json.dumps(obj, default=_path_default, ensure_ascii=False, indent=2)


def _dump_line(obj: Any) -> str:
    """单行 JSON（用于 jsonl）。"""
    return json.dumps(obj, default=_path_default, ensure_ascii=False)


class RunStorage:
    """管理单次运行的文件系统存储。"""

    def __init__(self, runs_root: Path, run_id: Optional[str] = None):
        runs_root.mkdir(parents=True, exist_ok=True)
        if run_id is None:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            run_id = f"run-{ts}"
        self.run_id = run_id
        self.run_dir = runs_root / run_id
        self.run_dir.mkdir(parents=True, exist_ok=False)

        self._cases_path = self.run_dir / "cases.jsonl"
        self._findings_path = self.run_dir / "findings.json"
        self._corpus_path = self.run_dir / "corpus.json"
        self._campaign_path = self.run_dir / "campaign.json"
        self._summary_json_path = self.run_dir / "summary.json"

        # findings: fingerprint → Finding
        self._findings: Dict[str, Finding] = {}
        self._cases_path.touch()
        self._write_json(self._findings_path, [])
        self._write_json(self._corpus_path, [])

    # ------------------------------------------------------------------
    # campaign.json
    # ------------------------------------------------------------------

    def save_campaign(
        self,
        target: TargetSpec,
        config: CampaignConfig,
        extra: Optional[dict] = None,
    ):
        """保存 campaign 元信息。"""
        data = {
            "run_id": self.run_id,
            "target": asdict(target),
            "config": asdict(config),
        }
        if extra:
            data.update(extra)
        self._write_json(self._campaign_path, data)

    # ------------------------------------------------------------------
    # cases.jsonl — 逐行追加，不因崩溃丢失已有数据
    # ------------------------------------------------------------------

    def append_case(self, result: ExecutionResult, mutation_info: Optional[dict] = None, *, phase: str = "mutation", classification: Optional[str] = None):
        """追加一个测试用例到 cases.jsonl。"""
        record = asdict(result)
        record["phase"] = phase
        record["classification"] = classification
        if mutation_info:
            record["mutation_info"] = mutation_info
        line = _dump_line(record) + "\n"
        with open(self._cases_path, "a", encoding="utf-8") as f:
            f.write(line)

    # ------------------------------------------------------------------
    # findings.json
    # ------------------------------------------------------------------

    def upsert_finding(self, finding: Finding):
        """添加或更新一个 Finding，保存到磁盘。"""
        self._findings[finding.fingerprint] = finding
        self._flush_findings()

    def get_finding(self, fingerprint: str) -> Optional[Finding]:
        return self._findings.get(fingerprint)

    def all_findings(self) -> List[Finding]:
        return list(self._findings.values())

    def _flush_findings(self):
        data = [asdict(f) for f in self._findings.values()]
        self._write_json(self._findings_path, data)

    # ------------------------------------------------------------------
    # finding artifact 目录
    # ------------------------------------------------------------------

    def get_finding_dir(self, finding_id: str) -> Path:
        d = self.run_dir / "findings" / finding_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_finding_artifacts(self, finding: Finding):
        """保存 Finding 的所有工件文件到独立目录。"""
        fd = self.get_finding_dir(finding.finding_id)

        (fd / "original_input.txt").write_text(
            finding.original_input, encoding="utf-8"
        )
        if finding.minimized_input is not None:
            (fd / "minimized_input.txt").write_text(
                finding.minimized_input, encoding="utf-8"
            )
        # reproduce_command
        def ps_quote(value: str) -> str:
            return "'" + value.replace("'", "''") + "'"
        code_dir = Path(__file__).resolve().parent.parent
        script = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from app.replay import replay_finding; r=replay_finding(Path(sys.argv[2])); print(r['status'])"
        (fd / "reproduce_command.txt").write_text(
            "& " + " ".join(ps_quote(s) for s in (sys.executable, "-c", script, str(code_dir), str(fd))),
            encoding="utf-8",
        )
        # stdout / stderr
        (fd / "first_stdout.txt").write_text(
            finding.first_result.stdout, encoding="utf-8"
        )
        (fd / "first_stderr.txt").write_text(
            finding.first_result.stderr, encoding="utf-8"
        )
        if finding.reproduction_result:
            (fd / "confirmed_stdout.txt").write_text(
                finding.reproduction_result.stdout, encoding="utf-8"
            )
            (fd / "confirmed_stderr.txt").write_text(
                finding.reproduction_result.stderr, encoding="utf-8"
            )
        # metadata.json
        meta = asdict(finding)
        if self._campaign_path.exists():
            campaign = json.loads(self._campaign_path.read_text(encoding="utf-8"))
            meta["target"] = campaign["target"]
            meta["config"] = campaign["config"]
        self._write_json(fd / "metadata.json", meta)

    def save_minimization_log(self, finding_id: str, log: List[dict]):
        fd = self.get_finding_dir(finding_id)
        self._write_json(fd / "minimization.json", log)

    # ------------------------------------------------------------------
    # corpus.json
    # ------------------------------------------------------------------

    def save_corpus(self, corpus_data: List[dict]):
        self._write_json(self._corpus_path, corpus_data)

    # ------------------------------------------------------------------
    # summary.json
    # ------------------------------------------------------------------

    def save_summary(self, data: dict):
        self._write_json(self._summary_json_path, data)

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------

    def _write_json(self, path: Path, data: Any):
        """原子写入：先写临时文件再 rename，防止写入中途崩溃导致文件损坏。"""
        tmp = path.with_suffix(".tmp")
        tmp.write_text(_dumps(data), encoding="utf-8")
        os.replace(tmp, path)
