"""Find ways and label places for lines between fixed boxes.

A figure hands over its boxes and, for each line, candidate ways in the order
it likes them. The first way that runs clear is taken. When a label finds no
place, a line takes its next way; when nothing works the author is told why.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterator, Sequence

from ..grid_layout import Rect
from .scene import ARROW, Label, Line, Point, label_rect, lines_merge, own_part, segment_hits, segments, unwritten_ways

EDGE_FONT = 13
# A shorter step in the middle of a line reads as a broken box or a slip, not as a path.
_KINK = 24
_ATTEMPTS = 60
# Lines keep this far from boxes they do not touch.
_CLEARANCE = 4


@dataclass(frozen=True)
class Wire:
    """One line to draw."""
    id: str
    source: str
    target: str
    relation: str
    label: str
    span: int                                   # shorter wires are routed first
    step: int = 0                               # when the line and its words appear


@dataclass(frozen=True)
class Board:
    """What the lines must respect."""
    rects: dict[str, Rect]
    width: int
    height: int
    written: frozenset[tuple[str, str]]
    blocked: tuple[Rect, ...] = ()              # lines and labels stay out (number discs)


Candidates = Callable[[Wire, Sequence[Line]], Iterator[Sequence[Point]]]
_Tried = frozenset[tuple[str, tuple[Point, ...]]]


def _tidy(points: Sequence[Point]) -> tuple[Point, ...] | None:
    """Drop empty segments and straight joints; None when the line doubles back on itself."""
    result: list[Point] = []
    for point in points:
        if result and point == result[-1]:
            continue
        if len(result) > 1:
            (ax, ay), (bx, by) = result[-2], result[-1]
            if ax == bx == point[0] or ay == by == point[1]:
                if (bx - ax) * (point[0] - bx) + (by - ay) * (point[1] - by) < 0:
                    return None
                result.pop()
        result.append(point)
    return tuple(result) if len(result) > 1 else None


def crossings(points: Sequence[Point], placed: Sequence[Line]) -> int:
    """How many placed lines the points would cross."""
    def cross(a: Point, b: Point, c: Point, d: Point) -> bool:
        return (min(a[0], b[0]) < c[0] == d[0] < max(a[0], b[0]) and min(c[1], d[1]) < a[1] == b[1] < max(c[1], d[1]))
    return sum(cross(a, b, c, d) or cross(c, d, a, b)
               for a, b in segments(points) for line in placed for c, d in segments(line.points))


def _kinked(points: Sequence[Point]) -> bool:
    """A short step in the middle of a line folds it back beside itself or leaves a small jog."""
    inner = list(segments(points))[1:-1]
    return any(abs(xb - xa) + abs(yb - ya) < _KINK for (xa, ya), (xb, yb) in inner)


def _same_way(first: Sequence[Point], second: Sequence[Point]) -> bool:
    """True when two routes differ only by the small shifts that keep lines apart."""
    return len(first) == len(second) and all(
        abs(xa - xb) <= _KINK and abs(ya - yb) <= _KINK for (xa, ya), (xb, yb) in zip(first, second))


def _grown(rect: Rect, by: int) -> Rect:
    return Rect(rect.x0 - by, rect.y0 - by, rect.x1 + by, rect.y1 + by)


def _fits(line: Line, board: Board, placed: Sequence[Line], fixed: Sequence[Label]) -> bool:
    pieces = list(segments(line.points))
    (xa, ya), (xb, yb) = pieces[-1]
    if abs(xa - xb) + abs(ya - yb) < ARROW + 2:
        return False
    if any(not (0 < x < board.width and 0 < y < board.height) for x, y in line.points):
        return False
    for node_id, rect in board.rects.items():
        blocked = _grown(rect, _CLEARANCE)
        checked = pieces
        if node_id == line.source:
            checked, blocked = checked[1:], rect
        if node_id == line.target:
            checked, blocked = checked[:-1], rect
        if any(segment_hits(a, b, blocked) for a, b in checked):
            return False
    if any(segment_hits(a, b, rect) for a, b in pieces for rect in (*board.blocked, *map(label_rect, fixed))):
        return False
    return not any(lines_merge(other, line) for other in placed) and not unwritten_ways([*placed, line], board.written)


def _label_places(text: str, points: Sequence[Point]) -> Iterator[Label]:
    """Beside the longest straight first; above then below, or right then left; middle before quarters."""
    pieces = sorted(segments(points), key=lambda s: -(abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1])))
    for (xa, ya), (xb, yb) in pieces:
        for quarter in (2, 1, 3):
            x, y = xa + (xb - xa) * quarter // 4, ya + (yb - ya) * quarter // 4
            if ya == yb:
                yield Label(text, x, y - 7, "middle", EDGE_FONT, "edge", bold=True)
                yield Label(text, x, y + 17, "middle", EDGE_FONT, "edge", bold=True)
            else:
                yield Label(text, x + 7, y + 5, "start", EDGE_FONT, "edge", bold=True)
                yield Label(text, x - 7, y + 5, "end", EDGE_FONT, "edge", bold=True)


def _place_label(wire: Wire, line: Line, lines: Sequence[Line], labels: Sequence[Label],
                 board: Board) -> Label | None:
    others = [other for other in lines if other.id != line.id]
    role = "back" if wire.relation == "back" else "edge"
    for label in _label_places(wire.label, own_part(line, others) or line.points):
        rect = label_rect(label)
        if (rect.x0 >= 0 and rect.x1 <= board.width and rect.y0 >= 0 and rect.y1 <= board.height
                and not any(rect.overlaps(box) for box in (*board.rects.values(), *board.blocked))
                and not any(rect.overlaps(label_rect(other)) for other in labels)
                and not any(segment_hits(a, b, rect) for other in lines for a, b in segments(other.points))):
            return Label(label.text, label.x, label.y, label.anchor, label.font, role, bold=True, line=wire.id,
                         step=wire.step)
    return None


def _in_the_way(line: Line, lines: Sequence[Line], board: Board, text: str) -> list[Line]:
    """Other lines running through a place where the label could stand if they were elsewhere."""
    others = [other for other in lines if other.id != line.id]
    found: list[Line] = []
    for label in _label_places(text, own_part(line, others) or line.points):
        rect = label_rect(label)
        if any(rect.overlaps(box) for box in (*board.rects.values(), *board.blocked)):
            continue
        found.extend(other for other in others if other not in found
                     and any(segment_hits(a, b, rect) for a, b in segments(other.points)))
    return found


def _route(wire: Wire, board: Board, placed: Sequence[Line], fixed: Sequence[Label], candidates: Candidates,
           tried: _Tried) -> Line | None:
    """The first way that fits; a labelled line prefers a way with room for its label."""
    first = None
    for candidate in candidates(wire, placed):
        points = _tidy(candidate)
        if points is None or any(wire.id == name and _same_way(points, old) for name, old in tried) or _kinked(points):
            continue
        line = Line(wire.id, wire.source, wire.target, wire.relation, points, step=wire.step)
        if not _fits(line, board, placed, fixed):
            continue
        if not wire.label or _place_label(wire, line, [*placed, line], fixed, board):
            return line
        first = first or line
    return first


def connect(wires: Sequence[Wire], board: Board, fixed: Sequence[Label], candidates: Candidates, advice: str,
            label_advice: str) -> tuple[list[Line], list[Label]] | list[str]:
    """Lines and labels with the fewest detours that give every label a place, ``fixed`` labels included.

    When a label finds no room, either its own line or a line that runs through
    one of its places takes its next way. Fewer detours are tried first, up to a fixed number of attempts.
    ``advice`` ends the message about a line without a way, ``label_advice`` the one about a label without a place.
    """
    first = None
    queue: list[_Tried] = [frozenset()]
    for tried in queue:
        lines, labels, crowded, messages = _connect_once(wires, board, fixed, candidates, tried, advice, label_advice)
        if not messages:
            return lines, labels
        first = first or messages
        if crowded is None:
            continue
        text = next(wire.label for wire in wires if wire.id == crowded.id)
        for line in (crowded, *_in_the_way(crowded, lines, board, text)):
            detour = tried | {(line.id, line.points)}
            if len(queue) < _ATTEMPTS and detour not in queue:
                queue.append(detour)
    return first


def _connect_once(wires: Sequence[Wire], board: Board, fixed: Sequence[Label], candidates: Candidates, tried: _Tried,
                  advice: str, label_advice: str) -> tuple[list[Line], list[Label], Line | None, list[str]]:
    """Lines, labels, the first line left without a label, and what to tell the author."""
    messages: list[str] = []
    # Forward lines first and short ones before long ones: a detour costs a long line least.
    routed: dict[str, Line] = {}
    for wire in sorted(wires, key=lambda wire: (wire.relation == "back", wire.span)):
        line = _route(wire, board, list(routed.values()), fixed, candidates, tried)
        if line is None:
            messages.append(f"線 '{wire.id}' を、ほかの箱や線に重ねずに引けません。{advice}")
        else:
            routed[wire.id] = line
    if messages:
        return [], [], None, messages

    labels, crowded = list(fixed), None
    lines = [routed[wire.id] for wire in wires]
    # The tightest lines choose first; a long line has more places to give.
    for wire in sorted((w for w in wires if w.label), key=lambda w: w.span):
        label = _place_label(wire, routed[wire.id], lines, labels, board)
        if label is None:
            crowded = crowded or routed[wire.id]
            messages.append(f"線 '{wire.id}' のラベル「{wire.label}」を置く場所がありません。{label_advice}")
        else:
            labels.append(label)
    return lines, labels, crowded, messages
