"""Matrix layout: one row per thing compared, and the row or column that carries the conclusion."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import MatrixCell, MatrixFigure
from .parts import Canvas, Run, runs_height
from .scene import NARROW_W, WIDE_W, Bar, Box, Scene, check_scene

NAME_W = 230
HEAD_H = 56
MIN_ROW_H = 64
HEAD_FONT = 16
NAME_FONT = 16
WORDS_FONT = 16
SENTENCE_FONT = 15
SMALL_FONT = 13
MARK_FONT = 26
MARKS = {"yes": "○", "partial": "△", "no": "×"}
_HEAD_BOX_H = 50
_NAME_BOX_W = 214
_NAME_PAD = 18
_PAD = 20
_RIGHT_PAD = 12
# From the left edge of a mark, or of the three bars of a level, to the words beside it.
_SIGN_W = 36
_BAR_W = 6
_BAR_GAP = 3
_LEVEL_HEIGHTS = (8, 14, 20)
_ROW_PAD = 24
_NARROW_NAME_H = 36
_NARROW_HEAD_H = 26
_NARROW_SIGN_H = 34


def _runs(canvas: Canvas, cell: MatrixCell, width: int) -> list[Run]:
    if not (cell.mark or cell.level):
        return [Run(canvas.wrap(cell.text, width, SENTENCE_FONT, 3), SENTENCE_FONT, "note")]
    runs = [Run(canvas.wrap(cell.text, width - _SIGN_W, WORDS_FONT, 2, bold=True), WORDS_FONT, "cell", bold=True)]
    if cell.note:
        runs.append(Run(canvas.wrap(cell.note, width - _SIGN_W, SMALL_FONT, 2), SMALL_FONT, "source"))
    return runs


def _draw_cell(canvas: Canvas, cell: MatrixCell, runs: list[Run], x: int, center: int) -> None:
    if cell.mark:
        canvas.middle([Run((MARKS[cell.mark],), MARK_FONT, f"mark-{cell.mark}", bold=True)], x + 12, center, "middle")
    elif cell.level:
        for index, height in enumerate(_LEVEL_HEIGHTS):
            left, bottom = x + index * (_BAR_W + _BAR_GAP), center + _LEVEL_HEIGHTS[-1] // 2
            canvas.add(Bar(Rect(left, bottom - height, left + _BAR_W, bottom),
                           "level-on" if index < cell.level else "level-off"))
    canvas.middle(runs, x + (_SIGN_W if cell.mark or cell.level else 0), center)


def _wide(figure: MatrixFigure) -> Scene | list[str]:
    canvas = Canvas()
    chosen, at = figure.highlight or ("", -1)
    count = len(figure.columns)
    edges = [NAME_W + (WIDE_W - NAME_W) * index // count for index in range(count + 1)]
    name_x = _NAME_PAD if chosen == "row" else 0

    canvas.middle([Run((figure.row_axis,), SMALL_FONT, "axis")], name_x, _HEAD_BOX_H // 2)
    canvas.step = 1
    for index, name in enumerate(figure.columns):
        left, right = edges[index], edges[index + 1]
        lines = canvas.name(name, right - left - 2 * _PAD, HEAD_FONT, 2)
        if (chosen, at) == ("column", index):
            canvas.add(Box("highlight", Rect(left, 0, right, _HEAD_BOX_H), "header", name, lines, HEAD_FONT))
        else:
            canvas.middle([Run(lines, HEAD_FONT, "axis", bold=True)], left + _PAD, _HEAD_BOX_H // 2)

    top = HEAD_H
    for index, row in enumerate(figure.rows):
        canvas.step += 1
        lines = canvas.name(row.name, _NAME_BOX_W - 2 * _NAME_PAD, NAME_FONT, 2)
        cells = [_runs(canvas, cell, right - left - _PAD - _RIGHT_PAD)
                 for cell, left, right in zip(row.cells, edges, edges[1:])]
        height = max(MIN_ROW_H, *(runs_height(runs) + _ROW_PAD for runs in cells))
        canvas.rules.append(Rect(0, top - 1, WIDE_W, top))
        center = top + height // 2
        if (chosen, at) == ("row", index):
            canvas.shades.append(Bar(Rect(0, top, WIDE_W, top + height), "highlight"))
            canvas.add(Box("highlight", Rect(0, top, _NAME_BOX_W, top + height), "item", row.name, lines, NAME_FONT))
        else:
            canvas.middle([Run(lines, NAME_FONT, "cell", bold=True)], name_x, center)
        for cell, runs, left in zip(row.cells, cells, edges):
            _draw_cell(canvas, cell, runs, left + _PAD, center)
        top += height
    if chosen == "column":
        canvas.shades.append(Bar(Rect(edges[at], 0, edges[at + 1], top), "highlight"))
    return canvas.messages or canvas.scene("wide", WIDE_W, top)


def _narrow(figure: MatrixFigure) -> Scene | list[str]:
    canvas = Canvas()
    chosen, at = figure.highlight or ("", -1)
    name_x = _NAME_PAD if chosen == "row" else 0
    canvas.middle([Run((figure.row_axis,), SMALL_FONT, "axis")], name_x, 9)
    top = 24
    for index, row in enumerate(figure.rows):
        canvas.step += 1
        canvas.rules.append(Rect(0, top, NARROW_W, top + 1))
        start = top = top + 1
        lines = canvas.name(row.name, NARROW_W - 2 * _NAME_PAD, NAME_FONT, 1)
        if (chosen, at) == ("row", index):
            canvas.add(Box("highlight", Rect(0, top, NARROW_W, top + _NARROW_NAME_H), "item", row.name, lines, NAME_FONT))
        else:
            canvas.middle([Run(lines, NAME_FONT, "cell", bold=True)], name_x, top + _NARROW_NAME_H // 2)
        top += _NARROW_NAME_H
        for number, (column, cell) in enumerate(zip(figure.columns, row.cells)):
            runs = _runs(canvas, cell, NARROW_W - _PAD - _RIGHT_PAD)
            height = max(_NARROW_SIGN_H if cell.mark or cell.level else 0, runs_height(runs))
            bottom = top + _NARROW_HEAD_H + 4 + height + 10
            if (chosen, at) == ("column", number):
                canvas.shades.append(Bar(Rect(0, top, NARROW_W, bottom), "highlight"))
                canvas.add(Box(f"highlight-{index + 1}", Rect(0, top, NARROW_W, top + _NARROW_HEAD_H), "header",
                               column, (column,), SMALL_FONT))
            else:
                canvas.middle([Run((column,), SMALL_FONT, "axis", bold=True)], _PAD, top + _NARROW_HEAD_H // 2)
            _draw_cell(canvas, cell, runs, _PAD, top + _NARROW_HEAD_H + 4 + height // 2)
            top = bottom
        if (chosen, at) == ("row", index):
            canvas.shades.append(Bar(Rect(0, start, NARROW_W, top), "highlight"))
        top += 8
    return canvas.messages or canvas.scene("narrow", NARROW_W, top)


def layout_matrix(figure: MatrixFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the table cannot be drawn."""
    scenes = []
    for draw in (_wide, _narrow):
        scene = draw(figure)
        messages = scene if isinstance(scene, list) else check_scene(scene)
        if messages:
            return messages
        scenes.append(scene)
    return tuple(scenes)
