"""Chevron layout: arrow-shaped steps in one row, or boxes under each other on a narrow screen."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import ChevronFigure
from .parts import Canvas
from .scene import ARROW_TIP, BOX_PAD, NARROW_W, WIDE_W, Bar, Box, Label, Line, Scene, check_scene, line_height
from .text import text_width

GAP = 6
BOX_H = 64
NAME_FONT = 16
NOTE_FONT = 15
SMALL_FONT = 13
# Room above the steps for the way back and its condition.
LOOP_H = 52
_LOOP_Y = 20
_NOTE_INSET = 4
_SEAM_W = 2
_SEAM_H = 16
_HANDOVER_GAP = 8
_HANDS_OVER = "渡す"
_NARROW_LOOP_X = 12
_NARROW_X = 32
_NARROW_BOX_H = 40
_NARROW_LINE_INSET = 14
_NARROW_TEXT_INSET = 32


def _wide(figure: ChevronFigure) -> Scene | list[str]:
    canvas = Canvas()
    count = len(figure.steps)
    pitch = WIDE_W // count
    top = LOOP_H if figure.loop else 0
    bottom = top + BOX_H
    for index, step in enumerate(figure.steps):
        rect = Rect(index * pitch, top, (index + 1) * pitch - GAP, bottom)
        room = rect.width - (2 if index else 1) * ARROW_TIP - 2 * BOX_PAD
        canvas.boxes.append(Box(step.id, rect, "step", step.name, canvas.name(step.name, room, NAME_FONT, 2), NAME_FONT,
                                "arrow" if index else "arrow-first"))
    below = bottom + 14
    given = [(index, step.hands_over) for index, step in enumerate(figure.steps) if step.hands_over]
    if given:
        joined = [(f"{_HANDS_OVER}: {text}",) for _, text in given]
        if any(text_width(line, SMALL_FONT, bold=True) > pitch - _HANDOVER_GAP for (line,) in joined):
            joined = [(_HANDS_OVER, text) for _, text in given]
        for (index, _), lines in zip(given, joined):
            seam = (index + 1) * pitch - GAP // 2
            canvas.bars.append(Bar(Rect(seam - _SEAM_W // 2, bottom + 4, seam + _SEAM_W // 2, bottom + 4 + _SEAM_H), "seam"))
            canvas.labels.extend(
                Label(line, seam, bottom + 36 + number * line_height(SMALL_FONT), "middle", SMALL_FONT, "handover", bold=True)
                for number, line in enumerate(lines))
        below = bottom + 36 + (len(joined[0]) - 1) * line_height(SMALL_FONT) + 22
    ends = [canvas.text(step.note, index * pitch + _NOTE_INSET, below, pitch - GAP - 2 * _NOTE_INSET, NOTE_FONT, "note", 3)
            for index, step in enumerate(figure.steps)]
    if figure.loop:
        first, last = canvas.boxes[0], canvas.boxes[-1]
        canvas.lines.append(Line(f"{last.id}→{first.id}", last.id, first.id, "back", (
            (last.rect.cx, top), (last.rect.cx, _LOOP_Y), (first.rect.cx, _LOOP_Y), (first.rect.cx, top))))
        canvas.labels.append(Label(figure.loop, (first.rect.cx + last.rect.cx) // 2, _LOOP_Y - 8, "middle", SMALL_FONT,
                                   "back", bold=True))
    return canvas.messages or canvas.scene("wide", WIDE_W, max(ends) + 4)


def _narrow(figure: ChevronFigure) -> Scene | list[str]:
    canvas = Canvas()
    left = _NARROW_X if figure.loop else 0
    line_x, text_x = left + _NARROW_LINE_INSET, left + _NARROW_TEXT_INSET
    top = 0
    for index, step in enumerate(figure.steps):
        rect = Rect(left, top, NARROW_W, top + _NARROW_BOX_H)
        canvas.boxes.append(Box(step.id, rect, "step", step.name,
                                canvas.name(step.name, rect.width - 2 * BOX_PAD, NAME_FONT, 1), NAME_FONT))
        if index:
            before = canvas.boxes[index - 1]
            canvas.lines.append(Line(f"{before.id}→{step.id}", before.id, step.id, "next",
                                     ((line_x, before.rect.y1), (line_x, top))))
        top = canvas.text(step.note, text_x, rect.y1 + 10, NARROW_W - text_x, NOTE_FONT, "note", 2) + 4
        if step.hands_over:
            canvas.labels.append(Label(f"{_HANDS_OVER}: {step.hands_over}", text_x, top + SMALL_FONT, "start", SMALL_FONT,
                                       "handover", bold=True))
            top += line_height(SMALL_FONT) + 4
        top += 10
    if figure.loop:
        first, last = canvas.boxes[0], canvas.boxes[-1]
        canvas.lines.append(Line(f"{last.id}→{first.id}", last.id, first.id, "back", (
            (left, last.rect.cy), (_NARROW_LOOP_X, last.rect.cy), (_NARROW_LOOP_X, first.rect.cy), (left, first.rect.cy))))
        canvas.labels.append(Label(f"戻る: {figure.loop}", text_x, top + SMALL_FONT - 8, "start", SMALL_FONT, "back", bold=True))
        top += line_height(SMALL_FONT)
    return canvas.messages or canvas.scene("narrow", NARROW_W, top)


def layout_chevron(figure: ChevronFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the steps cannot be drawn."""
    scenes = []
    for draw in (_wide, _narrow):
        scene = draw(figure)
        messages = scene if isinstance(scene, list) else check_scene(scene)
        if messages:
            return messages
        scenes.append(scene)
    return tuple(scenes)
