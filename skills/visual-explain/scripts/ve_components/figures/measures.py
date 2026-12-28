"""Contracts of the forms added in phase 3: figures about amounts, levels and priorities.

What the build can work out (gaps, ratios, rates, the biggest step) has no
field here, so an author can never write a number that contradicts the others.
"""
from __future__ import annotations

from decimal import Decimal

from .model import Amount, BarsFigure, KpiFigure, Measure, SlopeFigure, SlopeItem
from .reader import MAX_NAME, MAX_UNIT, SHORTEN, Reader

MIN_BARS, MAX_BARS = 2, 10
MIN_MEASURES, MAX_MEASURES = 1, 4
MIN_SLOPES, MAX_SLOPES = 1, 5
MAX_DIGITS, MAX_DECIMALS = 15, 6
_COMPARE = ('結論に関わる2本を compare に書いてください（base が比べる相手、main が主役）。'
            '差を示す必要がなければ "none" と書いてください')

_REFERENCE = ('目標（target）か前回（previous）の値を書いてください。'
              '比べる相手がなければ kind: "points" で value に数値を書けます')


def _number(raw: object, where: str, read: Reader) -> Decimal:
    """An amount short enough to be read, and to be added up without rounding."""
    value = read.number(raw, where)
    if value and (value.adjusted() >= MAX_DIGITS or value.as_tuple().exponent < -MAX_DECIMALS):
        read.fail(f"{where} の桁が多すぎます。桁を減らすか、単位を短くするか、大きい単位に変えてください")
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


def read_kpi(raw: dict, read: Reader) -> KpiFigure:
    read.keys(raw, {"items"}, "kpi")
    items_raw = read.objects(raw.get("items"), "items")
    if not MIN_MEASURES <= len(items_raw) <= MAX_MEASURES:
        read.fail(f"指標は{MIN_MEASURES}〜{MAX_MEASURES}個です（{len(items_raw)}個）。{SHORTEN}")
    names = read.names([item.get("name") for item in items_raw], "指標", "items の name")
    items = []
    for name, item in zip(names, items_raw):
        where = f"指標 '{name}'"
        read.keys(item, {"name", "value", "unit", "target", "previous", "better"}, where)
        value, unit = _number(item.get("value"), f"{where} の value", read), read.text(item, "unit", f"{where} の", MAX_UNIT)
        kinds = [kind for kind in ("target", "previous") if kind in item]
        if not kinds:
            read.fail(f"{where} は、{_REFERENCE}")
        elif len(kinds) > 1:
            read.fail(f"{where} に target と previous の両方があります。比べる相手をどちらか1つにしてください")
        better = item.get("better")
        if better not in ("up", "down"):
            read.fail(f"{where} の better には up（大きいほどよい）か down（小さいほどよい）を書いてください")
        if len(kinds) == 1:
            reference = _number(item[kinds[0]], f"{where} の {kinds[0]}", read)
            items.append(Measure(name, value, unit, reference, kinds[0], better))
    return KpiFigure(tuple(items))


def _one_of(raw: dict, key: str, names: list[str], kind: str, place: str, needed: str, read: Reader) -> int | None:
    """The place of the one name the figure stands out for; "none" has to be written, too."""
    value = raw.get(key)
    if value is None:
        read.fail(needed)
    elif value != "none":
        value = value.strip() if isinstance(value, str) else value
        if value in names:
            return names.index(value)
        read.fail(f"{key} の{kind} '{value}' が {place} にありません")
    return None


def read_slope(raw: dict, read: Reader) -> SlopeFigure:
    read.keys(raw, {"from", "to", "unit", "items", "highlight"}, "slope")
    before, after = (read.text(raw, key, "", MAX_NAME) for key in ("from", "to"))
    if before and before == after:
        read.fail(f"from と to が同じ '{before}' です。比べる2つの時点の名前を書いてください")
    unit = read.text(raw, "unit", "", MAX_UNIT)
    items_raw = read.objects(raw.get("items"), "items")
    if not MIN_SLOPES <= len(items_raw) <= MAX_SLOPES:
        read.fail(f"項目は{MIN_SLOPES}〜{MAX_SLOPES}件です（{len(items_raw)}件）。{SHORTEN}")
    names = read.names([item.get("name") for item in items_raw], "項目", "items の name")
    items = []
    for name, item in zip(names, items_raw):
        where = f"項目 '{name}'"
        read.keys(item, {"name", "from", "to"}, where)
        items.append(SlopeItem(name, *(_number(item.get(key), f"{where} の {key}", read) for key in ("from", "to"))))
    highlight = _one_of(raw, "highlight", names, "項目", "items",
                        '結論に当たる項目を highlight に書いてください。どれも同じ重さなら "none" と書いてください', read)
    return SlopeFigure(before, after, unit, tuple(items), highlight)
