"""
ProbeFuzz 核心数据结构
所有 dataclass 均可序列化为 JSON
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Optional


# ---------------------------------------------------------------------------
# 序列化辅助
# ---------------------------------------------------------------------------

def _path_default(obj):
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def to_json(obj) -> str:
    """将 dataclass 序列化为 JSON 字符串（支持 Path 类型）。"""
    return json.dumps(asdict(obj), default=_path_default, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# TargetSpec
# ---------------------------------------------------------------------------

@dataclass
class TargetSpec:
    """描述一个待测目标程序的完整规格。"""
    target_dir: Path
    entry_path: Path
    entry_kind: str          # "exe" | "python" | "batch"
    input_mode: str          # "stdin" | "argv" | "gui"
    fixed_args: List[str] = field(default_factory=list)

    def __post_init__(self):
        self.target_dir = Path(self.target_dir)
        self.entry_path = Path(self.entry_path)
        assert self.entry_kind in ("exe", "python", "batch"), \
            f"entry_kind must be exe/python/batch, got {self.entry_kind!r}"
        assert self.input_mode in ("stdin", "argv", "gui"), \
            f"input_mode must be stdin/argv/gui, got {self.input_mode!r}"

    @classmethod
    def from_dict(cls, d: dict) -> "TargetSpec":
        return cls(
            target_dir=Path(d["target_dir"]),
            entry_path=Path(d["entry_path"]),
            entry_kind=d["entry_kind"],
            input_mode=d["input_mode"],
            fixed_args=d.get("fixed_args", []),
        )


# ---------------------------------------------------------------------------
# CampaignConfig
# ---------------------------------------------------------------------------

@dataclass
class CampaignConfig:
    """控制一次模糊测试 Campaign 的所有参数。"""
    max_cases: int = 200
    timeout_seconds: float = 5.0
    max_input_bytes: int = 4096
    random_seed: int = 42
    confirm_runs: int = 2           # 首次发现后额外验证次数
    minimize_budget: int = 30       # 最小化最多执行次数
    keep_normal_artifacts: bool = False
    seed_inputs: List[str] = field(default_factory=list)

    def __post_init__(self):
        assert self.max_cases > 0
        assert self.timeout_seconds > 0
        assert self.max_input_bytes > 0
        assert self.confirm_runs >= 0
        if not isinstance(self.seed_inputs, list) or len(self.seed_inputs) > 32:
            raise ValueError("最多允许 32 个文本种子")
        for seed in self.seed_inputs:
            if not isinstance(seed, str):
                raise ValueError("种子必须是 UTF-8 文本")
            try:
                size = len(seed.encode("utf-8"))
            except UnicodeEncodeError as exc:
                raise ValueError("种子必须是有效的 UTF-8 文本") from exc
            if size > self.max_input_bytes:
                raise ValueError(f"单个种子不能超过 {self.max_input_bytes} 字节")

    @classmethod
    def from_dict(cls, d: dict) -> "CampaignConfig":
        return cls(
            max_cases=int(d.get("max_cases", 200)),
            timeout_seconds=float(d.get("timeout_seconds", 5.0)),
            max_input_bytes=int(d.get("max_input_bytes", 4096)),
            random_seed=int(d.get("random_seed", 42)),
            confirm_runs=int(d.get("confirm_runs", 2)),
            minimize_budget=int(d.get("minimize_budget", 30)),
            keep_normal_artifacts=bool(d.get("keep_normal_artifacts", False)),
            seed_inputs=d.get("seed_inputs", []),
        )


# ---------------------------------------------------------------------------
# ExecutionResult
# ---------------------------------------------------------------------------

@dataclass
class ExecutionResult:
    """记录单次目标程序执行的完整结果。"""
    case_id: int
    input_text: str
    command: List[str]
    started_at: str             # ISO 8601
    duration_ms: int
    return_code: Optional[int]
    stdout: str
    stderr: str
    timed_out: bool
    terminated_process_tree: bool
    cancelled: bool = False
    launch_error: Optional[str] = None

    @classmethod
    def from_dict(cls, d: dict) -> "ExecutionResult":
        return cls(
            case_id=d["case_id"],
            input_text=d["input_text"],
            command=d["command"],
            started_at=d["started_at"],
            duration_ms=d["duration_ms"],
            return_code=d.get("return_code"),
            stdout=d["stdout"],
            stderr=d["stderr"],
            timed_out=d["timed_out"],
            terminated_process_tree=d["terminated_process_tree"],
            cancelled=d.get("cancelled", False),
            launch_error=d.get("launch_error"),
        )


# ---------------------------------------------------------------------------
# Finding
# ---------------------------------------------------------------------------

@dataclass
class Finding:
    """记录一个已发现的 Bug（稳定或 flaky）。"""
    finding_id: str
    kind: str                   # "crash" | "unhandled_exception" | "timeout"
    fingerprint: str
    title: str
    original_input: str
    minimized_input: Optional[str]
    occurrence_count: int
    confirmation_count: int
    first_case_id: int
    first_result: ExecutionResult
    reproduction_result: Optional[ExecutionResult]
    is_confirmed: bool = True   # False → flaky

    @classmethod
    def from_dict(cls, d: dict) -> "Finding":
        return cls(
            finding_id=d["finding_id"],
            kind=d["kind"],
            fingerprint=d["fingerprint"],
            title=d["title"],
            original_input=d["original_input"],
            minimized_input=d.get("minimized_input"),
            occurrence_count=d["occurrence_count"],
            confirmation_count=d["confirmation_count"],
            first_case_id=d["first_case_id"],
            first_result=ExecutionResult.from_dict(d["first_result"]),
            reproduction_result=(
                ExecutionResult.from_dict(d["reproduction_result"])
                if d.get("reproduction_result") else None
            ),
            is_confirmed=d.get("is_confirmed", True),
        )
