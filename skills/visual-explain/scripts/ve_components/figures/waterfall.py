"""Waterfall layout: every change starts where the last one ended, and the biggest one says why."""
from __future__ import annotations

from typing import Iterator

from ..grid_layout import Rect
from .amounts import gap_unit, length, signed
from .model import WaterfallFigure
from .parts import COLUMN_FONT, Canvas, Run, draw_all, name_column, number_text
from .scene import NARROW_W, WIDE_W, Bar, Label, Scene, label_rect, line_height
from .text import text_width

HEIGHT = 400
TOP_Y, FLOOR_Y = 70, 354
BAR_MAX, BAR_GAP = 130, 36
NAME_FONT = 15
NAME_Y = 376
END_FONT, STEP_FONT, KEY_FONT, UNIT_FONT = 22, 20, 26, 13
CAPTION_FONT = 13
REASON_FONT, REASON_W = 15, 240
_REASON_GAP = 14
# The thinnest a change is drawn, so that it never disappears.
_LEAST = 2
# The narrow picture is the wide one turned by 90 degrees: names at the left, amounts at the end of the bars.
_NARROW_BAR_H, _NARROW_PITCH = 38, 48
_NARROW_VALUE_FONT, _NARROW_KEY_FONT = 17, 20
_NARROW_AXIS_GAP, _NARROW_VALUE_GAP = 10, 8
# A scale shorter than this no longer shows how the changes compare.
_NARROW_LEAST = 60


def caption(figure: WaterfallFigure) -> str:
    return "いちばん大きい逆向き" if figure.against(figure.key) else "いちばん効いた"


def _role(figure: WaterfallFigure, at: int) -> str:
    return "against" if figure.against(at) else "step-key" if at == figure.key else "step"


def _span(before: int, after: int, limit: int) -> tuple[int, int]:
    """The two ends of a change in rising order, at least ``_LEAST`` apart and never beyond ``limit``."""
    low, high = sorted((before, after))
    if high - low >= _LEAST:
        return low, high
    return (low, low + _LEAST) if low + _LEAST <= limit else (high - _LEAST, high)


def _places(top: int, left: int, right: int, half: int, width: int, height: int) -> Iterator[tuple[int, int]]:
    """Where the reason may stand, best first: beside the top right of its bar, the top left, above it, then the top row."""
    middle = (left + right) // 2
    for x in (right + _REASON_GAP, left - _REASON_GAP - width):
        for y in (top - 58, top - 38, top - 18, top):
            yield x, y
    yield left, top - 58 - height
    for x in (middle + half + _REASON_GAP, middle - half - _REASON_GAP - width, middle - width // 2):
        yield x, 0


def _reason(canvas: Canvas, text: str, top: int, left: int, right: int, half: int) -> None:
    lines = canvas.wrap(text, REASON_W, REASON_FONT, 2)
    if not lines:
        return
    step = line_height(REASON_FONT)
    width, height = max(text_width(line, REASON_FONT) for line in lines), len(lines) * step
    taken = [label_rect(label) for label in canvas.labels] + [bar.rect for bar in canvas.bars]
    for x, y in _places(top, left, right, half, width, height):
        place = Rect(x - 4, y, x + width + 4, y + height)
        if x >= 0 and y >= 0 and x + width <= WIDE_W and not any(place.overlaps(rect) for rect in taken):
            canvas.add(*(Label(line, x, y + REASON_FONT + number * step, "start", REASON_FONT, "cell")
                         for number, line in enumerate(lines)))
            return
    canvas.messages.append(f"理由「{text}」を置く場所がありません。短くするか、単位を短くしてください")


def _column(canvas: Canvas, name: str, value: str, unit: str, sides: tuple[int, int], span: tuple[int, int], pitch: int, *,
            font: int, role: str, words: str = "value", bold: bool) -> None:
    """One bar between two heights above the floor, its number on top and its name below the floor."""
    (left, right), (low, high) = sides, span
    if high > low:
        canvas.add(Bar(Rect(left, FLOOR_Y - high, right, FLOOR_Y - low), role))
    middle = (left + right) // 2
    canvas.amount(value, unit, center=middle, baseline=FLOOR_Y - high - 10, font=font, unit_font=UNIT_FONT,
                  max_width=pitch - 8, role=words)
    canvas.add(*(Label(line, middle, NAME_Y + number * line_height(NAME_FONT), "middle", NAME_FONT, "cell", bold=bold)
                 for number, line in enumerate(canvas.name(name, pitch - 12, NAME_FONT, 2))))


def _wide(figure: WaterfallFigure) -> Scene | list[str]:
    canvas = Canvas()
    limit, last = FLOOR_Y - TOP_Y, len(figure.steps) + 1
    pitch = WIDE_W // (last + 1)
    bar_w = min(pitch - BAR_GAP, BAR_MAX)
    sides = [(number * pitch + (pitch - bar_w) // 2, number * pitch + (pitch + bar_w) // 2) for number in range(last + 1)]
    # The running total as heights above the floor; every bar and every joint takes its ends from here.
    levels = [length(total, max(figure.totals), limit) for total in figure.totals]
    canvas.add(Bar(Rect(0, FLOOR_Y, WIDE_W, FLOOR_Y + 2), "floor"))
    for number, level in enumerate(levels):
        canvas.step = number + 2                # a joint comes with the bar it leads to
        canvas.add(Bar(Rect(sides[number][1], FLOOR_Y - level, sides[number + 1][0], FLOOR_Y - level + 1), "joint"))
    unit, key = gap_unit(figure.unit), figure.key
    tone = "bad" if figure.against(key) else "key"
    canvas.step = 1
    _column(canvas, figure.start.name, number_text(figure.start.value), figure.unit, sides[0], (0, levels[0]), pitch,
            font=END_FONT, role="current", bold=True)
    for at, step in enumerate(figure.steps):
        canvas.step += 1
        _column(canvas, step.name, signed(step.delta, ""), unit, sides[at + 1], _span(levels[at], levels[at + 1], limit), pitch,
                font=KEY_FONT if at == key else STEP_FONT, role=_role(figure, at), words=tone if at == key else "value",
                bold=at == key)
    canvas.step += 1
    _column(canvas, figure.end.name, number_text(figure.end.value), figure.unit, sides[last], (0, levels[-1]), pitch,
            font=END_FONT, role="current", bold=True)
    # Which change weighs most shows only once all of them stand.
    canvas.step += 1
    left, right = sides[key + 1]
    top = FLOOR_Y - _span(levels[key], levels[key + 1], limit)[1]
    words, number = caption(figure), signed(figure.steps[key].delta, "")
    canvas.add(Label(words, (left + right) // 2, top - 40, "middle", CAPTION_FONT, tone, bold=True))
    half = max(text_width(words, CAPTION_FONT, bold=True),
               text_width(number, KEY_FONT, bold=True) + text_width(unit, UNIT_FONT, bold=True)) // 2
    if not canvas.messages:
        _reason(canvas, figure.steps[key].reason, top, left, right, half)
    return canvas.messages or canvas.scene("wide", WIDE_W, HEIGHT)


def _narrow(figure: WaterfallFigure) -> Scene | list[str]:
    canvas = Canvas()
    unit, last = gap_unit(figure.unit), len(figure.steps) + 1
    names = [figure.start.name, *(step.name for step in figure.steps), figure.end.name]
    values = [number_text(figure.start.value), *(signed(step.delta, "") for step in figure.steps), number_text(figure.end.value)]
    units = [figure.unit, *(unit for _ in figure.steps), figure.unit]
    key, tone = figure.key + 1, "bad" if figure.against(figure.key) else "key"
    fonts = [_NARROW_KEY_FONT if row == key else _NARROW_VALUE_FONT for row in range(last + 1)]
    column, lines = name_column(canvas, names)
    axis = column + _NARROW_AXIS_GAP
    widest = max(text_width(value, font, bold=True) + text_width(word, UNIT_FONT, bold=True)
                 for value, word, font in zip(values, units, fonts))
    limit = NARROW_W - axis - _NARROW_VALUE_GAP - widest
    if limit < _NARROW_LEAST:
        return ["数値が広すぎて、棒を引く場所がありません。桁を減らすか、単位を短くするか、大きい単位に変えてください"]
    levels = [length(total, max(figure.totals), limit) for total in figure.totals]
    spans = [(0, levels[0]), *(_span(a, b, limit) for a, b in zip(levels, levels[1:])), (0, levels[-1])]
    inset = (_NARROW_PITCH - _NARROW_BAR_H) // 2
    canvas.add(Bar(Rect(axis - 2, 0, axis, _NARROW_PITCH * (last + 1)), "floor"))
    for row, (low, high) in enumerate(spans):
        canvas.step = row + 1
        top, middle = row * _NARROW_PITCH + inset, row * _NARROW_PITCH + _NARROW_PITCH // 2
        whole = row in (0, last)
        if high > low:
            canvas.add(Bar(Rect(axis + low, top, axis + high, top + _NARROW_BAR_H),
                           "current" if whole else _role(figure, row - 1)))
        if row < last:
            x = axis + levels[row]
            canvas.step = row + 2               # a joint comes with the bar it leads to
            canvas.add(Bar(Rect(x, top + _NARROW_BAR_H, x + 1, top + _NARROW_PITCH), "joint"))
            canvas.step = row + 1
        canvas.middle([Run(lines[row], COLUMN_FONT, "cell", bold=whole or row == key)], column, middle, "end")
        canvas.amount(values[row], units[row], left=axis + high + _NARROW_VALUE_GAP, baseline=middle + fonts[row] * 7 // 20,
                      font=fonts[row], unit_font=UNIT_FONT, max_width=NARROW_W, role=tone if row == key else "value")
    # Whatever explains a bar stands below them all, so nothing comes between two bars.
    canvas.step += 1
    top = _NARROW_PITCH * (last + 1) + 10
    for line in canvas.wrap(f"{caption(figure)}: {names[key]}", NARROW_W, REASON_FONT, 2, bold=True):
        canvas.add(Label(line, 0, top + REASON_FONT, "start", REASON_FONT, tone, bold=True))
        top += line_height(REASON_FONT)
    top = canvas.text(figure.steps[figure.key].reason, 0, top + 2, NARROW_W, REASON_FONT, "cell", 2)
    return canvas.messages or canvas.scene("narrow", NARROW_W, top + 2)


def layout_waterfall(figure: WaterfallFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the changes cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
