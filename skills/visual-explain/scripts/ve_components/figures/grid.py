"""Grid diagram layout: the author places the boxes, the shared router finds the lines.

Every row and column keeps free room beside its boxes, so a line that cannot
run straight has a corridor to follow. Nothing is moved to make a line fit.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import product
from typing import Iterator, Sequence

from ..grid_layout import Rect
from .model import GridFigure
from .parts import Canvas
from .routing import Board, Wire, connect, crossings
from .scene import ARROW, BOX_PAD, WIDE_W, Bar, Box, Disc, Label, Line, Point, Scene, check_scene, disc_rect, leaves_edge
from .text import text_width

FONT = 15
REGION_FONT = 13
_REGION_TEXT = 10


@dataclass(frozen=True)
class _Sizes:
    """How large a cell and what stands in it are drawn."""
    row_h: int
    box_gap: int                                # between two boxes in one row
    box_h: int
    region_x: int                               # from the edge of the outer cells to the frame of a region
    region_y: int
    region_baseline: int                        # of the name, below the frame
    region_drop: int                            # with regions the boxes stand lower, so the names have room above them


MAX_COL_W = 216
_PAGE = _Sizes(row_h=104, box_gap=60, box_h=56, region_x=6, region_y=4, region_baseline=15, region_drop=10)
_THUMB = _Sizes(row_h=72, box_gap=52, box_h=52, region_x=4, region_y=1, region_baseline=13, region_drop=8)
PAGE_WIDTHS = tuple(cols * MAX_COL_W for cols in (1, 2, 3, 4, 5))
THUMB_WIDTHS = tuple(cols * MAX_COL_W for cols in (1, 2, 3))
THUMB_HEIGHTS = tuple(rows * _THUMB.row_h for rows in (1, 2, 3))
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

    def __init__(self, figure: GridFigure, thumb: bool) -> None:
        self.sizes = sizes = _THUMB if thumb else _PAGE
        self.col_w = MAX_COL_W if thumb else min(MAX_COL_W, WIDE_W // figure.cols)
        # No wider than its columns: the page centres it, and a phone starts at the first column.
        self.width = figure.cols * self.col_w
        self.height = figure.rows * sizes.row_h
        above = (sizes.row_h - sizes.box_h) // 2 + (sizes.region_drop if figure.regions else 0)
        half_gap = sizes.box_gap // 2
        self.rects = {}
        for node in figure.nodes:
            x, y = (node.col - 1) * self.col_w, (node.row - 1) * sizes.row_h + above
            self.rects[node.id] = Rect(x + half_gap, y, x + node.span_cols * self.col_w - half_gap,
                                       y + (node.span_rows - 1) * sizes.row_h + sizes.box_h)
        self.corridors = [max(above - _EDGE, 1),
                          *(row * sizes.row_h + above - (sizes.row_h - sizes.box_h) // 2 for row in range(1, figure.rows)),
                          min(self.height - 1, self.height - sizes.row_h + above + sizes.box_h + _EDGE)]
        self.channels = [col * self.col_w for col in range(figure.cols + 1)]
        self.channels[0] += half_gap - _EDGE
        self.channels[-1] -= half_gap - _EDGE

    def region(self, region) -> Rect:
        x, y, row_h = self.sizes.region_x, self.sizes.region_y, self.sizes.row_h
        return Rect((region.from_col - 1) * self.col_w + x, (region.from_row - 1) * row_h + y,
                    region.to_col * self.col_w - x, region.to_row * row_h - y)

    def cells(self, rect: Rect) -> tuple[list[int], list[int]]:
        """Middle of every cell a box covers, across and down."""
        half_w, half_h = (self.col_w - self.sizes.box_gap) // 2, self.sizes.box_h // 2
        return list(range(rect.x0 + half_w, rect.x1, self.col_w)), list(range(rect.y0 + half_h, rect.y1, self.sizes.row_h))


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
        canvas.add(Label(region.label, rect.x0 + _REGION_TEXT, rect.y0 + sheet.sizes.region_baseline, "start",
                         REGION_FONT, "region", bold=True))


@lru_cache(maxsize=32)
def grid_scene(figure: GridFigure, *, thumb: bool = False) -> Scene | list[str]:
    """The one scene of a grid diagram, or the reasons it cannot be drawn; ``thumb`` draws the small one of an option.

    A build asks once before drawing and once to draw; a crowded grid takes seconds, so the answer is kept.
    """
    sheet, canvas = _Sheet(figure, thumb), Canvas()
    for node in figure.nodes:
        rect = sheet.rects[node.id]
        canvas.step = 2 * node.row - 1
        canvas.add(Box(node.id, rect, _ROLES[node.tone], node.label,
                       canvas.name(node.label, rect.width - 2 * BOX_PAD, FONT, 2), FONT))
    place = {node.id: (node.col, node.row) for node in figure.nodes}
    for marker in figure.markers:
        canvas.step = 2 * place[marker.target][1] - 1
        canvas.add(Disc(marker.n, sheet.rects[marker.target].x0, sheet.rects[marker.target].y0))
    canvas.step = 0
    _add_regions(figure, sheet, canvas)
    if canvas.messages:
        return canvas.messages
    wires = [Wire(edge.id, edge.source, edge.target, edge.kind, edge.label,
                  sum(abs(a - b) for a, b in zip(place[edge.source], place[edge.target])),
                  2 * max(place[edge.source][1], place[edge.target][1])) for edge in figure.edges]
    board = Board(sheet.rects, sheet.width, sheet.height,
                  frozenset((edge.source, edge.target) for edge in figure.edges if edge.kind != "back"),
                  tuple(map(disc_rect, canvas.discs)))
    connected = connect(wires, board, canvas.labels, lambda wire, placed: _ways(wire, sheet, placed), _SPLIT, _SHORTEN)
    if isinstance(connected, list):
        return connected
    canvas.lines, canvas.labels = connected
    scene = canvas.scene("thumb" if thumb else "wide", sheet.width, sheet.height)
    return check_scene(scene) or scene


def layout_grid(figure: GridFigure) -> tuple[Scene, ...] | list[str]:
    """One wide scene; narrow screens scroll the same scene."""
    scene = grid_scene(figure)
    return scene if isinstance(scene, list) else (scene,)
