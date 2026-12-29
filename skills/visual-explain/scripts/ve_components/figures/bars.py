"""Bars layout: one row per amount in the written order, and the gap between the two that matter."""
from __future__ import annotations

from ..grid_layout import Rect
from .amounts import gap, length
from .model import BarsFigure
from .parts import COLUMN_FONT, Canvas, Run, draw_all, name_column, number_text
from .scene import NARROW_W, WIDE_W, Bar, Label, Scene, line_height
from .text import text_width

ROW_H = 52
BAR_H = 28
BAR_X = 230
BAR_MAX = 520
NAME_W = 214
NAME_FONT = 16
VALUE_FONT = 20
UNIT_FONT = 13
GAP_X = 900
HEADLINE_FONT = 30
NOTE_FONT = 14
# The shortest scale that still shows a ratio; wider numbers than that are refused.
_BAR_LEAST = 160
_VALUE_GAP = 12
_ARM_GAP = 14
_GAP_LINE = 2
_GAP_TEXT = 20
_NARROW_BAR_H, _NARROW_PITCH = 26, 40
_NARROW_VALUE_FONT = 17
_NARROW_AXIS_GAP, _NARROW_VALUE_GAP = 10, 8
_NARROW_LEAST = 60


def _roles(figure: BarsFigure) -> list[str]:
    roles = ["base"] * len(figure.items)
    if figure.compare:
        base, main = figure.compare
        roles[base], roles[main] = "pair", "current"
    return roles


def _wide(figure: BarsFigure) -> Scene | list[str]:
    canvas = Canvas()
    height = ROW_H * len(figure.items)
    limit, line_x, words = WIDE_W, GAP_X, []
    if figure.compare:
        base, main = (figure.items[at].value for at in figure.compare)
        apart = gap(base, main, figure.unit)
        words = [Run((apart.headline,), HEADLINE_FONT, "key", bold=True)] + (
            [Run((apart.note,), NOTE_FONT, "source")] if apart.note else [])
        # Long words move the line to the left; they never leave the picture.
        line_x = min(GAP_X, WIDE_W - _GAP_TEXT - max(text_width(run.lines[0], run.font, bold=run.bold) for run in words))
        limit = line_x - _GAP_TEXT
    peak = max(item.value for item in figure.items)
    widest = max(text_width(number_text(item.value), VALUE_FONT, bold=True) for item in figure.items)
    unit_w = text_width(figure.unit, UNIT_FONT, bold=True)
    longest = max(_BAR_LEAST, min(BAR_MAX, limit - _VALUE_GAP - widest - unit_w - BAR_X))
    canvas.rules.append(Rect(BAR_X - 1, 0, BAR_X, height))
    ends = []
    for index, (item, role) in enumerate(zip(figure.items, _roles(figure))):
        canvas.step += 1
        middle = index * ROW_H + ROW_H // 2
        name = canvas.name(item.name, NAME_W, NAME_FONT, 1)
        canvas.middle([Run(name, NAME_FONT, "cell", bold=role != "base")], 0, middle)
        end = BAR_X + length(item.value, peak, longest)
        if end > BAR_X:
            canvas.add(Bar(Rect(BAR_X, middle - BAR_H // 2, end, middle + BAR_H // 2), role))
        canvas.amount(number_text(item.value), figure.unit, left=end + _VALUE_GAP, baseline=middle + 7, font=VALUE_FONT,
                      unit_font=UNIT_FONT, max_width=limit - end - _VALUE_GAP)
        ends.append(end + _VALUE_GAP + text_width(number_text(item.value), VALUE_FONT, bold=True) + unit_w)
    if figure.compare:
        canvas.step += 1
        first, last = sorted(figure.compare)
        top, bottom = (at * ROW_H + ROW_H // 2 for at in (first, last))
        for at, y in ((first, top), (last, bottom)):
            canvas.add(Bar(Rect(ends[at] + _ARM_GAP, y - 1, line_x + _GAP_LINE, y + 1), "gap"))
        canvas.add(Bar(Rect(line_x, top, line_x + _GAP_LINE, bottom + 1), "gap"))
        canvas.middle(words, line_x + _GAP_TEXT, (top + bottom) // 2)
    return canvas.messages or canvas.scene("wide", WIDE_W, height)


def _narrow(figure: BarsFigure) -> Scene | list[str]:
    canvas = Canvas()
    column, lines = name_column(canvas, [item.name for item in figure.items])
    axis = column + _NARROW_AXIS_GAP
    widest = max(text_width(number_text(item.value), _NARROW_VALUE_FONT, bold=True) for item in figure.items)
    longest = NARROW_W - axis - _NARROW_VALUE_GAP - widest - text_width(figure.unit, UNIT_FONT, bold=True)
    if longest < _NARROW_LEAST:
        return ["数値が広すぎて、棒を引く場所がありません。桁を減らすか、単位を短くするか、大きい単位に変えてください"]
    peak, height = max(item.value for item in figure.items), _NARROW_PITCH * len(figure.items)
    canvas.rules.append(Rect(axis - 1, 0, axis, height))
    for index, (item, role) in enumerate(zip(figure.items, _roles(figure))):
        canvas.step += 1
        middle = index * _NARROW_PITCH + _NARROW_PITCH // 2
        canvas.middle([Run(lines[index], COLUMN_FONT, "cell", bold=role != "base")], column, middle, "end")
        end = axis + length(item.value, peak, longest)
        if end > axis:
            canvas.add(Bar(Rect(axis, middle - _NARROW_BAR_H // 2, end, middle + _NARROW_BAR_H // 2), role))
        canvas.amount(number_text(item.value), figure.unit, left=end + _NARROW_VALUE_GAP, baseline=middle + 6,
                      font=_NARROW_VALUE_FONT, unit_font=UNIT_FONT, max_width=NARROW_W)
    if figure.compare:
        canvas.step += 1
        base, main = (figure.items[at] for at in figure.compare)
        text = f"{main.name}は、{base.name}と比べて {gap(base.value, main.value, figure.unit).sentence}"
        height += 8
        for line in canvas.wrap(text, NARROW_W, COLUMN_FONT, 3, bold=True):
            canvas.add(Label(line, 0, height + COLUMN_FONT, "start", COLUMN_FONT, "key", bold=True))
            height += line_height(COLUMN_FONT)
        height += 2
    return canvas.messages or canvas.scene("narrow", NARROW_W, height)


def layout_bars(figure: BarsFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the amounts cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
