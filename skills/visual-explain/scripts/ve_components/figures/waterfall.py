"""Waterfall layout: every change starts where the last one ended, and the biggest one says why."""
from __future__ import annotations

from typing import Iterator

from ..grid_layout import Rect
from .amounts import gap_unit, length, signed
from .model import WaterfallFigure
from .parts import Canvas, draw_all, number_text, titles_collide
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
_NARROW_BAR_H = 16
_NARROW_GAP = 12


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
            canvas.labels.extend(Label(line, x, y + REASON_FONT + number * step, "start", REASON_FONT, "cell")
                                 for number, line in enumerate(lines))
            return
    canvas.messages.append(f"理由「{text}」を置く場所がありません。短くするか、単位を短くしてください")


def _column(canvas: Canvas, name: str, value: str, unit: str, sides: tuple[int, int], span: tuple[int, int], pitch: int, *,
            font: int, role: str, words: str = "value", bold: bool) -> None:
    """One bar between two heights above the floor, its number on top and its name below the floor."""
    (left, right), (low, high) = sides, span
    if high > low:
        canvas.bars.append(Bar(Rect(left, FLOOR_Y - high, right, FLOOR_Y - low), role))
    middle = (left + right) // 2
    canvas.amount(value, unit, center=middle, baseline=FLOOR_Y - high - 10, font=font, unit_font=UNIT_FONT,
                  max_width=pitch - 8, role=words)
    canvas.labels.extend(Label(line, middle, NAME_Y + number * line_height(NAME_FONT), "middle", NAME_FONT, "cell", bold=bold)
                         for number, line in enumerate(canvas.name(name, pitch - 12, NAME_FONT, 2)))


def _wide(figure: WaterfallFigure) -> Scene | list[str]:
    canvas = Canvas()
    limit, last = FLOOR_Y - TOP_Y, len(figure.steps) + 1
    pitch = WIDE_W // (last + 1)
    bar_w = min(pitch - BAR_GAP, BAR_MAX)
    sides = [(number * pitch + (pitch - bar_w) // 2, number * pitch + (pitch + bar_w) // 2) for number in range(last + 1)]
    # The running total as heights above the floor; every bar and every joint takes its ends from here.
    levels = [length(total, max(figure.totals), limit) for total in figure.totals]
    canvas.bars.append(Bar(Rect(0, FLOOR_Y, WIDE_W, FLOOR_Y + 2), "floor"))
    canvas.bars.extend(Bar(Rect(sides[number][1], FLOOR_Y - level, sides[number + 1][0], FLOOR_Y - level + 1), "joint")
                       for number, level in enumerate(levels))
    unit, key = gap_unit(figure.unit), figure.key
    tone = "bad" if figure.against(key) else "key"
    _column(canvas, figure.start.name, number_text(figure.start.value), figure.unit, sides[0], (0, levels[0]), pitch,
            font=END_FONT, role="current", bold=True)
    for at, step in enumerate(figure.steps):
        _column(canvas, step.name, signed(step.delta, ""), unit, sides[at + 1], _span(levels[at], levels[at + 1], limit), pitch,
                font=KEY_FONT if at == key else STEP_FONT, role=_role(figure, at), words=tone if at == key else "value",
                bold=at == key)
    _column(canvas, figure.end.name, number_text(figure.end.value), figure.unit, sides[last], (0, levels[-1]), pitch,
            font=END_FONT, role="current", bold=True)
    left, right = sides[key + 1]
    top = FLOOR_Y - _span(levels[key], levels[key + 1], limit)[1]
    words, number = caption(figure), signed(figure.steps[key].delta, "")
    canvas.labels.append(Label(words, (left + right) // 2, top - 40, "middle", CAPTION_FONT, tone, bold=True))
    half = max(text_width(words, CAPTION_FONT, bold=True),
               text_width(number, KEY_FONT, bold=True) + text_width(unit, UNIT_FONT, bold=True)) // 2
    if not canvas.messages:
        _reason(canvas, figure.steps[key].reason, top, left, right, half)
    return canvas.messages or canvas.scene("wide", WIDE_W, HEIGHT)


def _narrow(figure: WaterfallFigure) -> Scene | list[str]:
    canvas = Canvas()
    unit, peak, totals = gap_unit(figure.unit), max(figure.totals), figure.totals
    levels = [length(total, peak, NARROW_W) for total in totals]
    rows = [(figure.start.name, number_text(figure.start.value), figure.unit, (0, levels[0]), "current")]
    rows += [(step.name, signed(step.delta, ""), unit, _span(levels[at], levels[at + 1], NARROW_W), _role(figure, at))
             for at, step in enumerate(figure.steps)]
    rows.append((figure.end.name, number_text(figure.end.value), figure.unit, (0, levels[-1]), "current"))
    below = any(titles_collide([(name, value)], row_unit) for name, value, row_unit, *_rest in rows)
    tone, top = "bad" if figure.against(figure.key) else "key", 0
    for number, (name, value, row_unit, (low, high), role) in enumerate(rows):
        key = number == figure.key + 1
        top = canvas.titled(name, value, row_unit, top, below=below, role=tone if key else "value",
                            bold=key or role == "current")
        canvas.bars.append(Bar(Rect(0, top, NARROW_W, top + _NARROW_BAR_H), "track"))
        if high > low:
            canvas.bars.append(Bar(Rect(low, top, high, top + _NARROW_BAR_H), role))
        top += _NARROW_BAR_H
        if key:
            canvas.labels.append(Label(caption(figure), 0, top + 19, "start", CAPTION_FONT, tone, bold=True))
            top = canvas.text(figure.steps[figure.key].reason, 0, top + 24, NARROW_W, REASON_FONT, "cell", 2) + 2
        top += _NARROW_GAP
    return canvas.messages or canvas.scene("narrow", NARROW_W, top - _NARROW_GAP + 2)


def layout_waterfall(figure: WaterfallFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the changes cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
