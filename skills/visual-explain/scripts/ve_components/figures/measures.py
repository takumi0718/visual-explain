"""Contracts of the forms added in phase 3: figures about amounts, levels and priorities.

What the build can work out (gaps, ratios, rates, the biggest step) has no
field here, so an author can never write a number that contradicts the others.
"""
from __future__ import annotations

from decimal import Decimal

from .model import Amount, BarsFigure
from .reader import MAX_UNIT, SHORTEN, Reader

MIN_BARS, MAX_BARS = 2, 10
MAX_DIGITS, MAX_DECIMALS = 15, 6
_COMPARE = ('結論に関わる2本を compare に書いてください（base が比べる相手、main が主役）。'
            '差を示す必要がなければ "none" と書いてください')


def _number(raw: object, where: str, read: Reader) -> Decimal:
    """An amount short enough to be read, and to be added up without rounding."""
    value = read.number(raw, where)
    if value and (value.adjusted() >= MAX_DIGITS or value.as_tuple().exponent < -MAX_DECIMALS):
        read.fail(f"{where} の桁が多すぎます。桁を減らすか、単位を大きくしてください")
        return Decimal(0)
    return value or Decimal(0)


def _compare(raw: object, names: list[str], read: Reader) -> tuple[int, int] | None:
    if raw == "none":
        return None
    if not isinstance(raw, dict) or not {"base", "main"} <= set(raw):
        read.fail(_COMPARE)
        return None
    read.keys(raw, {"base", "main"}, "compare")
    pair = [read.text(raw, key, "compare の") for key in ("base", "main")]
    for key, name in zip(("base", "main"), pair):
        if name and name not in names:
            read.fail(f"compare の {key} '{name}' が items にありません")
    if pair[0] and pair[0] == pair[1]:
        read.fail(f"compare の base と main が同じ '{pair[0]}' です。比べる2本を書いてください")
    return (names.index(pair[0]), names.index(pair[1])) if set(pair) <= set(names) else None


def read_bars(raw: dict, read: Reader) -> BarsFigure:
    read.keys(raw, {"unit", "items", "compare"}, "bars")
    unit = read.text(raw, "unit", "", MAX_UNIT)
    items_raw = read.objects(raw.get("items"), "items")
    if not MIN_BARS <= len(items_raw) <= MAX_BARS:
        read.fail(f"棒は{MIN_BARS}〜{MAX_BARS}本です（{len(items_raw)}本）。{SHORTEN}")
    names = read.names([item.get("name") for item in items_raw], "棒", "items の name")
    items = []
    for name, item in zip(names, items_raw):
        read.keys(item, {"name", "value"}, f"棒 '{name}'")
        items.append(Amount(name, _number(item.get("value"), f"棒 '{name}' の value", read)))
    return BarsFigure(unit, tuple(items), _compare(raw.get("compare"), names, read))
