"""Pieces shared by the row-shaped figures: big numbers and names that must fit."""
from __future__ import annotations

from decimal import Decimal

from .model import Graph
from .scene import Label
from .text import text_width, wrap_text

UNIT_FONT = 16
CERTAINTY_WORDS = {"confirmed": "確認済み", "inferred": "推論", "unverified": "未確認"}


def number_text(value: Decimal) -> str:
    return f"{value:,f}"


def headline(graph: Graph) -> str:
    """The number a graph is about, without its unit."""
    first, second = graph.values
    if graph.kind == "change":
        percent = second - first
        return f"{'+' if percent > 0 else ''}{number_text(percent)}"
    if first == second and graph.kind == "range":
        return number_text(first)
    return f"{number_text(first)}{'〜' if graph.kind == 'range' else '→'}{number_text(second)}"


def number_labels(value: str, unit: str, font: int, baseline: int, *, max_width: int,
                  left: int | None = None, right: int | None = None) -> list[Label] | str:
    """A big number and its unit joined at one x, so an estimated width never opens a gap between them."""
    value_w, unit_w = text_width(value, font, bold=True), text_width(unit, UNIT_FONT, bold=True)
    if value_w + unit_w > max_width:
        return (f"数値の見出しが広すぎます: 「{value}{unit}」（約{value_w + unit_w}px、上限{max_width}px）。"
                "桁を減らすか、単位を大きくしてください")
    join = left + value_w if left is not None else right - unit_w
    labels = [Label(value, join, baseline, "end", font, "value", bold=True)]
    if unit:
        labels.append(Label(unit, join, baseline, "start", UNIT_FONT, "unit", bold=True))
    return labels


def name_lines(name: str, width: int, font: int, max_lines: int) -> tuple[str, ...] | str:
    """The wrapped name, or the message saying it cannot fit."""
    lines = wrap_text(name, width, font, max_lines=max_lines, bold=True)
    return lines if lines is not None else f"名前「{name}」が箱に入りません。短くするか、言い換えてください"
