"""
test_mutation.py — 变异模块单元测试
"""
import sys
import random
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.mutation import (
    mutate, insert_char, delete_range, replace_char, duplicate_range,
    repeat_input, integer_boundary, append_token, unicode_mutation,
    whitespace_mutation, DEFAULT_SEEDS, INTEGER_BOUNDARIES, _clamp, MUTATION_OPERATORS,
)

MAX_BYTES = 256
SEED = 42


def make_rng():
    return random.Random(SEED)


# ── 每个算子不超过 max_bytes ──
@pytest.mark.parametrize("op", MUTATION_OPERATORS)
def test_operator_respects_max_bytes(op):
    rng = make_rng()
    text = "parse --limit 10"
    result, _ = mutate(text, rng, MAX_BYTES, operator=op)
    assert len(result.encode("utf-8", errors="replace")) <= MAX_BYTES


# ── 整数边界变异能生成 2147483648 ──
def test_integer_boundary_generates_large():
    # 用多个种子多次尝试，确认能生成 2147483648
    found = False
    for seed_val in range(200):
        rng = random.Random(seed_val)
        result, op = mutate("parse --limit 10", rng, 4096, operator="integer_boundary")
        if "2147483648" in result:
            found = True
            break
    assert found, "integer_boundary 应能生成 2147483648"


# ── 固定随机种子时结果可重复 ──
def test_fixed_seed_reproducible():
    text = "parse --limit 10"
    results_a = []
    results_b = []
    for _ in range(20):
        r1, _ = mutate(text, random.Random(SEED), 4096)
        r2, _ = mutate(text, random.Random(SEED), 4096)
        results_a.append(r1)
        results_b.append(r2)
    assert results_a == results_b


# ── 空字符串不崩溃 ──
@pytest.mark.parametrize("op", MUTATION_OPERATORS)
def test_operator_handles_empty(op):
    rng = make_rng()
    result, _ = mutate("", rng, MAX_BYTES, operator=op)
    assert isinstance(result, str)


# ── _clamp 正确截断 ──
def test_clamp_truncates():
    long_text = "A" * 1000
    clamped = _clamp(long_text, 100)
    assert len(clamped.encode("utf-8")) <= 100


def test_clamp_no_op_when_small():
    text = "hello"
    assert _clamp(text, 1000) == text


# ── 整数边界池包含必须值 ──
def test_integer_boundaries_contain_required():
    required = [-2147483648, -1, 0, 1, 2147483647, 2147483648, 4294967295]
    for v in required:
        assert v in INTEGER_BOUNDARIES


# ── DEFAULT_SEEDS 非空 ──
def test_default_seeds_nonempty():
    assert len(DEFAULT_SEEDS) > 0


# ── repeat_input 重复 2-4 次 ──
def test_repeat_input_range():
    text = "ab"
    rng = random.Random(0)
    for _ in range(30):
        result = repeat_input(text, rng)
        count = len(result) // len(text)
        assert 2 <= count <= 4
