"""Pieces shared by the figures without a router: a canvas, big numbers and names that must fit."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable, Iterable, Sequence

from ..grid_layout import Rect
from .model import Graph
from .scene import NARROW_W, Bar, Box, Climb, Disc, Label, Line, Scene, Trend, check_scene, line_height
from .text import text_width, wrap_text

UNIT_FONT = 16
NUMBER_FONT = 34
TITLE_FONT, TITLE_NUMBER_FONT, TITLE_UNIT_FONT = 15, 19, 13
TITLE_H = 27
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


def _too_wide(value: str, unit: str, font: int, unit_font: int, max_width: int) -> str:
    """The message for a number that needs more room than it has, or nothing."""
    width = text_width(value, font, bold=True) + text_width(unit, unit_font, bold=True)
    return "" if width <= max_width else (f"数値の見出しが広すぎます: 「{value}{unit}」（約{width}px、上限{max_width}px）。"
                                          "桁を減らすか、単位を短くするか、大きい単位に変えてください")


def number_labels(value: str, unit: str, font: int, baseline: int, *, max_width: int, left: int | None = None,
                  right: int | None = None, unit_font: int = UNIT_FONT) -> list[Label] | str:
    """A big number and its unit joined at one x, so an estimated width never opens a gap between them."""
    message = _too_wide(value, unit, font, unit_font, max_width)
    if message:
        return message
    join = left + text_width(value, font, bold=True) if left is not None else right - text_width(unit, unit_font, bold=True)
    labels = [Label(value, join, baseline, "end", font, "value", bold=True)]
    if unit:
        labels.append(Label(unit, join, baseline, "start", unit_font, "unit", bold=True))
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
    trends: list[Trend] = field(default_factory=list)
    climbs: list[Climb] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    def name(self, text: str, width: int, font: int, max_lines: int) -> tuple[str, ...]:
        lines = name_lines(text, width, font, max_lines)
        if isinstance(lines, str):
            self.messages.append(lines)
            return ()
        return lines

    def number(self, graph: Graph, left: int, baseline: int, max_width: int, unit_font: int = UNIT_FONT) -> None:
        labels = number_labels(headline(graph), graph.unit, NUMBER_FONT, baseline, left=left, max_width=max_width,
                               unit_font=unit_font)
        if isinstance(labels, str):
            self.messages.append(labels)
        else:
            self.labels.extend(labels)

    def amount(self, value: str, unit: str, *, left: int | None = None, right: int | None = None,
               center: int | None = None, baseline: int, font: int, unit_font: int, max_width: int,
               role: str = "value") -> None:
        """Place a number and its unit as one text, by exactly one of its left end, its right end or its middle."""
        message = _too_wide(value, unit, font, unit_font, max_width)
        if message:
            self.messages.append(message)
            return
        (anchor, x), = ((anchor, x) for anchor, x in (("start", left), ("end", right), ("middle", center)) if x is not None)
        self.labels.append(Label(value, x, baseline, anchor, font, role, bold=True, tail=unit, tail_font=unit_font))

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

    def titled(self, name: str, value: str, unit: str, top: int, *, below: bool, role: str = "value",
               bold: bool = True) -> int:
        """A name and, at the right end, its number; returns the y below them. For narrow pictures only.

        ``below`` puts the number on a line of its own; ask ``titles_collide`` once for all rows of a picture.
        """
        self.labels.append(Label(name, 0, top + TITLE_FONT + 2, "start", TITLE_FONT, "cell", bold=bold))
        if below:
            top += line_height(TITLE_NUMBER_FONT)
        self.amount(value, unit, right=NARROW_W, baseline=top + TITLE_FONT + 3, font=TITLE_NUMBER_FONT,
                    unit_font=TITLE_UNIT_FONT, max_width=NARROW_W, role=role)
        return top + TITLE_H

    def scene(self, viewport: str, width: int, height: int) -> Scene:
        return Scene(viewport, width, height, tuple(self.boxes), tuple(self.lines), tuple(self.labels),
                     tuple(self.bars), tuple(self.rules), tuple(self.shades), tuple(self.discs), tuple(self.trends),
                     tuple(self.climbs))


def titles_collide(rows: Iterable[tuple[str, str]], unit: str) -> bool:
    """True when any (name, number) is too wide for one line of a narrow picture."""
    return any(text_width(name, TITLE_FONT, bold=True) + text_width(value, TITLE_NUMBER_FONT, bold=True)
               + text_width(unit, TITLE_UNIT_FONT, bold=True) + 12 > NARROW_W for name, value in rows)


def draw_all(figure: object, *draws: Callable[[object], Scene | list[str]]) -> tuple[Scene, ...] | list[str]:
    """One checked scene per viewport, or the reasons the first unclean one cannot be drawn."""
    scenes = []
    for draw in draws:
        scene = draw(figure)
        messages = scene if isinstance(scene, list) else check_scene(scene)
        if messages:
            return messages
        scenes.append(scene)
    return tuple(scenes)
