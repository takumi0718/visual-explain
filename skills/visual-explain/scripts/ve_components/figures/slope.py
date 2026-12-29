"""Slope layout: two moments on one scale from zero, and how much every amount changed between them."""
from __future__ import annotations

from typing import Sequence

from ..grid_layout import Rect
from .amounts import change, length
from .model import SlopeFigure, SlopeItem
from .parts import TITLE_FONT, Canvas, draw_all, number_text
from .scene import NARROW_W, WIDE_W, Bar, Label, Scene, Trend, line_height
from .text import text_width

HEIGHT = 330
LEFT_X, RIGHT_X = 330, 720
TOP_Y, ZERO_Y = 66, 304
AXIS_Y0, AXIS_Y1 = 34, 310
NAME_FONT = 16
VALUE_FONT, UNIT_FONT = 20, 13
CHANGE_FONT, KEY_CHANGE_FONT = 15, 17
AXIS_FONT = 15
CHANGE_X = 860
# From an axis to the numbers beside it.
_VALUE_GAP = 24
_TEXT_GAP = 12
_LABEL_STEP = 30
_LABEL_LOW, _LABEL_HIGH = 40, 316
# Two axes nearer than this show no slope any more.
_LEAST_WIDTH = 200
# A label moved no further than this still reads as standing at its dot.
_BESIDE = 2
_LEADER_STEP = 3
_LEADER_NEAR = 9
_NARROW_BAR_H = 12
_NARROW_BAR_MAX = 230
_NARROW_FONT = 16
_SMALL_FONT = 13


def spread(wanted: Sequence[int], step: int, low: int, high: int) -> list[int]:
    """The places nearest to the wanted ones (in rising order) that are ``step`` apart and inside the limits."""
    blocks: list[tuple[int, int]] = []          # (sum of the wanted places less their own steps, how many)
    for index, place in enumerate(wanted):
        total, count = place - index * step, 1
        while blocks and blocks[-1][0] * count >= total * blocks[-1][1]:
            before = blocks.pop()
            total, count = total + before[0], count + before[1]
        blocks.append((total, count))
    starts = [min(max(total // count, low), high - (len(wanted) - 1) * step) for total, count in blocks for _ in range(count)]
    return [start + index * step for index, start in enumerate(starts)]


def _value_width(value: object, unit: str) -> int:
    return text_width(number_text(value), VALUE_FONT, bold=True) + text_width(unit, UNIT_FONT, bold=True)


def _axes(figure: SlopeFigure, changes: Sequence[str]) -> tuple[int, int, int]:
    """Both axes and the start of the changes; long words push them together."""
    left = max(LEFT_X, _VALUE_GAP + max(text_width(item.name, NAME_FONT, bold=True) + _TEXT_GAP
                                        + _value_width(item.before, figure.unit) for item in figure.items))
    after_w = max(_value_width(item.after, figure.unit) for item in figure.items)
    change_w = max(text_width(text, KEY_CHANGE_FONT, bold=True) for text in changes)
    change_x = min(max(CHANGE_X, RIGHT_X + _VALUE_GAP + after_w + _TEXT_GAP), WIDE_W - change_w)
    return left, min(RIGHT_X, change_x - _TEXT_GAP - after_w - _VALUE_GAP), change_x


def _leaders(canvas: Canvas, places: Sequence[tuple[int, int, int, int]], axis: int, way: int) -> None:
    """Thin lines from the dots to the labels that had to move; ``way`` is the side the labels stand on.

    ``places`` holds (dot, label, radius, step) from the top down. A label that went
    up turns nearest to the dots when it is the highest, one that went down
    when it is the lowest, so no two of these lines cross.
    """
    up = [place for place in places if place[0] - place[1] > _BESIDE]
    down = [place for place in reversed(places) if place[1] - place[0] > _BESIDE]
    for moved in (up, down):
        for number, (dot, label, radius, step) in enumerate(moved):
            canvas.step = step
            turn = axis + way * (_LEADER_NEAR + number * _LEADER_STEP)
            near, far = axis + way * radius, axis + way * (_VALUE_GAP - _LEADER_STEP)
            for a, b, y in ((near, turn, dot), (turn, far, label)):
                if a != b:
                    canvas.add(Bar(Rect(min(a, b), y, max(a, b), y + 1), "leader"))
            canvas.add(Bar(Rect(turn, min(dot, label), turn + 1, max(dot, label) + 1), "leader"))


def _wide(figure: SlopeFigure) -> Scene | list[str]:
    canvas = Canvas()
    changes = [change(item.before, item.after, figure.unit) for item in figure.items]
    left, right, change_x = _axes(figure, changes)
    heads = (text_width(figure.before_name, AXIS_FONT, bold=True) + text_width(figure.after_name, AXIS_FONT, bold=True)) // 2
    if right - left < max(_LEAST_WIDTH, heads + _TEXT_GAP):
        return ["数値と変化が広すぎて、変化の線を引く場所がありません。桁を減らすか、単位を短くするか、大きい単位に変えてください"]
    for x, name in ((left, figure.before_name), (right, figure.after_name)):
        canvas.add(Label(name, x, 20, "middle", AXIS_FONT, "axis", bold=True))
        canvas.rules.append(Rect(x, AXIS_Y0, x + 1, AXIS_Y1))
    peak = max(max(item.before, item.after) for item in figure.items)
    dots = [tuple(ZERO_Y - length(value, peak, ZERO_Y - TOP_Y) for value in (item.before, item.after)) for item in figure.items]
    for index, (before, after) in enumerate(dots):
        canvas.step = index + 1
        canvas.add(Trend((left, before), (right, after), index == figure.highlight))
    for side, axis, way in ((0, left, -1), (1, right, 1)):
        def amounts(at: int, side: int = side) -> tuple:
            pair = (figure.items[at].before, figure.items[at].after)
            return -pair[side], -pair[1 - side], at

        order = sorted(range(len(figure.items)), key=amounts)
        places = spread([dots[at][side] for at in order], _LABEL_STEP, _LABEL_LOW, _LABEL_HIGH)
        _leaders(canvas, [(dots[at][side], y, canvas.trends[at].dot_r, at + 1) for at, y in zip(order, places)], axis, way)
        for at, y in zip(order, places):
            canvas.step = at + 1
            _side_labels(canvas, figure, at, y, side, axis, change_x, changes[at])
    return canvas.messages or canvas.scene("wide", WIDE_W, HEIGHT)


def _side_labels(canvas: Canvas, figure: SlopeFigure, at: int, y: int, side: int, axis: int, change_x: int, words: str) -> None:
    item, key = figure.items[at], at == figure.highlight
    if side == 0:
        canvas.add(Label(item.name, 0, y + 6, "start", NAME_FONT, "cell", bold=True))
        canvas.amount(number_text(item.before), figure.unit, right=axis - _VALUE_GAP, baseline=y + 7, font=VALUE_FONT,
                      unit_font=UNIT_FONT, max_width=axis)
    else:
        canvas.amount(number_text(item.after), figure.unit, left=axis + _VALUE_GAP, baseline=y + 7, font=VALUE_FONT,
                      unit_font=UNIT_FONT, max_width=change_x - axis)
        canvas.add(Label(words, change_x, y + 6, "start", KEY_CHANGE_FONT if key else CHANGE_FONT,
                         "key" if key else "source", bold=key))


def _narrow_item(canvas: Canvas, item: SlopeItem, unit: str, top: int, *, key: bool, below: bool, peak, longest: int) -> int:
    canvas.add(Label(item.name, 0, top + 16, "start", TITLE_FONT, "cell", bold=True))
    if below:
        top += line_height(TITLE_FONT)
    canvas.add(Label(change(item.before, item.after, unit), NARROW_W, top + 16, "end", TITLE_FONT,
                     "key" if key else "source", bold=True))
    for y, value, role in ((top + 28, item.before, "base"), (top + 48, item.after, "current" if key else "pair")):
        end = length(value, peak, longest)
        if end:
            canvas.add(Bar(Rect(0, y, end, y + _NARROW_BAR_H), role))
        canvas.amount(number_text(value), unit, left=end + 8, baseline=y + 12, font=_NARROW_FONT, unit_font=_SMALL_FONT,
                      max_width=NARROW_W - end - 8)
    return top + 86


def _narrow(figure: SlopeFigure) -> Scene | list[str]:
    canvas = Canvas()
    values = [value for item in figure.items for value in (item.before, item.after)]
    widest = max(text_width(number_text(value), _NARROW_FONT, bold=True) for value in values) + text_width(figure.unit, _SMALL_FONT, bold=True)
    below = any(text_width(item.name, TITLE_FONT, bold=True) + _TEXT_GAP
                + text_width(change(item.before, item.after, figure.unit), TITLE_FONT, bold=True) > NARROW_W for item in figure.items)
    top = 0
    for index, item in enumerate(figure.items):
        canvas.step = index + 1
        top = _narrow_item(canvas, item, figure.unit, top, key=index == figure.highlight, below=below, peak=max(values),
                           longest=max(80, min(_NARROW_BAR_MAX, NARROW_W - 8 - widest)))
    parts = [f"薄い棒: {figure.before_name}", f"濃い棒: {figure.after_name}"]
    if text_width("／".join(parts), _SMALL_FONT) <= NARROW_W:
        parts = ["／".join(parts)]
    bottom, canvas.step = top - 9, 0
    for part in parts:
        bottom = canvas.text(part, 0, bottom, NARROW_W, _SMALL_FONT, "source", 1)
    return canvas.messages or canvas.scene("narrow", NARROW_W, bottom + 2)


def layout_slope(figure: SlopeFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the changes cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
