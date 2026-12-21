"""
test_classifier.py — 分类器单元测试
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.classifier import classify, compute_fingerprint, normalize_stderr, to_unsigned32_hex
from app.models import ExecutionResult


def make_result(return_code=0, stderr="", stdout="", timed_out=False) -> ExecutionResult:
    return ExecutionResult(
        case_id=1,
        input_text="test",
        command=["python", "target.py"],
        started_at="2024-01-01T00:00:00Z",
        duration_ms=100,
        return_code=return_code,
        stdout=stdout,
        stderr=stderr,
        timed_out=timed_out,
        terminated_process_tree=False,
    )


# ── 0xC0000005 判为 crash ──
def test_access_violation_is_crash():
    # Python 接收到负数退出码（补码）
    rc = -1073741819   # 0xC0000005 的有符号表示
    result = make_result(return_code=rc)
    assert classify(result) == "crash"


def test_crash_code_unsigned():
    assert to_unsigned32_hex(-1073741819) == "0xC0000005"


# ── Python traceback 判为 unhandled_exception ──
def test_python_traceback_is_unhandled_exception():
    stderr = (
        "Traceback (most recent call last):\n"
        "  File \"target.py\", line 5, in <module>\n"
        "OverflowError: limit exceeds INT32_MAX\n"
    )
    result = make_result(return_code=1, stderr=stderr)
    assert classify(result) == "unhandled_exception"


# ── 超时判为 timeout ──
def test_timeout_is_timeout():
    result = make_result(timed_out=True, return_code=None)
    assert classify(result) == "timeout"


# ── 普通 exit(1) 判为 program_error ──
def test_exit_1_is_program_error():
    result = make_result(return_code=1, stderr="usage error")
    assert classify(result) == "program_error"


def test_native_assertion_with_nonzero_exit_is_crash():
    result = make_result(return_code=3, stderr='Assertion failed!\nFile: src/jv_print.c, Line 219\nExpression: 0 && "Invalid value"\n')
    assert classify(result) == "crash"


def test_native_assertion_text_with_success_is_not_crash():
    assert classify(make_result(return_code=0, stderr="Assertion failed!\n")) == "normal"


def test_native_assertion_fingerprint_includes_expression():
    first = make_result(return_code=3, stderr="Assertion failed!\nExpression: first\n")
    second = make_result(return_code=3, stderr="Assertion failed!\nExpression: second\n")
    assert compute_fingerprint("crash", first) != compute_fingerprint("crash", second)


# ── 正常退出判为 normal ──
def test_exit_0_is_normal():
    result = make_result(return_code=0)
    assert classify(result) == "normal"


# ── timeout 优先级最高 ──
def test_timeout_has_highest_priority():
    stderr = "Traceback (most recent call last):\nOverflowError: x"
    result = make_result(return_code=-1073741819, stderr=stderr, timed_out=True)
    assert classify(result) == "timeout"


# ── 崩溃优先于未处理异常 ──
def test_crash_priority_over_unhandled():
    stderr = "Traceback (most recent call last):\nOverflowError: x"
    rc = -1073741819  # 0xC0000005
    result = make_result(return_code=rc, stderr=stderr)
    assert classify(result) == "crash"


# ── OverflowError 正确识别 ──
def test_overflow_error_detected():
    stderr = (
        "Traceback (most recent call last):\n"
        "  File \"parser_demo.py\", line 20, in main\n"
        "OverflowError: limit 2147483648 exceeds INT32_MAX (2147483647)\n"
    )
    result = make_result(return_code=1, stderr=stderr)
    assert classify(result) == "unhandled_exception"


# ── normalize_stderr 删除路径和行号 ──
def test_normalize_stderr_removes_paths():
    stderr = "Error at C:\\Users\\bob\\project\\file.py line 42"
    norm = normalize_stderr(stderr)
    assert "C:\\" not in norm
    assert "42" not in norm or "line <N>" in norm


# ── 同一类错误生成相同指纹 ──
def test_fingerprint_consistent():
    stderr = "Traceback (most recent call last):\nOverflowError: x\n"
    r1 = make_result(return_code=1, stderr=stderr)
    r2 = make_result(return_code=1, stderr=stderr)
    fp1 = compute_fingerprint("unhandled_exception", r1)
    fp2 = compute_fingerprint("unhandled_exception", r2)
    assert fp1 == fp2
