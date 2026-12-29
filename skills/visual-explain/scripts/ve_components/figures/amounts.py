"""Everything the build works out from the author's numbers: lengths, gaps and changes, and how they are said.

Rounding is ``ROUND_HALF_UP`` throughout. No figure lets the author write one
of these results, so a number on the page is either quoted or computed here.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .parts import number_text

MINUS = "−"
SHORTEST = 2
_PERCENT = ("%", "％")
_POINTS = "ポイント"


def _round(value: Decimal, step: str = "1") -> Decimal:
    return value.quantize(Decimal(step), rounding=ROUND_HALF_UP)


def length(value: Decimal, peak: Decimal, longest: int) -> int:
    """How long the bar of ``value`` is; an amount that is not 0 stays visible."""
    if not value or not peak:
        return 0
    return max(SHORTEST, int(_round(value / peak * longest)))


def _is_percent(unit: str) -> bool:
    return unit in _PERCENT


def gap_unit(unit: str) -> str:
    """The unit of a difference; between two percentages it is counted in points."""
    return _POINTS if _is_percent(unit) else unit


def spelled(value: Decimal, unit: str) -> str:
    """The size of a difference, without its direction."""
    return f"{number_text(abs(value))}{gap_unit(unit)}"


def _sign(value: Decimal) -> str:
    return "+" if value > 0 else MINUS if value < 0 else ""


def signed(value: Decimal, unit: str) -> str:
    return f"{_sign(value)}{spelled(value, unit)}"


def _rate(before: Decimal, after: Decimal) -> str:
    """The change in whole percent, or nothing when it would round to 0."""
    percent = _round((after - before) / before * 100)
    return f"{_sign(percent)}{number_text(abs(percent))}%" if percent else ""


def _times(value: Decimal) -> str:
    """One decimal below 10, none from 10 on."""
    rounded = _round(value, "0.1")
    if rounded >= 10 or rounded == _round(rounded):
        rounded = _round(value)
    return number_text(rounded)


@dataclass(frozen=True)
class Gap:
    """What sets two amounts apart; ``note`` is empty when the headline already says it."""
    headline: str
    note: str

    @property
    def sentence(self) -> str:
        return f"{self.headline}（{self.note}）" if self.note else self.headline


def gap(base: Decimal, main: Decimal, unit: str) -> Gap:
    if base == main:
        return Gap("同じ", "")
    apart = f"差 {spelled(main - base, unit)}"
    if not base or not main or _is_percent(unit):
        return Gap(apart, "")
    if main / base >= 2:
        return Gap(f"{_times(main / base)}倍", apart)
    if base / main >= 2:
        return Gap(f"1/{_times(base / main)}", apart)
    rate = _rate(base, main)
    return Gap(rate, apart) if rate else Gap(apart, "")


def change(before: Decimal, after: Decimal, unit: str) -> str:
    if before == after:
        return "変わらない"
    apart = signed(after - before, unit)
    rate = "" if not before or _is_percent(unit) else _rate(before, after)
    return f"{apart}（{rate}）" if rate else apart
