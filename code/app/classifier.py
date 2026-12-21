"""
classifier.py — 执行结果分类与 Bug 指纹模块

优先级（从高到低）：
  1. timeout
  2. crash (Windows 异常退出码)
  3. unhandled_exception (stderr 关键词)
  4. normal (return_code == 0)
  5. program_error (其他非零退出)
"""

from __future__ import annotations

import re
from typing import Optional

from app.models import ExecutionResult

# ---------------------------------------------------------------------------
# Windows 崩溃退出码（无符号 32 位）
# ---------------------------------------------------------------------------
CRASH_CODES = {
    0xC0000005,   # Access Violation
    0xC000001D,   # Illegal Instruction
    0xC0000094,   # Integer Divide by Zero
    0xC00000FD,   # Stack Overflow
    0xC0000409,   # Stack Buffer Overrun / Fast Fail
}

# ---------------------------------------------------------------------------
# 未处理异常 stderr 特征关键词
# ---------------------------------------------------------------------------
UNHANDLED_EXCEPTION_PATTERNS = [
    "Traceback (most recent call last)",
    "Unhandled exception",
    "Unhandled Exception",
    "terminate called after throwing",
    "std::exception",
    "AssertionError",
    "RuntimeError",
    "ValueError",
    "OverflowError",
    "panic:",
]

# ---------------------------------------------------------------------------
# stderr 规范化
# ---------------------------------------------------------------------------

_ABS_PATH_RE = re.compile(r'[A-Za-z]:\\[^\s"\']*|/[^\s"\']+')
_LINE_NUM_RE = re.compile(r'\bline \d+\b|\bL\d+\b')
_TIMESTAMP_RE = re.compile(
    r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?'
)
_MULTI_SPACE_RE = re.compile(r'[ \t]{2,}')
_NATIVE_ASSERTION_RE = re.compile(r'^\s*Assertion failed(?:!|:)', re.IGNORECASE | re.MULTILINE)


def normalize_stderr(stderr: str) -> str:
    """
    规范化 stderr，用于生成稳定的指纹：
    - 删除文件绝对路径
    - 删除行号中的纯数字
    - 删除时间戳
    - 删除重复空白
    - 只保留前 20 行
    """
    lines = stderr.splitlines()[:20]
    text = "\n".join(lines)
    text = _ABS_PATH_RE.sub("<PATH>", text)
    text = _LINE_NUM_RE.sub("line <N>", text)
    text = _TIMESTAMP_RE.sub("<TS>", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    return text.strip()


def extract_exception_type(stderr: str) -> str:
    """
    从 stderr 中提取最具代表性的异常类型：
    - Python traceback → 最后一行异常类名
    - 其他 → 匹配到的第一个关键词
    """
    lines = stderr.splitlines()
    # Python traceback：最后一个非空行通常是 "ExcType: message"
    for line in reversed(lines):
        line = line.strip()
        if line and ":" in line:
            exc_part = line.split(":")[0].strip()
            if exc_part and exc_part[0].isupper() and " " not in exc_part:
                return exc_part
    # 回退到关键词匹配
    for kw in UNHANDLED_EXCEPTION_PATTERNS:
        if kw in stderr:
            return kw.split(":")[0].strip()
    return "UnknownException"


def to_unsigned32_hex(return_code: Optional[int]) -> str:
    """将 Python 返回的（可能为负）退出码转为无符号 32 位十六进制字符串。"""
    if return_code is None:
        return "None"
    val = return_code & 0xFFFFFFFF
    return f"0x{val:08X}"


def classify(result: ExecutionResult) -> str:
    """
    对单次执行结果分类，返回：
    "timeout" | "crash" | "unhandled_exception" | "normal" | "program_error"
    """
    # 1. timeout 优先级最高
    if result.timed_out:
        return "timeout"

    # 2. Windows 崩溃码
    rc = result.return_code
    if rc is not None:
        unsigned = rc & 0xFFFFFFFF
        if unsigned in CRASH_CODES:
            return "crash"
        if rc != 0 and _NATIVE_ASSERTION_RE.search(result.stderr):
            return "crash"

    # 3. 未处理异常关键词
    for pattern in UNHANDLED_EXCEPTION_PATTERNS:
        if pattern in result.stderr:
            return "unhandled_exception"

    # 4. 正常退出
    if rc == 0:
        return "normal"

    # 5. 普通非零退出
    return "program_error"


def compute_fingerprint(kind: str, result: ExecutionResult, *, legacy: bool = False) -> str:
    """
    计算 Bug 指纹（用于去重）：
    kind + normalized_exit_code + exception_type + first_meaningful_stderr_line
    """
    hex_code = to_unsigned32_hex(result.return_code)
    norm_stderr = normalize_stderr(result.stderr)

    if kind == "crash":
        exc_type = hex_code
    elif kind == "unhandled_exception":
        exc_type = extract_exception_type(result.stderr)
    elif kind == "timeout":
        exc_type = "TIMEOUT"
    else:
        exc_type = "UNKNOWN"

    lines = norm_stderr.splitlines()
    if not legacy and kind == "crash" and _NATIVE_ASSERTION_RE.search(result.stderr):
        expression = next((line for line in result.stderr.splitlines() if line.strip().startswith("Expression:")), "")
        first_line = normalize_stderr(expression or (lines[0] if lines else ""))
    elif not legacy and kind == "unhandled_exception" and "Traceback (most recent call last)" in result.stderr:
        # 最后一条异常信息能区分相同类型但原因不同的 traceback。
        last_line = next((line for line in reversed(result.stderr.splitlines()) if line.strip()), "")
        first_line = normalize_stderr(last_line)
    else:
        first_line = lines[0].strip() if lines else ""
    # 截断过长内容
    first_line = first_line[:120]

    return f"{kind}|{hex_code}|{exc_type}|{first_line}"


def make_title(kind: str, result: ExecutionResult) -> str:
    """为 Finding 生成一个简短易读的标题。"""
    if kind == "crash":
        hex_code = to_unsigned32_hex(result.return_code)
        return f"Crash ({hex_code})"
    elif kind == "unhandled_exception":
        exc_type = extract_exception_type(result.stderr)
        return f"Unhandled Exception: {exc_type}"
    elif kind == "timeout":
        return "Timeout"
    else:
        return f"Unknown ({kind})"
