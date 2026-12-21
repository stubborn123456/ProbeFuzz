"""
minimizer.py — 输入最小化模块（文本 Delta Debugging）

给定一个稳定触发特定 fingerprint 的输入，
通过 delta debugging 算法找到能复现同一 kind+fingerprint 的最短输入。
"""

from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple

from app.models import ExecutionResult
from app.classifier import classify, compute_fingerprint

_INT_TOKEN_RE = re.compile(r"-?\d+")

# Oracle 类型：接收 input_text，返回 ExecutionResult
OracleFn = Callable[[str], ExecutionResult]


def _still_reproduces(
    candidate: str,
    oracle: OracleFn,
    target_kind: str,
    target_fp: str,
) -> Tuple[bool, Optional[ExecutionResult]]:
    """
    运行一次 oracle，判断候选输入是否仍能触发相同 kind+fingerprint。
    返回 (True/False, result)
    """
    result = oracle(candidate)
    kind = classify(result)
    if kind != target_kind:
        return False, result
    fp = compute_fingerprint(kind, result)
    return fp == target_fp, result


def minimize(
    original_input: str,
    oracle: OracleFn,
    target_kind: str,
    target_fp: str,
    budget: int = 30,
    should_stop: Optional[Callable[[], bool]] = None,
) -> Tuple[str, List[dict]]:
    """
    文本 Delta Debugging 最小化器。

    参数
    ----
    original_input : 已知能触发目标 Bug 的原始输入
    oracle         : 执行函数，接收输入文本，返回 ExecutionResult
    target_kind    : 目标 Bug 类型
    target_fp      : 目标 Bug 指纹
    budget         : 最大执行次数

    返回
    ----
    (minimized_input, minimization_log)
    minimization_log: 每步记录 dict
    """
    log: List[dict] = []
    used = 0
    current = original_input

    def try_candidate(candidate: str, step: str) -> bool:
        nonlocal used
        if used >= budget or (should_stop and should_stop()):
            return False
        used += 1
        ok, result = _still_reproduces(candidate, oracle, target_kind, target_fp)
        log.append({
            "step": step,
            "candidate_len": len(candidate),
            "reproduces": ok,
            "budget_used": used,
            "return_code": result.return_code if result else None,
        })
        return ok

    # --- 阶段 1: 数字 token 缩短 ---
    def shorten_numbers(text: str) -> str:
        nonlocal current
        matches = list(_INT_TOKEN_RE.finditer(text))
        result_text = text
        for m in reversed(matches):  # 从后往前避免偏移错误
            num_str = m.group()
            while len(num_str) > 1 and used < budget and not (should_stop and should_stop()):
                shorter = num_str[:-1]  # 删除最后一位
                candidate = result_text[:m.start()] + shorter + result_text[m.start() + len(num_str):]
                if try_candidate(candidate, f"shorten_number:{num_str}->{shorter}"):
                    result_text = candidate
                    num_str = shorter
                else:
                    break
        return result_text

    current = shorten_numbers(current)
    if used >= budget:
        return current, log

    # --- 阶段 2: Delta Debugging (行级 + 字符级) ---
    def dd_minimize(text: str) -> str:
        nonlocal current
        n = 2  # 初始分块数
        while text and used < budget and not (should_stop and should_stop()):
            chars = list(text)
            chunk_size = max(1, len(chars) // n)
            improved = False
            i = 0
            while i < len(chars) and used < budget and not (should_stop and should_stop()):
                # 尝试删除 chars[i:i+chunk_size]
                candidate = "".join(chars[:i] + chars[i + chunk_size:])
                if candidate == text:
                    i += chunk_size
                    continue
                if try_candidate(candidate, f"dd_delete[{i}:{i+chunk_size}]"):
                    chars = list(candidate)
                    text = candidate
                    improved = True
                    # 不移动 i，继续尝试同位置
                else:
                    i += chunk_size

            if not improved:
                if chunk_size == 1:
                    break  # 已到字符级且无改进，退出
                n = min(n * 2, len(text))  # 增加分块数
        return text

    current = dd_minimize(current)

    return current, log
