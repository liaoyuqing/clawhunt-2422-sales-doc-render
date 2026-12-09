"""Money formatting helpers.

Amounts are always integers in cents (fen).  This module never computes
business values: it only renders the integer the caller already holds.
"""

from __future__ import annotations

CN_DIGITS = "零壹贰叁肆伍陆柒捌玖"
CN_SMALL_UNITS = ("", "拾", "佰", "仟")
CN_BIG_UNITS = ("", "万", "亿", "万亿")
CN_YUAN = "元"
CN_WHOLE = "整"

_MAX_CENTS = 10 ** 16


def format_cents(cents: int, *, thousands: bool = True) -> str:
    """Format an integer amount in cents as a decimal string: 1234567 -> '12,345.67'."""
    if isinstance(cents, bool) or not isinstance(cents, int):
        raise TypeError("amount must be an integer number of cents")
    if cents < 0:
        raise ValueError("amount must not be negative")
    yuan, fen = divmod(cents, 100)
    body = f"{yuan:,}" if thousands else str(yuan)
    return f"{body}.{fen:02d}"


def _four_digits_to_cn(group: int) -> str:
    """Render 0..9999 in financial Chinese, keeping the internal zeros."""
    text = ""
    pending_zero = False
    for position in (3, 2, 1, 0):
        digit = (group // (10 ** position)) % 10
        if digit == 0:
            if text:
                pending_zero = True
            continue
        if pending_zero:
            text += "零"
            pending_zero = False
        text += CN_DIGITS[digit] + CN_SMALL_UNITS[position]
    return text


def _integer_to_cn(number: int) -> str:
    if number == 0:
        return "零"
    if number >= _MAX_CENTS:
        raise ValueError("amount is too large to format")
    groups: list[int] = []
    while number:
        groups.append(number % 10000)
        number //= 10000
    text = ""
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if group == 0:
            if text and not text.endswith("零"):
                text += "零"
            continue
        if text and group < 1000 and not text.endswith("零"):
            text += "零"
        text += _four_digits_to_cn(group) + CN_BIG_UNITS[index]
    return text.rstrip("零")


def to_chinese_upper(cents: int) -> str:
    """Convert an integer amount in cents to Chinese financial upper-case.

    Examples:
        0          -> 零元整
        123456     -> 壹仟贰佰叁拾肆元伍角陆分
        1000000    -> 壹万元整

    The rules follow the common bank convention:
      * yuan only          -> X元整
      * yuan + jiao only   -> X元Y角整
      * yuan + fen only    -> X元零Z分
      * jiao + fen only    -> Y角Z分 (zero yuan is omitted)
    """
    if isinstance(cents, bool) or not isinstance(cents, int):
        raise TypeError("amount must be an integer number of cents")
    if cents < 0:
        raise ValueError("amount must not be negative")
    if cents >= _MAX_CENTS:
        raise ValueError("amount is too large to format")

    yuan, remainder = divmod(cents, 100)
    jiao, fen = divmod(remainder, 10)

    yuan_text = "" if yuan == 0 else _integer_to_cn(yuan) + CN_YUAN

    if jiao == 0 and fen == 0:
        return yuan_text + CN_WHOLE if yuan_text else "零元整"

    parts = [yuan_text] if yuan_text else []
    if jiao:
        parts.append(CN_DIGITS[jiao] + "角")
    elif yuan_text:
        parts.append("零")
    if fen:
        parts.append(CN_DIGITS[fen] + "分")
    elif jiao:
        parts.append(CN_WHOLE)
    return "".join(parts)


# Public alias used by the templates and by reviewers.
amount_to_chinese_upper = to_chinese_upper
