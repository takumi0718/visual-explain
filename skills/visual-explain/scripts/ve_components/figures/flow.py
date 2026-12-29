"""Flow layout: lanes are rows, columns follow the longest forward path.

Routes are tried in one fixed order, so the same figure always gives the same
scene. When no clean route or label place exists the layout says so instead of
drawing over something.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import chain, product
from typing import Callable, Iterator, Sequence

from ..grid_layout import Rect
from .model import FlowEdge, FlowFigure
from .routing import EDGE_FONT, Board, Wire, connect, crossings
from .scene import WIDE_W, Box, Label, Line, Point, Scene, check_scene, line_height, renumber
from .text import text_width, wrap_text

LANE_W = 120
AXIS_H = 32
BOX_W = 126
BOX_H = 56
ROW_H = 120
MAX_COL_W = 280
MAX_COLS = 6
MAX_ROWS = 4
FONT = 15
LANE_FONT = 14
_BOX_TEXT_W = BOX_W - 12
_LANE_X = 8
_BAND_GAP = 2
# The first and last corridor run inside their lane, leaving room for a label on the outer side.
_EDGE_CORRIDOR = 20
_SHIFTS = (0, 10, -10)
_PORTS = (0, 18, -18)
# (leaving, entering) heights off the middle of the box sides, for lines that must not join another one.
_SIDE = 16
_SIDE_PORTS = ((0, -_SIDE), (0, _SIDE), (-_SIDE, 0), (_SIDE, 0),
               (-_SIDE, -_SIDE), (_SIDE, _SIDE), (-_SIDE, _SIDE), (_SIDE, -_SIDE))
# Lines that lean towards their source turn this far after the box.
_STUB = 20
_MARGIN = 12
_MIN_GAP = 34
_SPLIT = "段の順番を変えるか、図を分けてください"
_SHORTEN = "短くするか、行き先の箱を別の段へ移すか、図を分けてください"


def _columns(figure: FlowFigure) -> dict[str, int]:
    """Longest path over next/branch lines; validation has already refused cycles."""
    column = {node.id: 0 for node in figure.nodes}
    forward = [edge for edge in figure.edges if edge.kind != "back"]
    for _ in figure.nodes:
        for edge in forward:
            column[edge.target] = max(column[edge.target], column[edge.source] + 1)
    return column


def _longest_way(figure: FlowFigure, column: dict[str, int]) -> list[str]:
    """The boxes along one longest forward path, in order."""
    way = [max(column, key=lambda node_id: column[node_id])]
    while column[way[0]]:
        way.insert(0, next(edge.source for edge in figure.edges
                           if edge.kind != "back" and edge.target == way[0] and column[edge.source] == column[way[0]] - 1))
    return way


def too_many_columns(figure: FlowFigure) -> str | None:
    """Why the forward lines of an acyclic flow need more columns than a page has."""
    column = _columns(figure)
    cols = max(column.values()) + 1
    if cols <= MAX_COLS:
        return None
    return (f"「進む」線をたどると{cols}列になります（上限{MAX_COLS}列）: {' → '.join(_longest_way(figure, column))}。"
            f"この並びの箱を{cols - MAX_COLS}個以上減らすか、図を分けてください")


def _rows(figure: FlowFigure, column: dict[str, int]) -> tuple[dict[str, int], list[tuple[int, int]]] | list[str]:
    """Row of every box and the (first row, row count) of every lane."""
    row: dict[str, int] = {}
    spans: list[tuple[int, int]] = []
    messages: list[str] = []
    top = 0
    for lane in figure.lanes:
        places: dict[int, list[str]] = {}
        for node in figure.nodes:
            if node.lane == lane:
                places.setdefault(column[node.id], []).append(node.id)
        for ids in places.values():
            if len(ids) > 2:
                messages.append(f"段 '{lane}' の同じ列に箱が{len(ids)}個あります（{'、'.join(ids)}。上限2個）。"
                                "どれか1つを別の段へ移すか、図を分けてください")
            for offset, node_id in enumerate(ids):
                row[node_id] = top + offset
        height = min(2, max((len(ids) for ids in places.values()), default=1))
        spans.append((top, height))
        top += height
    if messages:
        return messages
    if top > MAX_ROWS:
        return [f"段が{top}行になります（上限{MAX_ROWS}行）。段をまとめるか、図を分けてください"]
    return row, spans


@dataclass(frozen=True)
class _ColumnPlan:
    """Left edge of every column, and the x where lines run down before and after each one."""
    lefts: tuple[int, ...]
    channels: tuple[int, ...]


def _lean(lefts: Sequence[int], channels: Sequence[int]) -> _ColumnPlan:
    """Lines turn right after the source box, so the rest of the gap is free for a label."""
    inner = (left + BOX_W + min(_STUB, (after - left - BOX_W) // 2) for left, after in zip(lefts, lefts[1:]))
    return _ColumnPlan(tuple(lefts), (channels[0], *inner, channels[-1]))


def _column_plans(figure: FlowFigure, column: dict[str, int], cols: int) -> Iterator[_ColumnPlan]:
    """Even columns first, then early turns, then wider gaps where a label has to stand."""
    col_w = min(MAX_COL_W, (WIDE_W - LANE_W) // cols)
    lefts = [LANE_W + c * col_w + (col_w - BOX_W) // 2 for c in range(cols)]
    channels = [LANE_W + c * col_w for c in range(cols + 1)]
    yield _ColumnPlan(tuple(lefts), tuple(channels))
    yield _lean(lefts, channels)
    if cols == 1:
        return
    needs = [_MIN_GAP] * (cols - 1)
    for edge in figure.edges:
        if edge.label and edge.kind != "back":
            gap = column[edge.target] - 1
            needs[gap] = max(needs[gap], text_width(edge.label, EDGE_FONT, bold=True) + 2 * _STUB)
    spare = WIDE_W - LANE_W - 2 * _MARGIN - cols * BOX_W - sum(needs)
    if spare < 0:
        return
    left, wide = LANE_W + _MARGIN, []
    for need in (*needs, 0):
        wide.append(left)
        left += BOX_W + min(need + spare // (cols - 1), MAX_COL_W - BOX_W)
    yield _lean(wide, [LANE_W, wide[-1] + BOX_W + _MARGIN])


class _Sheet:
    """Box rectangles plus the corridors between rows and the channels between columns."""

    def __init__(self, rects: dict[str, Rect], rows: int, columns: _ColumnPlan) -> None:
        self.rects = rects
        self.column = {left: index for index, left in enumerate(columns.lefts)}
        self.channels = columns.channels
        self.height = AXIS_H + rows * ROW_H
        self.corridors = ([AXIS_H + _EDGE_CORRIDOR] + [AXIS_H + r * ROW_H for r in range(1, rows)]
                          + [self.height - _EDGE_CORRIDOR])

    def before(self, rect: Rect) -> int:
        return self.channels[self.column[rect.x0]]

    def after(self, rect: Rect) -> int:
        return self.channels[self.column[rect.x0] + 1]

    def near(self, source: Rect, target: Rect) -> list[int]:
        return sorted(self.corridors, key=lambda y: (abs(y - source.cy) + abs(y - target.cy), y))


def _forward_routes(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[Sequence[Point]]:
    """Out of the right side and into the left side with few bends."""
    yield from _short_routes(source, target, sheet, 0, 0)
    yield from _corridor_routes(source, target, sheet, 0, 0)


def _short_routes(source: Rect, target: Rect, sheet: _Sheet, leave: int, enter: int) -> Iterator[Sequence[Point]]:
    """Straight across, or with one run up or down in the gap beside either box."""
    start, end = (source.x1, source.cy + leave), (target.x0, target.cy + enter)
    if start[1] == end[1]:
        yield start, end
    if source.cy == target.cy:
        return
    for gap in (sheet.after(source), sheet.before(target)):
        for shift in _SHIFTS:
            yield start, (gap + shift, start[1]), (gap + shift, end[1]), end


def _corridor_routes(source: Rect, target: Rect, sheet: _Sheet, leave: int, enter: int) -> Iterator[Sequence[Point]]:
    """Along a corridor between two rows."""
    start, end = (source.x1, source.cy + leave), (target.x0, target.cy + enter)
    for corridor in sheet.near(source, target):
        for across, first, second in product(_SHIFTS, repeat=3):
            x1, x2, y = sheet.after(source) + first, sheet.before(target) + second, corridor + across
            yield start, (x1, start[1]), (x1, y), (x2, y), (x2, end[1]), end


def _side_routes(ways: Callable[..., Iterator[Sequence[Point]]], source: Rect, target: Rect, sheet: _Sheet,
                 placed: Sequence[Line]) -> Iterator[Sequence[Point]]:
    """The same ways from and to other heights of the box sides, those that cross the fewest lines first."""
    found = [points for ports in _SIDE_PORTS for points in ways(source, target, sheet, *ports)]
    yield from sorted(found, key=lambda points: crossings(points, placed))


def _arches(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[Sequence[Point]]:
    """For two boxes in one row with no room between them: over or under the row, roomier side first."""
    if source.cy != target.cy:
        return
    for corridor in sorted(sheet.near(source, target)[:2], key=lambda y: -abs(y - source.cy)):
        side = (source.y1, target.y1) if corridor > source.cy else (source.y0, target.y0)
        for across, leave, enter in product(_SHIFTS, _PORTS, _PORTS):
            x1, x2, y = source.cx + leave, target.cx + enter, corridor + across
            yield (x1, side[0]), (x1, y), (x2, y), (x2, side[1])


def _back_routes(source: Rect, target: Rect, sheet: _Sheet) -> Iterator[Sequence[Point]]:
    """Out of the top or bottom, along a corridor, and into the target's top, bottom or left side."""
    corridors = sheet.near(source, target)
    for corridor in corridors:
        out = source.y1 if corridor > source.cy else source.y0
        into = target.y1 if corridor > target.cy else target.y0
        for shift, enter, leave in product(_SHIFTS, _PORTS, _PORTS):
            x1, x2, y = source.cx + leave, target.cx + enter, corridor + shift
            yield (x1, out), (x1, y), (x2, y), (x2, into)
    for corridor in corridors:
        out = source.y1 if corridor > source.cy else source.y0
        for shift, enter, leave, aside in product(_SHIFTS, _PORTS, _PORTS, _SHIFTS):
            x1, x2, y = source.cx + leave, sheet.before(target) + aside, corridor + shift
            yield (x1, out), (x1, y), (x2, y), (x2, target.cy + enter), (target.x0, target.cy + enter)


def _ways(wire: Wire, sheet: _Sheet, placed: Sequence[Line]) -> Iterator[Sequence[Point]]:
    """Every way a line may take, best first."""
    source, target = sheet.rects[wire.source], sheet.rects[wire.target]
    if wire.relation == "back":
        return _back_routes(source, target, sheet)
    arches = sorted(_arches(source, target, sheet), key=lambda points: crossings(points, placed))
    beside = _side_routes(_short_routes, source, target, sheet, placed)
    # An arch has room for a label; without one, the straighter way beside another line reads better.
    return chain(_forward_routes(source, target, sheet), *((arches, beside) if wire.label else (beside, arches)),
                 _side_routes(_corridor_routes, source, target, sheet, placed))


def _lane_labels(figure: FlowFigure, spans: Sequence[tuple[int, int]]) -> list[Label] | list[str]:
    labels = [Label(figure.lane_axis, _LANE_X, 20, "start", EDGE_FONT, "axis"),
              Label("左から右へ進む", WIDE_W - _LANE_X, 20, "end", EDGE_FONT, "axis")]
    for lane, (top, height) in zip(figure.lanes, spans):
        lines = wrap_text(lane, LANE_W - _LANE_X - 4, LANE_FONT, max_lines=3, bold=True)
        if lines is None:
            return [f"段の名前「{lane}」が欄に入りません。短くするか、言い換えてください"]
        step = line_height(LANE_FONT)
        middle = AXIS_H + top * ROW_H + height * ROW_H // 2
        first = middle + 5 - (len(lines) - 1) * step // 2
        labels.extend(Label(text, _LANE_X, first + i * step, "start", LANE_FONT, "lane", bold=True)
                      for i, text in enumerate(lines))
    return labels


def _box_step(col: int) -> int:
    """Per column: the lines that lead into it, its boxes, then the lines that go back from it."""
    return 3 * col + 1


def _line_step(edge: FlowEdge, column: dict[str, int]) -> int:
    return _box_step(column[edge.source]) + 1 if edge.kind == "back" else _box_step(column[edge.target]) - 1


def layout_flow(figure: FlowFigure) -> tuple[Scene, ...] | list[str]:
    """One wide scene, or the reasons it cannot be drawn; narrow screens scroll the same scene."""
    column = _columns(figure)
    messages = [f"戻る線 '{edge.id}' が先の列へ進んでいます。戻る先を直すか、kind を next / branch にしてください"
                for edge in figure.edges if edge.kind == "back" and column[edge.target] > column[edge.source]]
    crowded = too_many_columns(figure)
    if crowded:
        messages.append(crowded)
    placed_rows = _rows(figure, column)
    if isinstance(placed_rows, list):
        messages.extend(placed_rows)
    if messages:
        return messages
    row, spans = placed_rows

    first = None
    for plan in _column_plans(figure, column, max(column.values()) + 1):
        result = _draw(figure, column, row, spans, plan)
        if isinstance(result, tuple):
            return result
        first = first or result
    return first


def _draw(figure: FlowFigure, column: dict[str, int], row: dict[str, int], spans: Sequence[tuple[int, int]],
          plan: _ColumnPlan) -> tuple[Scene, ...] | list[str]:
    messages: list[str] = []
    boxes: list[Box] = []
    for node in figure.nodes:
        x = plan.lefts[column[node.id]]
        y = AXIS_H + row[node.id] * ROW_H + (ROW_H - BOX_H) // 2
        lines = wrap_text(node.name, _BOX_TEXT_W, FONT, max_lines=2, bold=True)
        if lines is None:
            messages.append(f"箱 '{node.id}' の名前「{node.name}」が箱に入りません"
                            f"（単語の幅の上限は約{_BOX_TEXT_W}px）。短くするか、言い換えてください")
            continue
        boxes.append(Box(node.id, Rect(x, y, x + BOX_W, y + BOX_H), "step", node.name, lines, FONT,
                         step=_box_step(column[node.id])))
    axis_labels = _lane_labels(figure, spans)
    if isinstance(axis_labels[0], str):
        messages.extend(axis_labels)
    if messages:
        return messages

    sheet = _Sheet({box.id: box.rect for box in boxes}, sum(height for _top, height in spans), plan)
    wires = [Wire(edge.id, edge.source, edge.target, edge.kind, edge.label, abs(column[edge.target] - column[edge.source]),
                  _line_step(edge, column))
             for edge in figure.edges]
    board = Board(sheet.rects, WIDE_W, sheet.height,
                  frozenset((edge.source, edge.target) for edge in figure.edges if edge.kind != "back"))
    connected = connect(wires, board, axis_labels, lambda wire, placed: _ways(wire, sheet, placed), _SPLIT, _SHORTEN)
    if isinstance(connected, list):
        return connected
    lines, labels = connected
    bands = tuple(Rect(0, AXIS_H + top * ROW_H + (_BAND_GAP if top else -_BAND_GAP), WIDE_W, AXIS_H + (top + height) * ROW_H - _BAND_GAP)
                  for top, height in spans)
    scene = renumber(Scene("wide", WIDE_W, sheet.height, tuple(boxes), tuple(lines), tuple(labels), bands=bands))
    return check_scene(scene) or (scene,)
