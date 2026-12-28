"""Pieces shared by the figures without a router: a canvas, big numbers and names that must fit."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Sequence

from ..grid_layout import Rect
from .model import Graph
from .scene import Bar, Box, Disc, Label, Line, Scene, line_height
from .text import text_width, wrap_text

UNIT_FONT = 16
NUMBER_FONT = 34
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


@dataclass(frozen=True)
class Run:
    """Wrapped lines of one text in one style."""
    lines: tuple[str, ...]
    font: int
    role: str
    bold: bool = False


def runs_height(runs: Sequence[Run]) -> int:
    return sum(len(run.lines) * line_height(run.font) for run in runs)


@dataclass
class Canvas:
    """Collects the scene of one viewport together with everything that cannot be drawn."""
    boxes: list[Box] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    bars: list[Bar] = field(default_factory=list)
    rules: list[Rect] = field(default_factory=list)
    shades: list[Bar] = field(default_factory=list)
    discs: list[Disc] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    def name(self, text: str, width: int, font: int, max_lines: int) -> tuple[str, ...]:
        lines = name_lines(text, width, font, max_lines)
        if isinstance(lines, str):
            self.messages.append(lines)
            return ()
        return lines

    def number(self, graph: Graph, left: int, baseline: int, max_width: int) -> None:
        labels = number_labels(headline(graph), graph.unit, NUMBER_FONT, baseline, left=left, max_width=max_width)
        if isinstance(labels, str):
            self.messages.append(labels)
        else:
            self.labels.extend(labels)

    def text(self, text: str, x: int, top: int, width: int, font: int, role: str, max_lines: int) -> int:
        """Place wrapped text from ``top`` down and return the y below it."""
        lines = wrap_text(text, width, font, max_lines=max_lines)
        if lines is None:
            self.messages.append(f"文「{text}」が{max_lines}行に入りません。短くするか、言い換えてください")
            return top
        step = line_height(font)
        self.labels.extend(Label(line, x, top + font + i * step, "start", font, role) for i, line in enumerate(lines))
        return top + len(lines) * step

    def wrap(self, text: str, width: int, font: int, max_lines: int, *, bold: bool = False) -> tuple[str, ...]:
        lines = wrap_text(text, width, font, max_lines=max_lines, bold=bold)
        if lines is None:
            self.messages.append(f"文「{text}」が{max_lines}行に入りません。短くするか、言い換えてください")
        return lines or ()

    def middle(self, runs: Sequence[Run], x: int, center: int, anchor: str = "start") -> None:
        """Place wrapped texts under each other, the whole block centred on ``center``."""
        top = center - runs_height(runs) // 2
        for run in runs:
            step = line_height(run.font)
            for line in run.lines:
                self.labels.append(Label(line, x, top + (step + run.font * 7 // 10) // 2, anchor, run.font, run.role, run.bold))
                top += step

    def scene(self, viewport: str, width: int, height: int) -> Scene:
        return Scene(viewport, width, height, tuple(self.boxes), tuple(self.lines), tuple(self.labels),
                     tuple(self.bars), tuple(self.rules), tuple(self.shades), tuple(self.discs))
