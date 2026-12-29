"""Contracts of the forms added in phase 3: figures about amounts, levels and priorities.

What the build can work out (gaps, ratios, rates, the biggest step) has no
field here, so an author can never write a number that contradicts the others.
"""
from __future__ import annotations

from decimal import Decimal
from itertools import accumulate

from ..numeric import is_numeric, to_decimal
from .amounts import signed, spelled
from .model import Amount, BarsFigure, Change, KpiFigure, Measure, PyramidFigure, SlopeFigure, SlopeItem, Stair, StairsFigure, Tier, WaterfallFigure
from .parts import number_text
from .reader import MAX_AXIS, MAX_NAME, MAX_UNIT, SHORTEN, Reader

MIN_BARS, MAX_BARS = 2, 10
MIN_MEASURES, MAX_MEASURES = 1, 4
MIN_SLOPES, MAX_SLOPES = 1, 5
MIN_CHANGES, MAX_CHANGES = 2, 5
MIN_STAIRS, MAX_STAIRS = 3, 5
MIN_TIERS, MAX_TIERS = 3, 4
MAX_CONDITION = MAX_WHY = 20
MAX_DIGITS, MAX_DECIMALS = 15, 6
_COMPARE = ('結論に関わる2本を compare に書いてください（base が比べる相手、main が主役）。'
            '差を示す必要がなければ "none" と書いてください')

_REFERENCE = ('目標（target）か前回（previous）の値を書いてください。'
              '比べる相手がなければ kind: "points" で value に数値を書けます')


def _number(raw: object, where: str, read: Reader) -> Decimal:
    """An amount short enough to be read, and to be added up without rounding."""
    return _short(read.number(raw, where), where, read)


def _short(value: Decimal | None, where: str, read: Reader) -> Decimal:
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


def _delta(raw: object, where: str, read: Reader) -> Decimal:
    if not is_numeric(raw) or not to_decimal(raw).is_finite() or not raw:
        read.fail(f"{where} は0以外の数値である必要があります（増えるなら正、減るなら負）")
        return Decimal(0)
    return _short(to_decimal(raw), where, read)


def _end(raw: object, key: str, read: Reader) -> Amount:
    if not isinstance(raw, dict):
        read.fail(f"{key} は name と value を持つオブジェクトである必要があります")
        return Amount("", Decimal(0))
    read.keys(raw, {"name", "value"}, key)
    return Amount(read.text(raw, "name", key, MAX_NAME), _number(raw.get("value"), f"{key} の value", read))


def _check_reason(steps: list[Change], unit: str, read: Reader) -> None:
    """The reason belongs to the biggest change, and to one only."""
    peak = max(abs(step.delta) for step in steps)
    biggest = [step for step in steps if abs(step.delta) == peak]
    given = [step for step in biggest if step.reason]
    if not given and len(biggest) == 1:
        read.fail(f"いちばん大きい増減は '{biggest[0].name}'（{signed(biggest[0].delta, unit)}）です。"
                  "その理由を、この増減の reason に書いてください")
    elif not given:
        names = "・".join(f"'{step.name}'" for step in biggest)
        read.fail(f"いちばん大きい増減は {names}（どれも{spelled(peak, unit)}）です。その理由を、どれか1つの reason に書いてください")
    for step in steps:
        if given and step.reason and step is not given[-1]:
            read.fail(f"reason は、いちばん大きい増減の1つだけに書いてください。増減 '{step.name}' の reason は消すか、details へ移してください")


def _check_totals(start: Amount, steps: list[Change], end: Amount, unit: str, read: Reader) -> None:
    totals = list(accumulate((step.delta for step in steps), initial=start.value))
    for step, total in zip(steps, totals[1:]):
        if total < 0:
            read.fail(f"増減 '{step.name}' のあとで {signed(total, '')}{unit} になり、0を下回ります。数値を確かめてください")
            return
    if totals[-1] != end.value:
        read.fail(f"増減を足すと {number_text(totals[-1])}{unit} ですが、end は {number_text(end.value)}{unit} です。数値を確かめてください")


def read_waterfall(raw: dict, read: Reader) -> WaterfallFigure:
    before = len(read.col.diagnostics)
    read.keys(raw, {"unit", "start", "steps", "end"}, "waterfall")
    unit = read.text(raw, "unit", "", MAX_UNIT)
    start, end = (_end(raw.get(key), key, read) for key in ("start", "end"))
    steps_raw = read.objects(raw.get("steps"), "steps")
    if not MIN_CHANGES <= len(steps_raw) <= MAX_CHANGES:
        read.fail(f"増減は{MIN_CHANGES}〜{MAX_CHANGES}件です（{len(steps_raw)}件）。{SHORTEN}")
    names = read.names([step.get("name") for step in steps_raw], "増減", "steps の name")
    for amount in (start, end):
        if amount.name and (amount.name in names or amount is end and amount.name == start.name):
            read.fail(f"棒の名前 '{amount.name}' が重複しています")
    steps = []
    for name, step in zip(names, steps_raw):
        where = f"増減 '{name}'"
        read.keys(step, {"name", "delta", "reason"}, where)
        steps.append(Change(name, _delta(step.get("delta"), f"{where} の delta", read),
                            read.sentence(step, "reason", f"{where} の") if "reason" in step else ""))
    # Sums and sizes only mean something once every number is readable.
    if len(read.col.diagnostics) == before:
        _check_reason(steps, unit, read)
        _check_totals(start, steps, end, unit, read)
    return WaterfallFigure(unit, start, tuple(steps), end)


def read_stairs(raw: dict, read: Reader) -> StairsFigure:
    read.keys(raw, {"steps", "now"}, "stairs")
    steps_raw = read.objects(raw.get("steps"), "steps")
    if not MIN_STAIRS <= len(steps_raw) <= MAX_STAIRS:
        read.fail(f"段は{MIN_STAIRS}〜{MAX_STAIRS}段です（{len(steps_raw)}段）。{SHORTEN}")
    names = read.names([step.get("name") for step in steps_raw], "段", "steps の name")
    steps = []
    for number, (name, step) in enumerate(zip(names, steps_raw), start=1):
        where, to_next = f"段 '{name}'", ""
        read.keys(step, {"name", "toNext"}, where)
        if number == len(steps_raw):
            if "toNext" in step:
                read.fail(f"いちばん高い{where} に toNext は書けません。上の段があるなら steps に足してください")
        elif "toNext" not in step:
            read.fail(f"{where} に toNext がありません。次の段へ上がる条件を{MAX_CONDITION}字以内で書いてください")
        else:
            to_next = read.text(step, "toNext", f"{where} の", MAX_CONDITION)
        steps.append(Stair(name, to_next))
    now = _one_of(raw, "now", names, "段", "steps",
                  'いまいる段を now に書いてください。当てはまる段がなければ "none" と書いてください', read)
    return StairsFigure(tuple(steps), now)


def read_pyramid(raw: dict, read: Reader) -> PyramidFigure:
    read.keys(raw, {"axis", "tiers"}, "pyramid")
    axis = read.text(raw, "axis", "", MAX_AXIS)
    tiers_raw = read.objects(raw.get("tiers"), "tiers")
    if not MIN_TIERS <= len(tiers_raw) <= MAX_TIERS:
        read.fail(f"層は{MIN_TIERS}〜{MAX_TIERS}層です（{len(tiers_raw)}層）。{SHORTEN}")
    names = read.names([tier.get("name") for tier in tiers_raw], "層", "tiers の name")
    tiers = []
    for name, tier in zip(names, tiers_raw):
        where, why = f"層 '{name}'", ""
        read.keys(tier, {"name", "why"}, where)
        if "why" in tier:
            why = read.text(tier, "why", f"{where} の", MAX_WHY)
        else:
            read.fail(f"{where} に why がありません。なぜその順かを{MAX_WHY}字以内で書いてください")
        tiers.append(Tier(name, why))
    return PyramidFigure(axis, tuple(tiers))
