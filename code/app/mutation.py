"""
mutation.py — 输入变异模块

实现九种文本变异算子，全部支持固定随机种子（可重复）。
每次调用只选择一个算子执行。
"""

from __future__ import annotations

import random
import re
from typing import List, Optional

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

INTEGER_BOUNDARIES = [
    -2147483648,
    -1,
    0,
    1,
    2147483647,
    2147483648,
    4294967295,
    4294967296,
    999999999999999999,
]

APPEND_TOKENS = [
    "--limit", "--count", "--mode", "--verbose", "--debug",
    "--input", "--output", "--format", "--size", "--max",
    "--min", "--threshold", "--seed", "--retry", "--timeout",
]

UNICODE_CHARS = [
    "中文测试", "日本語テスト", "한국어테스트", "العربية",
    "😀", "🔥", "💥", "🎯",
    "Ａｌｌ　ｆｕｌｌ　ｗｉｄｔｈ",
    "\n", "\r\n", "\x00", "\xff",
    "αβγδεζ", "ЁЖЗИЙК",
]

MUTATION_OPERATORS = [
    "insert_char",
    "delete_range",
    "replace_char",
    "duplicate_range",
    "repeat_input",
    "integer_boundary",
    "append_token",
    "unicode_mutation",
    "whitespace_mutation",
]

_INT_RE = re.compile(r"-?\d+")


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

def _random_char(rng: random.Random) -> str:
    """生成一个随机 ASCII 可打印字符。"""
    return chr(rng.randint(32, 126))


def _clamp(text: str, max_bytes: int) -> str:
    """截断文本使其 UTF-8 编码不超过 max_bytes。"""
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return text
    # 截断字节后重新解码（避免截断到多字节字符中间）
    truncated = encoded[:max_bytes]
    return truncated.decode("utf-8", errors="ignore")


# ---------------------------------------------------------------------------
# 九种变异算子
# ---------------------------------------------------------------------------

def insert_char(text: str, rng: random.Random) -> str:
    """在随机位置插入一个随机字符。"""
    pos = rng.randint(0, len(text))
    c = _random_char(rng)
    return text[:pos] + c + text[pos:]


def delete_range(text: str, rng: random.Random) -> str:
    """删除随机连续片段。"""
    if not text:
        return text
    start = rng.randint(0, max(0, len(text) - 1))
    end = rng.randint(start, min(start + 32, len(text)))
    return text[:start] + text[end:]


def replace_char(text: str, rng: random.Random) -> str:
    """替换一个随机字符。"""
    if not text:
        return text
    pos = rng.randint(0, len(text) - 1)
    c = _random_char(rng)
    return text[:pos] + c + text[pos + 1:]


def duplicate_range(text: str, rng: random.Random) -> str:
    """复制一段文本并插入其他位置。"""
    if len(text) < 2:
        return text
    start = rng.randint(0, len(text) - 1)
    end = rng.randint(start + 1, min(start + 32, len(text)))
    segment = text[start:end]
    insert_pos = rng.randint(0, len(text))
    return text[:insert_pos] + segment + text[insert_pos:]


def repeat_input(text: str, rng: random.Random) -> str:
    """把整个输入重复 2 到 4 次。"""
    n = rng.randint(2, 4)
    return text * n


def integer_boundary(text: str, rng: random.Random) -> str:
    """把识别出的第一个整数替换为边界值。"""
    matches = list(_INT_RE.finditer(text))
    if not matches:
        # 没有整数则追加一个边界值
        val = rng.choice(INTEGER_BOUNDARIES)
        return text + " " + str(val)
    m = rng.choice(matches)
    val = rng.choice(INTEGER_BOUNDARIES)
    return text[:m.start()] + str(val) + text[m.end():]


def append_token(text: str, rng: random.Random) -> str:
    """追加常见参数词。"""
    token = rng.choice(APPEND_TOKENS)
    return text + " " + token


def unicode_mutation(text: str, rng: random.Random) -> str:
    """在随机位置插入中文、Emoji、全角符号或换行。"""
    segment = rng.choice(UNICODE_CHARS)
    pos = rng.randint(0, len(text))
    return text[:pos] + segment + text[pos:]


def whitespace_mutation(text: str, rng: random.Random) -> str:
    """把第一个空格替换为多个空格、Tab 或换行。"""
    if " " not in text:
        return text + "\t"
    replacement = rng.choice(["  ", "   ", "\t", "\t\t", "\n", " \n "])
    return text.replace(" ", replacement, 1)


# ---------------------------------------------------------------------------
# 变异调度器
# ---------------------------------------------------------------------------

_OPERATOR_MAP = {
    "insert_char": insert_char,
    "delete_range": delete_range,
    "replace_char": replace_char,
    "duplicate_range": duplicate_range,
    "repeat_input": repeat_input,
    "integer_boundary": integer_boundary,
    "append_token": append_token,
    "unicode_mutation": unicode_mutation,
    "whitespace_mutation": whitespace_mutation,
}


def mutate(
    text: str,
    rng: random.Random,
    max_bytes: int,
    operator: Optional[str] = None,
) -> tuple[str, str]:
    """
    对 text 执行一次变异，返回 (mutated_text, operator_name)。

    参数
    ----
    text      : 原始输入
    rng       : 随机数生成器（用于复现）
    max_bytes : 最大 UTF-8 字节数，超出则截断
    operator  : 指定算子名称（None = 随机选择）
    """
    if operator is None:
        operator = rng.choice(MUTATION_OPERATORS)

    fn = _OPERATOR_MAP.get(operator)
    if fn is None:
        raise ValueError(f"Unknown operator: {operator!r}")

    result = fn(text, rng)
    result = _clamp(result, max_bytes)
    return result, operator


# ---------------------------------------------------------------------------
# 默认初始种子
# ---------------------------------------------------------------------------

DEFAULT_SEEDS = [
    "",
    "0",
    "1",
    "-1",
    "true",
    "false",
    "a",
    "test",
    "中文测试",
    "!@#$%^&*()",
    "parse --limit 0",
    "parse --limit 1",
    "parse --limit 10",
]
