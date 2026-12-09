"""AC2: Chinese upper-case amount formatting, 20+ samples."""

from __future__ import annotations

import pytest

from app.services.amount import format_cents, to_chinese_upper

CASES = [
    (0, "零元整"),
    (1, "壹分"),
    (10, "壹角整"),
    (100, "壹元整"),
    (101, "壹元零壹分"),
    (110, "壹元壹角整"),
    (111, "壹元壹角壹分"),
    (1005, "壹拾元零伍分"),
    (1234, "壹拾贰元叁角肆分"),
    (10000, "壹佰元整"),
    (12345, "壹佰贰拾叁元肆角伍分"),
    (100000, "壹仟元整"),
    (123456, "壹仟贰佰叁拾肆元伍角陆分"),
    (1000000, "壹万元整"),
    (1000001, "壹万元零壹分"),
    (2000005, "贰万元零伍分"),
    (12345678, "壹拾贰万叁仟肆佰伍拾陆元柒角捌分"),
    (100000000, "壹佰万元整"),
    (105000000, "壹佰零伍万元整"),
    (100000501, "壹佰万零伍元零壹分"),
    (99999999, "玖拾玖万玖仟玖佰玖拾玖元玖角玖分"),
    (10000000000, "壹亿元整"),
    (10000000100, "壹亿零壹元整"),
    (10500005, "壹拾万伍仟元零伍分"),
]


@pytest.mark.parametrize("cents,expected", CASES)
def test_chinese_upper_amount(cents: int, expected: str) -> None:
    assert to_chinese_upper(cents) == expected


def test_case_count_is_at_least_fifteen() -> None:
    assert len(CASES) >= 15


@pytest.mark.parametrize(
    "cents,expected",
    [
        (0, "0.00"),
        (1, "0.01"),
        (10, "0.10"),
        (100, "1.00"),
        (999, "9.99"),
        (1234567, "12,345.67"),
        (44160000, "441,600.00"),
    ],
)
def test_format_cents_thousands(cents: int, expected: str) -> None:
    assert format_cents(cents) == expected


def test_format_cents_without_separator() -> None:
    assert format_cents(1234567, thousands=False) == "12345.67"


@pytest.mark.parametrize("value", [-1, -100])
def test_negative_amounts_rejected(value: int) -> None:
    with pytest.raises(ValueError):
        to_chinese_upper(value)
    with pytest.raises(ValueError):
        format_cents(value)


@pytest.mark.parametrize("value", [1.5, "100", True])
def test_non_integer_amounts_rejected(value) -> None:
    with pytest.raises(TypeError):
        to_chinese_upper(value)
