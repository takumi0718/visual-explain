"""Pieces shared by the figures without a router: a canvas, big numbers and names that must fit."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Callable, Sequence

from ..grid_layout import Rect
from .model import Graph
from .scene import Bar, Box, Climb, Disc, Label, Line, Scene, Trend, check_scene, line_height, renumber
from .text import text_width, wrap_text

UNIT_FONT = 16
NUMBER_FONT = 34
TITLE_FONT = 15
# The names beside the marks of a narrow picture.
COLUMN_FONT = 14
# (width, lines): short names take a slim column; wrapping starts only where a line still holds a word or two.
COLUMN_WIDTHS = ((62, 1), (92, 2), (112, 2), (136, 3))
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
    """Collects the scene of one viewport together with everything that cannot be drawn.

    Every part placed takes the current ``step``; a layout moves it on as it goes from one thing to the next.
    """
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
    step: int = 0

    def add(self, *parts: Box | Line | Label | Bar | Disc | Trend | Climb) -> None:
        places = {Box: self.boxes, Line: self.lines, Label: self.labels, Bar: self.bars, Disc: self.discs, Trend: self.trends,
                  Climb: self.climbs}
        for part in parts:
            places[type(part)].append(replace(part, step=self.step))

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
            self.add(*labels)

    def amount(self, value: str, unit: str, *, left: int | None = None, right: int | None = None,
               center: int | None = None, baseline: int, font: int, unit_font: int, max_width: int,
               role: str = "value") -> None:
        """Place a number and its unit as one text, by exactly one of its left end, its right end or its middle."""
        message = _too_wide(value, unit, font, unit_font, max_width)
        if message:
            self.messages.append(message)
            return
        (anchor, x), = ((anchor, x) for anchor, x in (("start", left), ("end", right), ("middle", center)) if x is not None)
        self.add(Label(value, x, baseline, anchor, font, role, bold=True, tail=unit, tail_font=unit_font))

    def text(self, text: str, x: int, top: int, width: int, font: int, role: str, max_lines: int) -> int:
        """Place wrapped text from ``top`` down and return the y below it."""
        lines = wrap_text(text, width, font, max_lines=max_lines)
        if lines is None:
            self.messages.append(f"文「{text}」が{max_lines}行に入りません。短くするか、言い換えてください")
            return top
        step = line_height(font)
        self.add(*(Label(line, x, top + font + i * step, "start", font, role) for i, line in enumerate(lines)))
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
                self.add(Label(line, x, top + (step + run.font * 7 // 10) // 2, anchor, run.font, run.role, run.bold))
                top += step

    def scene(self, viewport: str, width: int, height: int) -> Scene:
        return renumber(Scene(viewport, width, height, tuple(self.boxes), tuple(self.lines), tuple(self.labels),
                              tuple(self.bars), tuple(self.rules), tuple(self.shades), tuple(self.discs), tuple(self.trends),
                              tuple(self.climbs)))


def name_column(canvas: Canvas, names: Sequence[str]) -> tuple[int, list[tuple[str, ...]]]:
    """The names of a narrow picture as one column at its left: how wide it is, and the lines of every name.

    The column takes the least of a few widths that holds every name, so the marks beside it keep the most room.
    """
    for width, max_lines in COLUMN_WIDTHS:
        lines = [wrap_text(name, width, COLUMN_FONT, max_lines=max_lines, bold=True) for name in names]
        if all(lines):
            return width, lines
    return width, [canvas.name(name, width, COLUMN_FONT, max_lines) for name in names]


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
