"""The scene shared by every figure: boxes, lines, labels and bars in integer px.

Layout functions turn meaning into a Scene; ``check_scene`` lists every reason
the scene would not read cleanly. Nothing here repairs a scene.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import chain
from typing import Collection, Iterator, Sequence

from ..grid_layout import Rect
from .text import text_width

WIDE_W = 1080
NARROW_W = 358
MAX_HEIGHT = 520
ARROW = 10
ARROW_HALF = 6
BOX_PAD = 6
RELATIONS = ("next", "branch", "back", "support", "split")
# These lines name a belonging, not a direction, so they carry no arrowhead.
HEADLESS = frozenset({"support", "split"})
SHAPES = ("rect", "arrow", "arrow-first", "tier")
# How deep the notch and the point of an arrow-shaped box are.
ARROW_TIP = 20
# The small line under the name of a box, and how far below it stands.
CAPTION_FONT, CAPTION_STEP = 13, 21
DISC_R = 11
DOT_R = 5
KEY_DOT_R = 6
# Half the width a trend is drawn with; the emphasised one is thicker.
_TREND_HALF, _KEY_TREND_HALF = 1, 3
# Two parallel lines closer than this read as one.
_LINE_GAP = 6
# Room the last segment needs beyond the arrowhead itself.
_ARROW_STEM = 2

Point = tuple[int, int]


# ``step`` says when a part appears while the figure is built up: parts with the
# same number come together, and 0 is the ground that is always there.


@dataclass(frozen=True)
class Box:
    """A named box; its text is measured bold.

    An ``arrow`` box points right and has a notch on its left side
    (``arrow-first`` has none). A ``tier`` is a trapezoid whose top side is
    ``slant`` shorter at both ends. ``rect`` is always the rectangle around it.
    With ``top`` the first baseline stands that far below the upper side instead
    of centred; ``caption`` is one small line under the name.
    """
    id: str
    rect: Rect
    role: str
    label: str
    lines: tuple[str, ...]
    font: int
    shape: str = "rect"
    slant: int = 0
    top: int = 0
    caption: str = ""
    step: int = 0


@dataclass(frozen=True)
class Label:
    """One line of text outside a box; ``y`` is the baseline. ``tail`` follows in its own size, as a unit does.

    ``line`` is the id of the line these words belong to.
    """
    text: str
    x: int
    y: int
    anchor: str
    font: int
    role: str
    bold: bool = False
    tail: str = ""
    tail_font: int = 0
    line: str = ""
    step: int = 0


@dataclass(frozen=True)
class Line:
    """An orthogonal line; the first ``stem`` points are drawn as the shared solid stem."""
    id: str
    source: str
    target: str
    relation: str
    points: tuple[Point, ...]
    stem: int = 0
    certainty: str | None = None
    arrow: bool = True
    key: bool = False                           # the emphasised way through the figure
    step: int = 0


@dataclass(frozen=True)
class Bar:
    rect: Rect
    role: str
    step: int = 0


@dataclass(frozen=True)
class Disc:
    """A numbered circle around (x, y)."""
    n: int
    x: int
    y: int
    step: int = 0


@dataclass(frozen=True)
class Trend:
    """How one amount moved: a straight line between two dots, the only line that may be slanted."""
    start: Point
    end: Point
    key: bool
    step: int = 0

    @property
    def dot_r(self) -> int:
        return KEY_DOT_R if self.key else DOT_R


@dataclass(frozen=True)
class Climb:
    """An arrow straight up from ``foot`` to ``tip``."""
    x: int
    tip: int
    foot: int
    key: bool
    step: int = 0

    @property
    def shaft(self) -> Rect:
        half = 2 if self.key else 1
        return Rect(self.x - half, self.tip + ARROW, self.x + half, self.foot)

    @property
    def rect(self) -> Rect:
        return Rect(self.x - ARROW_HALF, self.tip, self.x + ARROW_HALF, self.foot)


@dataclass(frozen=True)
class Scene:
    """``shades`` are surfaces text may stand on; text may never touch ``bars``, ``trends`` or ``climbs``."""
    viewport: str
    width: int
    height: int
    boxes: tuple[Box, ...]
    lines: tuple[Line, ...]
    labels: tuple[Label, ...]
    bars: tuple[Bar, ...] = ()
    bands: tuple[Rect, ...] = ()
    shades: tuple[Bar, ...] = ()
    discs: tuple[Disc, ...] = ()
    trends: tuple[Trend, ...] = ()
    climbs: tuple[Climb, ...] = ()


_STEPPED = ("boxes", "lines", "labels", "bars", "discs", "trends", "climbs")


def renumber(scene: Scene) -> Scene:
    """The same scene with its steps counted from 1 without gaps, in the same order."""
    used = sorted({part.step for name in _STEPPED for part in getattr(scene, name)} - {0})
    place = {0: 0, **{step: number for number, step in enumerate(used, start=1)}}
    return replace(scene, **{name: tuple(replace(part, step=place[part.step]) for part in getattr(scene, name)) for name in _STEPPED})


def still(scene: Scene) -> Scene:
    """The same scene as a picture that is never built up."""
    flat = {name: tuple(replace(part, step=0) for part in getattr(scene, name)) for name in _STEPPED}
    return replace(scene, **{**flat, "labels": tuple(replace(label, line="") for label in flat["labels"])})


def line_height(font: int) -> int:
    return -(-font * 5 // 4)


def segments(points: Sequence[Point]) -> Iterator[tuple[Point, Point]]:
    return zip(points, points[1:])


def segment_hits(a: Point, b: Point, rect: Rect) -> bool:
    """True when the segment crosses the rect or runs along one of its sides."""
    (xa, ya), (xb, yb) = a, b
    if ya == yb:
        return rect.y0 <= ya <= rect.y1 and min(xa, xb) < rect.x1 and max(xa, xb) > rect.x0
    return rect.x0 <= xa <= rect.x1 and min(ya, yb) < rect.y1 and max(ya, yb) > rect.y0


def label_rect(label: Label) -> Rect:
    width = text_width(label.text, label.font, bold=label.bold) + text_width(label.tail, label.tail_font, bold=label.bold)
    left = {"start": label.x, "middle": label.x - width // 2, "end": label.x - width}[label.anchor]
    return Rect(left, label.y - -(-label.font * 9 // 10), left + width, label.y + -(-label.font // 5))


def text_area(box: Box) -> Rect:
    """The part of a box its text may use: an arrow gives up its point and its notch, a tier its lower corners."""
    rect = box.rect
    if box.shape == "rect":
        return rect
    if box.shape == "tier":
        return Rect(rect.x0 + box.slant, rect.y0, rect.x1 - box.slant, rect.y1)
    return Rect(rect.x0 + (ARROW_TIP if box.shape == "arrow" else 0), rect.y0, rect.x1 - ARROW_TIP, rect.y1)


def first_baseline(box: Box) -> int:
    """The first baseline of the name: ``top`` below the upper side, or of a block centred in the box."""
    if box.top:
        return box.rect.y0 + box.top
    step = line_height(box.font)
    return box.rect.cy - len(box.lines) * step // 2 + (step + box.font * 7 // 10) // 2


def caption_baseline(box: Box) -> int:
    return first_baseline(box) + (len(box.lines) - 1) * line_height(box.font) + CAPTION_STEP


def _text_fits(box: Box) -> bool:
    room = text_area(box).width - 2 * BOX_PAD
    if any(text_width(line, box.font, bold=True) > room for line in box.lines):
        return False
    if not box.top:
        return not box.caption and len(box.lines) * line_height(box.font) <= box.rect.height - BOX_PAD
    last = caption_baseline(box) if box.caption else caption_baseline(box) - CAPTION_STEP
    return (text_width(box.caption, CAPTION_FONT, bold=True) <= room and box.top >= box.font
            and last + BOX_PAD <= box.rect.y1)


def disc_rect(disc: Disc) -> Rect:
    return Rect(disc.x - DISC_R, disc.y - DISC_R, disc.x + DISC_R, disc.y + DISC_R)


def _circle_covers(x: int, y: int, radius: int, rect: Rect) -> bool:
    dx = max(rect.x0 - x, 0, x - rect.x1)
    dy = max(rect.y0 - y, 0, y - rect.y1)
    return dx * dx + dy * dy < radius * radius


def _disc_covers(disc: Disc, rect: Rect) -> bool:
    return _circle_covers(disc.x, disc.y, DISC_R, rect)


def _trend_hits(trend: Trend, rect: Rect) -> bool:
    """True when the slanted line itself, not just the rectangle around it, touches the rect."""
    (xa, ya), (xb, yb) = trend.start, trend.end
    half = _KEY_TREND_HALF if trend.key else _TREND_HALF
    x0, y0, x1, y1 = rect.x0 - half, rect.y0 - half, rect.x1 + half, rect.y1 + half
    if max(xa, xb) <= x0 or min(xa, xb) >= x1 or max(ya, yb) <= y0 or min(ya, yb) >= y1:
        return False
    sides = [(xb - xa) * (y - ya) - (yb - ya) * (x - xa) for x in (x0, x1) for y in (y0, y1)]
    return min(sides) < 0 < max(sides)


def leaves_edge(point: Point, toward: Point, rect: Rect) -> bool:
    """True when ``point`` is on the rect's side and the segment to ``toward`` goes straight out."""
    (x, y), (tx, ty) = point, toward
    if y == ty and rect.y0 <= y <= rect.y1:
        return (x == rect.x1 and tx > x) or (x == rect.x0 and tx < x)
    if x == tx and rect.x0 <= x <= rect.x1:
        return (y == rect.y1 and ty > y) or (y == rect.y0 and ty < y)
    return False


def _length(a: Point, b: Point) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def common_length(first: Sequence[Point], second: Sequence[Point]) -> int:
    """How far two orthogonal polylines run together from their first point."""
    shared = 0
    for (a, b), (c, d) in zip(segments(first), segments(second)):
        same_way = a == c and (b[0] - a[0]) * (d[0] - c[0]) + (b[1] - a[1]) * (d[1] - c[1]) > 0
        if not same_way:
            break
        shared += min(_length(a, b), _length(c, d))
        if b != d:
            break
    return shared


def clip(points: Sequence[Point], start: int, end: int) -> list[Point]:
    """The part of an orthogonal polyline between two distances from its first point."""
    result: list[Point] = []
    walked = 0
    for a, b in segments(points):
        length = _length(a, b)
        low, high = max(start, walked), min(end, walked + length)
        if low < high:
            ends = [(a[0] + (b[0] - a[0]) * (at - walked) // length, a[1] + (b[1] - a[1]) * (at - walked) // length)
                    for at in (low, high)]
            result.extend(ends if not result else ends[1:])
        walked += length
    return result


def own_part(line: Line, others: Sequence[Line]) -> list[Point]:
    """The part of a line that no other line with the same start or the same end shares."""
    points = line.points
    total = sum(_length(a, b) for a, b in segments(points))
    head = max((common_length(points, other.points) for other in others if other.source == line.source), default=0)
    tail = max((common_length(points[::-1], other.points[::-1])
                for other in others if other.target == line.target), default=0)
    return clip(points, head, total - tail)


def _run_together(p: tuple[Point, Point], q: tuple[Point, Point], slack: int) -> bool:
    for along, across in ((0, 1), (1, 0)):
        if p[0][across] == p[1][across] and q[0][across] == q[1][across]:
            shared = (min(max(p[0][along], p[1][along]), max(q[0][along], q[1][along]))
                      - max(min(p[0][along], p[1][along]), min(q[0][along], q[1][along])))
            if shared > -slack and abs(p[0][across] - q[0][across]) < _LINE_GAP:
                return True
    return False


def lines_merge(first: Line, second: Line) -> bool:
    """True when two lines would look like one.

    Forward lines may share the path from a common start or into a common end;
    a back line shares nothing, since each one carries its own condition.
    Lines with no common box may not even meet end to end on one straight.
    """
    related = "back" not in (first.relation, second.relation) and (
        first.source == second.source or first.target == second.target)
    a, b = (own_part(first, (second,)), own_part(second, (first,))) if related else (first.points, second.points)
    slack = 0 if related else _LINE_GAP
    return any(_run_together(p, q, slack) for p in segments(a) for q in segments(b))


def _joined(first: Line, second: Line) -> bool:
    """True when two forward lines with a common start or end touch anywhere along their way."""
    if first.source != second.source and first.target != second.target:
        return False
    return any(_run_together(p, q, 1) for p in segments(first.points) for q in segments(second.points))


def unwritten_ways(lines: Sequence[Line], written: Collection[tuple[str, str]] = ()) -> list[tuple[str, str]]:
    """(start, end) pairs a reader can follow over joined lines although no line says so.

    No arrowhead stands at a joint, so every start of a joined group reads as
    leading to every end of it. ``written`` adds pairs whose lines are not drawn yet.
    """
    forward = [line for line in lines if line.relation != "back"]
    known = {(line.source, line.target) for line in forward} | set(written)
    groups: list[list[Line]] = []
    for line in forward:
        touching = [group for group in groups if any(_joined(line, other) for other in group)]
        groups = [group for group in groups if group not in touching] + [[line, *chain.from_iterable(touching)]]
    ways = {(first.source, second.target): None for group in groups for first in group for second in group}
    return [way for way in ways if way not in known]


def unwritten_way_messages(lines: Sequence[Line]) -> list[str]:
    return [f"線が途中でつながり、書いていない '{source}' → '{target}' の道に見えます" for source, target in unwritten_ways(lines)]


def _line_messages(line: Line, boxes: dict[str, Box]) -> list[str]:
    name = f"線 '{line.id}'"
    if line.relation not in RELATIONS:
        return [f"{name} の関係が決まった名前ではありません: '{line.relation}'"]
    missing = [ref for ref in (line.source, line.target) if ref not in boxes]
    if missing:
        return [f"{name} の参照先の箱がありません: '{ref}'" for ref in missing]
    if len(line.points) < 2 or any(a == b or (a[0] != b[0] and a[1] != b[1]) for a, b in segments(line.points)):
        return [f"{name} が直角に曲がっていません"]
    messages = []
    for end, box_id, point, toward in (("始点", line.source, line.points[0], line.points[1]),
                                       ("終点", line.target, line.points[-1], line.points[-2])):
        if not leaves_edge(point, toward, boxes[box_id].rect):
            messages.append(f"{name} の{end}が箱 '{box_id}' の縁に届いていません")
    if messages:
        return messages
    for box in boxes.values():
        checked = list(segments(line.points))
        if box.id == line.source:
            checked = checked[1:]
        if box.id == line.target:
            checked = checked[:-1]
        if any(segment_hits(a, b, box.rect) for a, b in checked):
            messages.append(f"{name} が箱 '{box.id}' を横切っています")
    (xa, ya), (xb, yb) = line.points[-2:]
    if line.arrow and abs(xa - xb) + abs(ya - yb) < ARROW + _ARROW_STEM:
        messages.append(f"{name} の最後の区間に矢じりを描く長さがありません")
    return messages


def _outside(rect: Rect, scene: Scene) -> bool:
    return rect.x0 < 0 or rect.y0 < 0 or rect.x1 > scene.width or rect.y1 > scene.height


def _disc_messages(disc: Disc, scene: Scene) -> list[str]:
    name = f"番号 {disc.n} の丸が"
    messages = [f"{name}図の外にはみ出しています"] if _outside(disc_rect(disc), scene) else []
    messages.extend(f"{name}文字「{label.text}」と重なっています"
                    for label in scene.labels if _disc_covers(disc, label_rect(label)))
    for box in scene.boxes:
        # Numbers only stand on boxes whose text is centred.
        area, first = text_area(box), first_baseline(box)
        for index, line in enumerate(box.lines):
            half = -(-text_width(line, box.font, bold=True) // 2)
            y = first + index * line_height(box.font)
            if _disc_covers(disc, Rect(area.cx - half, y - box.font * 9 // 10, area.cx + half, y)):
                messages.append(f"{name}箱 '{box.id}' の文字と重なっています")
                break
    messages.extend(f"{name}線 '{line.id}' と重なっています" for line in scene.lines
                    if any(_disc_covers(disc, Rect(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
                           for a, b in segments(line.points)))
    messages.extend(f"{name}番号 {other.n} の丸と重なっています"
                    for other in scene.discs if other.n > disc.n and disc_rect(other).overlaps(disc_rect(disc)))
    return messages


def check_scene(scene: Scene) -> list[str]:
    """Every reason the scene would not read cleanly; empty when it does."""
    messages: list[str] = []
    boxes = {box.id: box for box in scene.boxes}
    if len(boxes) != len(scene.boxes):
        messages.append("箱の id が重複しています")
    if scene.viewport == "wide" and scene.height > MAX_HEIGHT:
        messages.append(f"図の高さが{scene.height}pxあります（上限{MAX_HEIGHT}px）。"
                        "短くする、details へ移す、図を分ける のどれかで直してください")

    for index, box in enumerate(scene.boxes):
        if _outside(box.rect, scene):
            messages.append(f"箱 '{box.id}' が図の外にはみ出しています")
        if box.shape not in SHAPES:
            messages.append(f"箱 '{box.id}' の形が決まった名前ではありません: '{box.shape}'")
        if not _text_fits(box):
            messages.append(f"文字が箱 '{box.id}' に収まりません: 「{box.label}」")
        messages.extend(f"箱 '{box.id}' と '{other.id}' が重なっています"
                        for other in scene.boxes[index + 1:] if box.rect.overlaps(other.rect))

    drawable: list[Line] = []
    for line in scene.lines:
        found = _line_messages(line, boxes)
        messages.extend(found)
        if any(not (0 <= x <= scene.width and 0 <= y <= scene.height) for x, y in line.points):
            messages.append(f"線 '{line.id}' が図の外にはみ出しています")
        if not found:
            messages.extend(f"線 '{other.id}' と '{line.id}' が重なって1本に見えます"
                            for other in drawable if lines_merge(other, line))
            drawable.append(line)
    messages.extend(unwritten_way_messages(drawable))

    placed: list[tuple[Label, Rect]] = []
    for label in scene.labels:
        rect = label_rect(label)
        name = f"文字「{label.text}」"
        if _outside(rect, scene):
            messages.append(f"{name}が図の外にはみ出しています")
        messages.extend(f"{name}が文字「{other.text}」と重なっています"
                        for other, other_rect in placed if rect.overlaps(other_rect))
        messages.extend(f"{name}が箱 '{box.id}' と重なっています"
                        for box in scene.boxes if rect.overlaps(box.rect))
        messages.extend(f"{name}が線 '{line.id}' と重なっています"
                        for line in scene.lines if any(segment_hits(a, b, rect) for a, b in segments(line.points)))
        if any(rect.overlaps(bar.rect) for bar in scene.bars):
            messages.append(f"{name}が棒と重なっています")
        if any(_trend_hits(trend, rect) for trend in scene.trends):
            messages.append(f"{name}が変化の線と重なっています")
        if any(_circle_covers(x, y, trend.dot_r, rect) for trend in scene.trends for x, y in (trend.start, trend.end)):
            messages.append(f"{name}が点と重なっています")
        if any(rect.overlaps(climb.rect) for climb in scene.climbs):
            messages.append(f"{name}が上向きの矢印と重なっています")
        placed.append((label, rect))
    messages.extend("棒が図の外にはみ出しています" for bar in scene.bars if _outside(bar.rect, scene))
    messages.extend("面が図の外にはみ出しています" for shade in scene.shades if _outside(shade.rect, scene))
    messages.extend("変化の線が図の外にはみ出しています" for trend in scene.trends
                    if any(_outside(Rect(x - trend.dot_r, y - trend.dot_r, x + trend.dot_r, y + trend.dot_r), scene)
                           for x, y in (trend.start, trend.end)))
    for climb in scene.climbs:
        if climb.shaft.height < _ARROW_STEM:
            messages.append("上向きの矢印に棒を描く長さがありません")
        elif _outside(climb.rect, scene):
            messages.append("上向きの矢印が図の外にはみ出しています")
    for disc in scene.discs:
        messages.extend(_disc_messages(disc, scene))
    return messages
