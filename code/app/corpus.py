"""
corpus.py — 轻量行为引导语料库

不做覆盖率插桩，通过"行为指纹"决定是否将正常执行的输入加入语料库。
语料库上限 100 条，超出后按淘汰规则删除。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
import math

from app.models import ExecutionResult

CORPUS_MAX = 100

# stdout/stderr 长度区间分级
def _len_bucket(n: int) -> str:
    if n == 0:
        return "0"
    elif n <= 128:
        return "1-128"
    elif n <= 1024:
        return "129-1024"
    elif n <= 8192:
        return "1025-8192"
    else:
        return "8193+"


def _time_bucket(ms: int) -> str:
    if ms <= 100:
        return "0-100ms"
    elif ms <= 500:
        return "101-500ms"
    elif ms <= 2000:
        return "501-2000ms"
    else:
        return "2001+ms"


def compute_behavior_fingerprint(result: ExecutionResult) -> str:
    """
    为一次正常执行生成行为指纹：
    exit=<rc>|stderr=<0/1>|stdout=<bucket>|stderr_len=<bucket>|time=<bucket>
    """
    rc = result.return_code if result.return_code is not None else "None"
    has_stderr = "1" if result.stderr.strip() else "0"
    stdout_bucket = _len_bucket(len(result.stdout))
    stderr_bucket = _len_bucket(len(result.stderr))
    time_bucket = _time_bucket(result.duration_ms)
    return (
        f"exit={rc}|stderr={has_stderr}"
        f"|stdout={stdout_bucket}|stderr_len={stderr_bucket}"
        f"|time={time_bucket}"
    )


@dataclass
class CorpusEntry:
    """语料库中的一个条目。"""
    input_text: str
    behavior_fp: str
    generation: int = 0        # 距离初始种子的变异代数
    source_case_id: int = -1
    duration_ms: int = 0


@dataclass
class Corpus:
    """轻量行为引导语料库。"""
    _entries: List[CorpusEntry] = field(default_factory=list)
    _seen_fps: set = field(default_factory=set)

    def add_seeds(self, seeds: List[str]):
        """添加初始种子（generation=0）。"""
        for s in seeds:
            entry = CorpusEntry(
                input_text=s,
                behavior_fp="seed",
                generation=0,
                source_case_id=-1,
            )
            self._entries.append(entry)
            # 种子的 fp 不加入 _seen_fps，允许后续正常输入覆盖

    def try_add(
        self,
        input_text: str,
        result: ExecutionResult,
        generation: int = 1,
    ) -> bool:
        """
        若行为指纹是新的则加入语料库，返回 True（加入）/ False（已知行为）。
        超出上限后按淘汰规则删除最低优先级条目。
        """
        fp = compute_behavior_fingerprint(result)
        if fp in self._seen_fps:
            return False

        self._seen_fps.add(fp)
        entry = CorpusEntry(
            input_text=input_text,
            behavior_fp=fp,
            generation=generation,
            source_case_id=result.case_id,
            duration_ms=result.duration_ms,
        )
        self._entries.append(entry)

        # 超出上限 → 淘汰
        while len(self._entries) > CORPUS_MAX:
            self._evict_one()

        return True

    def _evict_one(self):
        """
        淘汰优先级最低的条目：
        输入越长 → 优先级越低
        generation 越大 → 优先级越低
        同等代数和长度时，优先淘汰执行较慢的输入。
        """
        if not self._entries:
            return
        # 保留 generation=0（初始种子），优先淘汰 generation 大的
        non_seeds = [e for e in self._entries if e.generation > 0]
        if not non_seeds:
            return
        # 按 (generation DESC, len(input) DESC) 排序，淘汰第一个
        victim = max(non_seeds, key=lambda e: (e.generation, len(e.input_text), e.duration_ms))
        self._entries.remove(victim)

    def sample(self, rng) -> Optional[CorpusEntry]:
        """随机选择一个语料库条目。"""
        if not self._entries:
            return None
        return rng.choice(self._entries)

    def __len__(self) -> int:
        return len(self._entries)

    def to_list(self) -> List[dict]:
        """序列化为 JSON 友好的列表。"""
        return [
            {
                "input_text": e.input_text,
                "behavior_fp": e.behavior_fp,
                "generation": e.generation,
                "source_case_id": e.source_case_id,
                "duration_ms": e.duration_ms,
            }
            for e in self._entries
        ]
