"""
test_minimizer.py — 最小化模块单元测试（使用模拟执行器）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.minimizer import minimize
from app.models import ExecutionResult


def _make_result(input_text: str, triggers: bool) -> ExecutionResult:
    """构造一个模拟 ExecutionResult。triggers=True 表示触发目标 Bug。"""
    return ExecutionResult(
        case_id=0,
        input_text=input_text,
        command=["mock"],
        started_at="2024-01-01T00:00:00Z",
        duration_ms=1,
        return_code=1 if triggers else 0,
        stdout="",
        stderr="OverflowError: test\nTraceback (most recent call last):\nOverflowError: test" if triggers else "",
        timed_out=False,
        terminated_process_tree=False,
    )


TARGET_KIND = "unhandled_exception"
# 先用真实 classifier 计算 fingerprint
from app.classifier import compute_fingerprint, classify

_TRIGGER_RESULT = _make_result("parse --limit 2147483648", triggers=True)
TARGET_FP = compute_fingerprint(
    classify(_TRIGGER_RESULT),
    _TRIGGER_RESULT
)


def oracle_trigger_on_large_number(input_text: str) -> ExecutionResult:
    """如果输入包含大数字就触发 Bug，否则正常。"""
    import re
    nums = [int(m) for m in re.findall(r'\d+', input_text)]
    triggers = any(n > 2147483647 for n in nums)
    return _make_result(input_text, triggers)


# ── 最小化器能缩短输入 ──
def test_minimizer_shortens_input():
    original = "parse --limit 9999999999 extra padding text aaa bbb ccc"
    minimized, log = minimize(
        original_input=original,
        oracle=oracle_trigger_on_large_number,
        target_kind=TARGET_KIND,
        target_fp=TARGET_FP,
        budget=50,
    )
    assert len(minimized) <= len(original)
    assert "9999999999" in minimized or any(int(m) > 2147483647 for m in __import__('re').findall(r'\d+', minimized))


# ── 最小化只接受相同指纹 ──
def test_minimizer_only_accepts_same_fingerprint():
    def strict_oracle(text: str) -> ExecutionResult:
        # 只有完全包含原始关键词才触发
        triggers = "TRIGGER" in text
        return _make_result(text, triggers)

    original = "TRIGGER some extra words"
    # 对这个 oracle，先确认 fingerprint
    r0 = strict_oracle(original)
    k0 = classify(r0)
    fp0 = compute_fingerprint(k0, r0)

    minimized, log = minimize(
        original_input=original,
        oracle=strict_oracle,
        target_kind=k0,
        target_fp=fp0,
        budget=30,
    )
    # 最小化结果必须仍包含 TRIGGER
    assert "TRIGGER" in minimized


# ── 达到预算后正常停止 ──
def test_minimizer_stops_at_budget():
    call_count = [0]

    def counting_oracle(text: str) -> ExecutionResult:
        call_count[0] += 1
        return _make_result(text, True)

    original = "x" * 100
    r0 = counting_oracle(original)
    k0 = classify(r0)
    fp0 = compute_fingerprint(k0, r0)

    minimize(
        original_input=original,
        oracle=counting_oracle,
        target_kind=k0,
        target_fp=fp0,
        budget=10,
    )
    # 调用次数不超过 budget+1（初始确认1次）
    assert call_count[0] <= 12


# ── 日志格式正确 ──
def test_minimizer_returns_log():
    original = "parse --limit 9999999999"
    _, log = minimize(
        original_input=original,
        oracle=oracle_trigger_on_large_number,
        target_kind=TARGET_KIND,
        target_fp=TARGET_FP,
        budget=20,
    )
    assert isinstance(log, list)
    for entry in log:
        assert "step" in entry
        assert "reproduces" in entry
        assert "budget_used" in entry
