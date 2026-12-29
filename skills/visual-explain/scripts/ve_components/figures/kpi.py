"""Kpi layout: one column per measure, its number against a target or the last value, and what that means."""
from __future__ import annotations

from ..grid_layout import Rect
from .amounts import length, signed, spelled
from .model import KpiFigure, Measure
from .parts import Canvas, draw_all, number_text
from .scene import NARROW_W, WIDE_W, Bar, Label, Scene
from .text import text_width

HEIGHT = 196
NAME_FONT = 16
VALUE_FONTS = (48, 23)
# Four columns are narrower, so all their numbers are set a little smaller.
FOUR_COLUMNS_VALUE_FONTS = (40, 20)
SMALL_FONT = 13
VERDICT_FONT = 16
_PAD = 24
_RULE_INSET = 8
_VERDICT_STEP = 20
_MARK_W, _MARK_H = 3, 28
_NARROW_GAP = 20
_KINDS = {"target": "目標", "previous": "前回"}


def verdict(item: Measure) -> tuple[str, bool]:
    """What the number means in words, and whether that is good news."""
    apart = item.value - item.reference
    ahead = apart >= 0 if item.better == "up" else apart <= 0
    if item.kind == "target":
        if not apart:
            return "✓ 目標ちょうど", True
        if ahead:
            return f"✓ 目標に届いた（{signed(apart, item.unit)}）", True
        return f"△ 目標まであと {spelled(apart, item.unit)}", False
    if not apart:
        return "前回と同じ", True
    sign, moved = ("▲", "増えた") if apart > 0 else ("▼", "減った")
    return f"{sign} {spelled(apart, item.unit)}{moved}（{'よい' if ahead else '悪い'}方へ）", ahead


def reference_text(item: Measure) -> str:
    return f"{_KINDS[item.kind]} {number_text(item.reference)}{item.unit}"


def _target_bars(canvas: Canvas, item: Measure, x: int, top: int, room: int) -> None:
    """The amount, and an upright mark where the target is; a percentage also shows the way to 100."""
    percent = item.unit in ("%", "％") and max(item.value, item.reference) <= 100
    peak = 100 if percent else max(item.value, item.reference)
    if percent:
        canvas.bars.append(Bar(Rect(x, top + 6, x + room, top + 22), "base"))
    end = length(item.value, peak, room)
    if end:
        canvas.bars.append(Bar(Rect(x, top + 6, x + end, top + 22), "current"))
    mark = x + min(max(length(item.reference, peak, room) - _MARK_W // 2 - 1, 0), room - _MARK_W)
    canvas.bars.append(Bar(Rect(mark, top, mark + _MARK_W, top + _MARK_H), "mark"))
    text = reference_text(item)
    # The words end at the mark, or start with the column when the mark stands too far left for them.
    right = max(mark + _MARK_W, x + text_width(text, SMALL_FONT))
    canvas.labels.append(Label(text, right, top + 46, "end", SMALL_FONT, "source"))


def _previous_bars(canvas: Canvas, item: Measure, x: int, top: int, room: int) -> None:
    peak = max(item.value, item.reference)
    for y, value, role in ((top, item.value, "current"), (top + 18, item.reference, "base")):
        end = length(value, peak, room)
        if end:
            canvas.bars.append(Bar(Rect(x, y, x + end, y + 14), role))
    canvas.labels.append(Label(reference_text(item), x, top + 52, "start", SMALL_FONT, "source"))


def _measure(canvas: Canvas, item: Measure, x: int, top: int, room: int, fonts: tuple[int, int] = VALUE_FONTS) -> None:
    canvas.labels.append(Label(item.name, x, top + 20, "start", NAME_FONT, "cell", bold=True))
    canvas.amount(number_text(item.value), item.unit, left=x, baseline=top + 78, font=fonts[0], unit_font=fonts[1],
                  max_width=room)
    canvas.wrap(reference_text(item), room, SMALL_FONT, 1)
    (_target_bars if item.kind == "target" else _previous_bars)(canvas, item, x, top + 98, room)
    text, good = verdict(item)
    lines = canvas.wrap(text, room, VERDICT_FONT, 2, bold=True)
    first = top + 182 - (len(lines) - 1) * _VERDICT_STEP // 2
    canvas.labels.extend(Label(line, x, first + number * _VERDICT_STEP, "start", VERDICT_FONT, "good" if good else "bad", bold=True)
                         for number, line in enumerate(lines))


def _wide(figure: KpiFigure) -> Scene | list[str]:
    canvas = Canvas()
    pitch = WIDE_W // len(figure.items)
    fonts = FOUR_COLUMNS_VALUE_FONTS if len(figure.items) == 4 else VALUE_FONTS
    for index, item in enumerate(figure.items):
        if index:
            canvas.rules.append(Rect(index * pitch, _RULE_INSET, index * pitch + 1, HEIGHT - _RULE_INSET))
        _measure(canvas, item, index * pitch + (_PAD if index else 0), 0, pitch - 2 * _PAD, fonts)
    return canvas.messages or canvas.scene("wide", WIDE_W, HEIGHT)


def _narrow(figure: KpiFigure) -> Scene | list[str]:
    canvas = Canvas()
    pitch = HEIGHT + _NARROW_GAP
    for index, item in enumerate(figure.items):
        if index:
            y = index * pitch - _NARROW_GAP // 2
            canvas.rules.append(Rect(0, y, NARROW_W, y + 1))
        _measure(canvas, item, 0, index * pitch, NARROW_W)
    return canvas.messages or canvas.scene("narrow", NARROW_W, len(figure.items) * pitch - _NARROW_GAP)


def layout_kpi(figure: KpiFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the measures cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
