"""Stairs layout: every level is one step higher, and the way up says what it takes."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import StairsFigure
from .parts import Canvas, Run, draw_all
from .scene import NARROW_W, WIDE_W, Box, Climb, Label, Scene, line_height

NOW = "いまここ"
LOWEST_H, RISE = 74, 66
NAME_FONT, CONDITION_FONT = 17, 14
# Five steps are narrower, so all their names are set a little smaller.
FIVE_STEPS_NAME_FONT = 15
NAME_TOP = 32
_TOP_PAD = 4
_STEP_GAP = 4
# From the right side of a step to its arrow, and from the arrow to the condition.
_ARROW_INSET, _ARROW_GAP = 18, 14
# The narrow stairs stay in one piece; what it takes to climb stands beside the edge between two steps.
_NARROW_RIGHT, _NARROW_SHIFT = 196, 18
_NARROW_H, _NARROW_LINE_H = 56, 18
_NARROW_NAME_TOP, _NARROW_NAME_FONT = 23, 14
_NARROW_ARROW_X, _NARROW_TEXT_X, _NARROW_ARROW_HALF = 210, 226, 20
_NARROW_CONDITION_FONT = 13


def _role(figure: StairsFigure, at: int) -> str:
    if figure.now is None or at < figure.now:
        return "reached"
    return "now" if at == figure.now else "ahead"


def _box(canvas: Canvas, figure: StairsFigure, at: int, rect: Rect, top: int, font: int) -> None:
    name = figure.steps[at].name
    lines = canvas.name(name, rect.width - 12, font, 1)
    canvas.add(Box(f"step{at + 1}", rect, _role(figure, at), name, lines, font, top=top,
                   caption=NOW if at == figure.now else ""))


def _condition(canvas: Canvas, figure: StairsFigure, at: int, x: int, last_y: int, width: int, max_lines: int) -> None:
    """The condition, its lines ending at ``x`` and its last baseline at ``last_y``."""
    key = at == figure.now
    lines = canvas.wrap(figure.steps[at].to_next, width, CONDITION_FONT, max_lines, bold=key)
    step = line_height(CONDITION_FONT)
    canvas.add(*(Label(line, x, last_y - (len(lines) - 1 - number) * step, "end", CONDITION_FONT,
                       "key" if key else "cell", bold=key) for number, line in enumerate(lines)))


def _wide(figure: StairsFigure) -> Scene | list[str]:
    canvas = Canvas()
    count = len(figure.steps)
    pitch, height = WIDE_W // count, _TOP_PAD + LOWEST_H + RISE * (count - 1)
    for at in range(count):
        canvas.step = 2 * at + 1
        left, right, top = at * pitch, (at + 1) * pitch - _STEP_GAP, height - LOWEST_H - at * RISE
        _box(canvas, figure, at, Rect(left, top, right, height), NAME_TOP, FIVE_STEPS_NAME_FONT if count == 5 else NAME_FONT)
        if at < count - 1:
            canvas.step += 1
            x = right - _ARROW_INSET
            canvas.add(Climb(x, top - RISE + 10, top - 4, at == figure.now))
            _condition(canvas, figure, at, x - _ARROW_GAP, top - 16, x - _ARROW_GAP - left, 2)
    return canvas.messages or canvas.scene("wide", WIDE_W, height)


def _narrow(figure: StairsFigure) -> Scene | list[str]:
    canvas = Canvas()
    top = 0
    for at in reversed(range(len(figure.steps))):
        # The picture is written from the top down, yet the reader climbs from the bottom.
        if at < len(figure.steps) - 1:
            canvas.step = 2 * at + 2
            edge, key = top - _STEP_GAP // 2, at == figure.now
            canvas.add(Climb(_NARROW_ARROW_X, edge - _NARROW_ARROW_HALF, edge + _NARROW_ARROW_HALF, key))
            lines = canvas.wrap(figure.steps[at].to_next, NARROW_W - _NARROW_TEXT_X, _NARROW_CONDITION_FONT, 3, bold=key)
            canvas.middle([Run(lines, _NARROW_CONDITION_FONT, "key" if key else "cell", bold=key)], _NARROW_TEXT_X, edge)
        canvas.step = 2 * at + 1
        name, left = figure.steps[at].name, at * _NARROW_SHIFT
        lines = canvas.name(name, _NARROW_RIGHT - left - 12, _NARROW_NAME_FONT, 2)
        now = at == figure.now
        height = _NARROW_H + (_NARROW_LINE_H if now and len(lines) > 1 else 0)
        canvas.add(Box(f"step{at + 1}", Rect(left, top, _NARROW_RIGHT, top + height), _role(figure, at), name, lines,
                       _NARROW_NAME_FONT, top=_NARROW_NAME_TOP if now else 0, caption=NOW if now else ""))
        top += height + _STEP_GAP
    return canvas.messages or canvas.scene("narrow", NARROW_W, top - _STEP_GAP + 1)


def layout_stairs(figure: StairsFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the steps cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
