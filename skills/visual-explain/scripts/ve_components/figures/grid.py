"""Grid diagram layout: the author places the boxes, the shared router finds the lines.

Every row and column keeps free room beside its boxes, so a line that cannot
run straight has a corridor to follow. Nothing is moved to make a line fit.
"""
from __future__ import annotations

from itertools import product
from typing import Iterator, Sequence

from ..grid_layout import Rect
from .model import GridFigure
from .parts import Canvas
from .routing import Board, Wire, connect, crossings
from .scene import ARROW, BOX_PAD, WIDE_W, Bar, Box, Disc, Label, Line, Point, Scene, check_scene, disc_rect, leaves_edge
from .text import text_width

MAX_COL_W = 216
ROW_H = 104
BOX_GAP = 60
BOX_H = 56
FONT = 15
REGION_FONT = 13
_REGION_X = 6
_REGION_Y = 4
_REGION_TEXT = 10
# With regions the boxes stand lower, so the name of a region has room above them.
_REGION_DROP = 10
# The narrowest place left of a box where a line still has room for its arrowhead.
_EDGE = ARROW + 4
_PORT = 16
_SHIFTS = (0, 10, -10, 20, -20)
_FEW_SHIFTS = (0, 10, -10)
_ROLES = {"base": "soft", "primary": "step", "warning": "caution"}
_SPLIT = "箱の場所を変えるか、図を分けてください"
_SHORTEN = "短くするか、箱の間をあけるか、図を分けてください"
_LEFT, _RIGHT, _UP, _DOWN = (-1, 0), (1, 0), (0, -1), (0, 1)

_Way = tuple[int, tuple[Point, ...]]


class _Sheet:
    """Cell sizes, box rectangles, and the free rows and columns between the boxes."""

    def __init__(self, figure: GridFigure) -> None:
        self.col_w = min(MAX_COL_W, WIDE_W // figure.cols)
        self.left = (WIDE_W - figure.cols * self.col_w) // 2
        self.height = figure.rows * ROW_H
        above = (ROW_H - BOX_H) // 2 + (_REGION_DROP if figure.regions else 0)
        self.rects = {node.id: Rect(self.left + (node.col - 1) * self.col_w + BOX_GAP // 2, (node.row - 1) * ROW_H + above,
                                    self.left + (node.col - 1 + node.span_cols) * self.col_w - BOX_GAP // 2,
                                    (node.row - 1 + node.span_rows - 1) * ROW_H + above + BOX_H)
                      for node in figure.nodes}
        gap = ROW_H - BOX_H
        self.corridors = [max(above - _EDGE, 1), *(row * ROW_H + above - gap // 2 for row in range(1, figure.rows)),
                          min(self.height - 1, self.height - ROW_H + above + BOX_H + _EDGE)]
        self.channels = [self.left + col * self.col_w for col in range(figure.cols + 1)]
        self.channels[0] += BOX_GAP // 2 - _EDGE
        self.channels[-1] -= BOX_GAP // 2 - _EDGE

    def region(self, region) -> Rect:
        return Rect(self.left + (region.from_col - 1) * self.col_w + _REGION_X, (region.from_row - 1) * ROW_H + _REGION_Y,
                    self.left + region.to_col * self.col_w - _REGION_X, region.to_row * ROW_H - _REGION_Y)

    def cells(self, rect: Rect) -> tuple[list[int], list[int]]:
        """Middle of every cell a box covers, across and down."""
        half_w, half_h = (self.col_w - BOX_GAP) // 2, BOX_H // 2
        return list(range(rect.x0 + half_w, rect.x1, self.col_w)), list(range(rect.y0 + half_h, rect.y1, ROW_H))


def _ports(rect: Rect, side: tuple[int, int], sheet: _Sheet) -> list[tuple[int, Point]]:
    """(rank, point) on one side: the middle, the middles of the covered cells, then a little beside them."""
    across, down = sheet.cells(rect)
    middles = [rect.cy, *down] if side[0] else [rect.cx, *across]
    ordered = dict.fromkeys(middles)
    ranked = [(0, at) for at in ordered] + [(1, at + shift) for at in ordered for shift in (-_PORT, _PORT)]
    edge = {_LEFT: rect.x0, _RIGHT: rect.x1, _UP: rect.y0, _DOWN: rect.y1}[side]
    return [(rank, (edge, at) if side[0] else (at, edge)) for rank, at in ranked]


def _joins(source: Rect, target: Rect, out: tuple[int, int], into: tuple[int, int], sheet: _Sheet) -> list[tuple[int, Point, Point]]:
    return [(a + b, start, end) for (a, start), (b, end) in product(_ports(source, out, sheet), _ports(target, into, sheet))]


def _straight(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[_Way]:
    for out, into in ((_RIGHT, _LEFT), (_LEFT, _RIGHT), (_DOWN, _UP), (_UP, _DOWN)):
        across = 1 if out[0] else 0
        for rank, start, end in _joins(source, target, out, into, sheet):
            if start[across] == end[across]:
                yield rank, (start, end)


def _one_bend(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[_Way]:
    for side, end_side in product((_RIGHT, _LEFT), (_UP, _DOWN)):
        for rank, start, end in _joins(source, target, side, end_side, sheet):
            yield rank, (start, (end[0], start[1]), end)
        for rank, start, end in _joins(source, target, end_side, side, sheet):
            yield rank, (start, (start[0], end[1]), end)


def _facing(line: int, rect: Rect, across: bool) -> tuple[int, int]:
    """The side of a box that looks at a corridor (a y) or a channel (an x)."""
    if across:
        return _RIGHT if line > rect.cx else _LEFT
    return _DOWN if line > rect.cy else _UP


def _two_bends(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[_Way]:
    """Along one corridor or one channel."""
    for x, shift in product(sheet.channels, _SHIFTS):
        for rank, start, end in _joins(source, target, _facing(x, source, True), _facing(x, target, True), sheet):
            yield rank, (start, (x + shift, start[1]), (x + shift, end[1]), end)
    for y, shift in product(sheet.corridors, _SHIFTS):
        for rank, start, end in _joins(source, target, _facing(y, source, False), _facing(y, target, False), sheet):
            yield rank, (start, (start[0], y + shift), (end[0], y + shift), end)


def _beside(lines: Sequence[int], low: int, high: int) -> list[int]:
    """The nearest free line on either side of a box."""
    return [*[line for line in lines if line < low][-1:], *[line for line in lines if line > high][:1]]


def _three_bends(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[_Way]:
    """Along a channel beside one box and a corridor beside the other."""
    for x, y in product(_beside(sheet.channels, source.x0, source.x1), _beside(sheet.corridors, target.y0, target.y1)):
        for rank, start, end in _joins(source, target, _facing(x, source, True), _facing(y, target, False), sheet):
            for dx, dy in product(_FEW_SHIFTS, repeat=2):
                yield rank, (start, (x + dx, start[1]), (x + dx, y + dy), (end[0], y + dy), end)
    for y, x in product(_beside(sheet.corridors, source.y0, source.y1), _beside(sheet.channels, target.x0, target.x1)):
        for rank, start, end in _joins(source, target, _facing(y, source, False), _facing(x, target, True), sheet):
            for dx, dy in product(_FEW_SHIFTS, repeat=2):
                yield rank, (start, (start[0], y + dy), (x + dx, y + dy), (x + dx, end[1]), end)


def _four_bends(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[_Way]:
    """Out to a channel, along any corridor, and in from another channel; or the same turned by 90 degrees."""
    for first, y, last in product(_beside(sheet.channels, source.x0, source.x1), sheet.corridors,
                                  _beside(sheet.channels, target.x0, target.x1)):
        for rank, start, end in _joins(source, target, _facing(first, source, True), _facing(last, target, True), sheet):
            for shift in _FEW_SHIFTS:
                yield rank, (start, (first + shift, start[1]), (first + shift, y + shift), (last + shift, y + shift),
                             (last + shift, end[1]), end)
    for first, x, last in product(_beside(sheet.corridors, source.y0, source.y1), sheet.channels,
                                  _beside(sheet.corridors, target.y0, target.y1)):
        for rank, start, end in _joins(source, target, _facing(first, source, False), _facing(last, target, False), sheet):
            for shift in _FEW_SHIFTS:
                yield rank, (start, (start[0], first + shift), (x + shift, first + shift), (x + shift, last + shift),
                             (end[0], last + shift), end)


def _length(points: Sequence[Point]) -> int:
    return sum(abs(xa - xb) + abs(ya - yb) for (xa, ya), (xb, yb) in zip(points, points[1:]))


def _ways(wire: Wire, sheet: _Sheet, placed: Sequence[Line]) -> Iterator[Sequence[Point]]:
    """Few bends first; then the middle of the sides, fewer crossings, and the shorter way."""
    source, target = sheet.rects[wire.source], sheet.rects[wire.target]
    for shape in (_straight, _one_bend, _two_bends, _three_bends, _four_bends):
        outward = (way for way in shape(source, target, sheet)
                   if leaves_edge(way[1][0], way[1][1], source) and leaves_edge(way[1][-1], way[1][-2], target))
        found = sorted(outward, key=lambda way: (way[0], crossings(way[1], placed), _length(way[1])))
        yield from (points for _rank, points in found)


def _add_regions(figure: GridFigure, sheet: _Sheet, canvas: Canvas) -> None:
    for region in figure.regions:
        rect = sheet.region(region)
        canvas.shades.append(Bar(rect, "region"))
        if text_width(region.label, REGION_FONT, bold=True) > rect.width - _REGION_TEXT:
            canvas.messages.append(f"囲みの名前「{region.label}」が囲みに収まりません。短くするか、囲みを広げてください")
        canvas.labels.append(Label(region.label, rect.x0 + _REGION_TEXT, rect.y0 + 15, "start", REGION_FONT, "region", bold=True))


def grid_scene(figure: GridFigure) -> Scene | list[str]:
    """The one scene of a grid diagram, or the reasons it cannot be drawn."""
    sheet, canvas = _Sheet(figure), Canvas()
    for node in figure.nodes:
        rect = sheet.rects[node.id]
        canvas.boxes.append(Box(node.id, rect, _ROLES[node.tone], node.label,
                                canvas.name(node.label, rect.width - 2 * BOX_PAD, FONT, 2), FONT))
    _add_regions(figure, sheet, canvas)
    canvas.discs.extend(Disc(marker.n, sheet.rects[marker.target].x0, sheet.rects[marker.target].y0) for marker in figure.markers)
    if canvas.messages:
        return canvas.messages
    place = {node.id: (node.col, node.row) for node in figure.nodes}
    wires = [Wire(edge.id, edge.source, edge.target, edge.kind, edge.label,
                  sum(abs(a - b) for a, b in zip(place[edge.source], place[edge.target]))) for edge in figure.edges]
    board = Board(sheet.rects, WIDE_W, sheet.height,
                  frozenset((edge.source, edge.target) for edge in figure.edges if edge.kind != "back"),
                  tuple(map(disc_rect, canvas.discs)))
    connected = connect(wires, board, canvas.labels, lambda wire, placed: _ways(wire, sheet, placed), _SPLIT, _SHORTEN)
    if isinstance(connected, list):
        return connected
    canvas.lines, canvas.labels = connected
    scene = canvas.scene("wide", WIDE_W, sheet.height)
    return check_scene(scene) or scene


def layout_grid(figure: GridFigure) -> tuple[Scene, ...] | list[str]:
    """One wide scene; narrow screens scroll the same scene."""
    scene = grid_scene(figure)
    return scene if isinstance(scene, list) else (scene,)
