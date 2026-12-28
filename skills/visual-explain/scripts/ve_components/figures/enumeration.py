"""Enumeration layout: name, number and one sentence per row, in the written order."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import EnumerationFigure
from .parts import name_lines, number_labels
from .scene import NARROW_W, WIDE_W, Box, Label, Scene, check_scene, line_height
from .text import wrap_text

ROW_H = 76
BOX_H = 52
NAME_W = 210
NAME_PAD = 18
NAME_FONT = 16
VALUE_FONT = 30
VALUE_RIGHT = 360
NOTE_X = 388
NOTE_X_WITHOUT_VALUES = 238
NOTE_FONT = 16
NARROW_NOTE_FONT = 15
_VALUE_GAP = 14


def _scene(figure: EnumerationFigure, viewport: str) -> Scene | list[str]:
    wide = viewport == "wide"
    width = WIDE_W if wide else NARROW_W
    value_right = VALUE_RIGHT if wide else NARROW_W
    note_x = 0 if not wide else NOTE_X if any(item.value for item in figure.items) else NOTE_X_WITHOUT_VALUES
    note_font = NOTE_FONT if wide else NARROW_NOTE_FONT
    boxes, labels, rules, messages = [], [], [], []
    top = 0
    for index, item in enumerate(figure.items):
        if index:
            rules.append(Rect(0, top, width, top + 1))
        name = name_lines(item.name, NAME_W - 2 * NAME_PAD, NAME_FONT, 2)
        notes = wrap_text(item.note, width - note_x, note_font, max_lines=1 if wide else 2)
        number = number_labels(item.value, item.unit, VALUE_FONT, top + ROW_H // 2 + 11, right=value_right,
                               max_width=value_right - NAME_W - _VALUE_GAP) if item.value else []
        if notes is None:
            messages.append(f"説明「{item.note}」が1行に入りません。短くするか、言い換えてください")
        messages.extend(found for found in (name, number) if isinstance(found, str))
        if messages:
            top += ROW_H
            continue
        box_top = top + (ROW_H - BOX_H) // 2
        boxes.append(Box(item.id, Rect(0, box_top, NAME_W, box_top + BOX_H),
                         "attention" if item.attention else "item", item.name, name, NAME_FONT))
        labels.extend(number)
        first = top + ROW_H // 2 + 6 if wide else box_top + BOX_H + 22
        step = line_height(note_font)
        labels.extend(Label(text, note_x, first + i * step, "start", note_font, "note") for i, text in enumerate(notes))
        top += ROW_H if wide else ROW_H + 10 + len(notes) * step
    if messages:
        return messages
    return Scene(viewport, width, top, tuple(boxes), (), tuple(labels), bands=tuple(rules))


def layout_enumeration(figure: EnumerationFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the items cannot be drawn."""
    scenes = []
    for viewport in ("wide", "narrow"):
        scene = _scene(figure, viewport)
        messages = scene if isinstance(scene, list) else check_scene(scene)
        if messages:
            return messages
        scenes.append(scene)
    return tuple(scenes)
