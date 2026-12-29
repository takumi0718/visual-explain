"""Re-read every @3 figure from the finished HTML alone: closed markup, and lines that really touch.

Nothing here knows the IR, so a document edited after the build is judged by
the same rules as a fresh one.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from ..diagnostics import DOCUMENT_STRUCTURE_VIOLATION, RENDERER_SVG_VIOLATION, Diagnostic
from ..grid_layout import Rect
from .model import FORMS as FIGURE_FORMS
from .parts import CERTAINTY_WORDS
from .grid import PAGE_WIDTHS, THUMB_HEIGHTS, THUMB_WIDTHS
from .scene import (
    ARROW, ARROW_HALF, HEADLESS, MAX_HEIGHT, NARROW_W, RELATIONS, WIDE_W, Point, leaves_edge, segments, unwritten_way_messages,
)

FIGURE_VERSION = 3
FIGURE_ASSET_OWNER = "figure"

_SECTION_RE = re.compile(r'<section\b([^>]*\bdata-ve-section-kind="figure"[^>]*)>(.*?)</section>', re.DOTALL)
_INSTANCE_RE = re.compile(r'\bdata-ve-instance="([^"]*)"')
_FORM_RE = re.compile(r'\bdata-ve-component="([^"]*)"')
_HEADING_RE = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.DOTALL)
_CERTAINTY_RE = re.compile(r'<span class="certainty (confirmed|inferred|unverified)">([^<]*)</span>')
_INT = r"(?:0|[1-9][0-9]*)"
_NUMBER_RE = re.compile(_INT)
_POINTS_RE = re.compile(rf"{_INT},{_INT}(?: {_INT},{_INT})+")
_CLASS_RE = re.compile(r"ve-fig-[a-z-]+")
_VIEWBOX_RE = re.compile(rf"0 0 ({_INT}) ({_INT})")
_VIEWPORTS = {"ve-fig-wide": ("wide", WIDE_W), "ve-fig-narrow": ("narrow", NARROW_W)}
_ALLOWED = {
    "svg": frozenset({"class", "id", "viewbox", "role", "aria-label", "aria-hidden"}),
    "g": frozenset({"class", "data-ve-box", "data-ve-line", "data-ve-from", "data-ve-to",
                    "data-ve-relation", "data-ve-certainty", "data-ve-key", "data-ve-disc", "data-ve-trend", "data-ve-climb",
                    "data-ve-step"}),
    "circle": frozenset({"class", "cx", "cy", "r"}),
    "rect": frozenset({"class", "x", "y", "width", "height", "data-ve-step"}),
    "polyline": frozenset({"class", "points", "data-ve-step"}),
    "tspan": frozenset({"font-size"}),
    "polygon": frozenset({"class", "points"}),
    "text": frozenset({"class", "x", "y", "text-anchor", "font-size", "font-weight", "data-ve-step", "data-ve-for"}),
}
# What may stand directly in a picture and so appear on its own.
_PARTS = frozenset({"g", "rect", "polyline", "text"})
_VALUES = {
    "class": _CLASS_RE, "points": _POINTS_RE, "viewbox": _VIEWBOX_RE, "role": re.compile("img"),
    "aria-hidden": re.compile("true"), "text-anchor": re.compile("start|middle|end"), "font-weight": re.compile("700"),
    "data-ve-relation": re.compile("|".join(RELATIONS)), "data-ve-certainty": re.compile("|".join(CERTAINTY_WORDS)),
    "data-ve-key": re.compile("true"), "data-ve-trend": re.compile("true"), "data-ve-climb": re.compile("true"),
    "data-ve-step": re.compile("[1-9][0-9]*"),
    **{name: _NUMBER_RE for name in ("x", "y", "width", "height", "font-size", "cx", "cy", "r", "data-ve-disc")},
}


@dataclass
class _DrawnLine:
    id: str
    source: str
    target: str
    relation: str
    points: list[Point] = field(default_factory=list)
    head: list[Point] | None = None
    step: int = 0


@dataclass
class _DrawnTrend:
    points: list[Point] = field(default_factory=list)
    dots: list[Point] = field(default_factory=list)


@dataclass
class _DrawnClimb:
    shafts: list[Rect] = field(default_factory=list)
    heads: list[list[Point]] = field(default_factory=list)

    @property
    def joined(self) -> bool:
        """True when one triangle points up from the middle of one shaft."""
        if len(self.shafts) != 1 or len(self.heads) != 1:
            return False
        (shaft,), (head,) = self.shafts, self.heads
        x, y = shaft.cx, shaft.y0
        return head == [(x, y - ARROW), (x + ARROW_HALF, y), (x - ARROW_HALF, y)]


@dataclass
class _Words:
    """The words of one line."""
    line: str
    step: int
    text: str = ""


@dataclass
class _Picture:
    kind: str
    boxes: dict[str, Rect] = field(default_factory=dict)
    lines: list[_DrawnLine] = field(default_factory=list)
    trends: list[_DrawnTrend] = field(default_factory=list)
    climbs: list[_DrawnClimb] = field(default_factory=list)
    steps: list[tuple[int, bool]] = field(default_factory=list)     # of every outermost part, and whether it must have one
    box_steps: dict[str, int] = field(default_factory=dict)
    words: list[_Words] = field(default_factory=list)


def _points(value: str) -> list[Point]:
    return [tuple(int(part) for part in pair.split(",")) for pair in value.split()]


class _FigureReader(HTMLParser):
    """Collect the pictures of one figure section and everything outside the closed markup."""

    def __init__(self, instance: str, form: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.instance = instance
        self.form = form
        self.messages: list[str] = []
        self.pictures: list[_Picture] = []
        self._figure_depth = 0
        self._picture: _Picture | None = None
        self._box: str | None = None
        self._line: _DrawnLine | None = None
        self._trend: _DrawnTrend | None = None
        self._climb: _DrawnClimb | None = None
        self._in_part = False
        self._words: _Words | None = None
        self.case_count: str | None = None
        self.cases: list[tuple[str, list[str]]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "figure":
            self._figure_depth += 1
            self.case_count = dict(attrs).get("data-ve-cases")
        elif tag == "li" and "data-ve-case" in dict(attrs):
            found = dict(attrs)
            self.cases.append((found["data-ve-case"] or "", (found.get("data-ve-way") or "").split()))
        elif tag == "svg":
            if not self._figure_depth:
                self.messages.append("図の枠の外に <svg> があります")
            elif self._picture is not None:
                self.messages.append("許可されていない入れ子の <svg> があります")
            else:
                self._open_picture(dict(attrs))
        if self._picture is not None and self._valid(tag, attrs):
            self._read(tag, {name: value or "" for name, value in attrs})

    def handle_endtag(self, tag):
        if tag == "figure":
            self._figure_depth -= 1
        elif tag == "svg":
            self._picture = None
        elif tag == "g":
            self._box = self._line = self._trend = self._climb = None
            self._in_part = False
        elif tag == "text":
            self._words = None

    def handle_data(self, data):
        if self._words is not None:
            self._words.text += data

    def _expected(self, attrs: dict, width: int, height: int) -> bool:
        kind, only_width = _VIEWPORTS.get(attrs.get("class"), ("", 0))
        fits = width == only_width or (kind == "wide" and self.form == "grid-diagram" and width in PAGE_WIDTHS)
        return fits and attrs.get("id") == f"{self.instance}-{kind}" and not (kind == "wide" and height > MAX_HEIGHT)

    def _open_picture(self, attrs: dict) -> None:
        kind = _VIEWPORTS.get(attrs.get("class"), ("", 0))[0]
        size = _VIEWBOX_RE.fullmatch(attrs.get("viewbox") or "")
        if size is None or not self._expected(attrs, int(size.group(1)), int(size.group(2))):
            self.messages.append("許可されていない <svg> の id か大きさです")
        self._picture = _Picture(kind)
        self.pictures.append(self._picture)

    def _valid(self, tag: str, attrs) -> bool:
        if tag not in _ALLOWED:
            self.messages.append(f"許可されていない要素 <{tag}> が図の中にあります")
            return False
        found = []
        for name, value in attrs:
            if name not in _ALLOWED[tag]:
                found.append(f"許可されていない属性 '{name}' が <{tag}> にあります")
            elif not value or (name in _VALUES and not _VALUES[name].fullmatch(value)):
                found.append(f"許可されていない値です: <{tag}> の {name}=\"{value}\"")
        self.messages.extend(found)
        return not found

    def _read(self, tag: str, attrs: dict[str, str]) -> None:
        picture = self._picture
        step = int(attrs.get("data-ve-step", "0"))
        if not self._in_part and tag in _PARTS:
            css = attrs.get("class", "")
            picture.steps.append((step, tag in ("g", "polyline") or css.startswith("ve-fig-bar-") and css != "ve-fig-bar-floor"))
        if tag == "text" and "data-ve-for" in attrs:
            self._words = _Words(attrs["data-ve-for"], step)
            picture.words.append(self._words)
        if tag == "g":
            self._in_part = True
            self._box = attrs.get("data-ve-box")
            if self._box is not None:
                picture.box_steps[self._box] = step
            self._line = self._trend = self._climb = None
            if "data-ve-trend" in attrs:
                self._trend = _DrawnTrend()
                picture.trends.append(self._trend)
            if "data-ve-climb" in attrs:
                self._climb = _DrawnClimb()
                picture.climbs.append(self._climb)
            if "data-ve-line" in attrs:
                self._line = _DrawnLine(attrs["data-ve-line"], attrs.get("data-ve-from", ""),
                                        attrs.get("data-ve-to", ""), attrs.get("data-ve-relation", ""), step=step)
                picture.lines.append(self._line)
        elif tag == "rect" and (self._box is not None or self._climb is not None):
            x, y, width, height = (int(attrs.get(name, "0")) for name in ("x", "y", "width", "height"))
            rect = Rect(x, y, x + width, y + height)
            if self._box is not None:
                self._add_box(rect)
            else:
                self._climb.shafts.append(rect)
        elif tag == "polygon" and self._climb is not None:
            self._climb.heads.append(_points(attrs.get("points", "0,0")))
        elif tag == "polygon" and self._box is not None:
            # An arrow-shaped box counts as the rectangle around it, as in the scene.
            xs, ys = zip(*_points(attrs.get("points", "0,0")))
            self._add_box(Rect(min(xs), min(ys), max(xs), max(ys)))
        elif tag == "polyline" and self._trend is not None:
            self._trend.points.extend(_points(attrs.get("points", "")))
        elif tag == "circle" and self._trend is not None:
            self._trend.dots.append((int(attrs.get("cx", "0")), int(attrs.get("cy", "0"))))
        elif tag == "polyline" and self._line is not None:
            points = _points(attrs.get("points", ""))
            # A stem and its last step are two polylines that must meet.
            if self._line.points and points and self._line.points[-1] != points[0]:
                self.messages.append(f"線 '{self._line.id}' が途中で切れています")
            self._line.points.extend(points if not self._line.points else points[1:])
        elif tag == "polygon" and self._line is not None:
            self._line.head = _points(attrs.get("points", ""))

    def _add_box(self, rect: Rect) -> None:
        if self._box in self._picture.boxes:
            self.messages.append(f"箱 '{self._box}' が2つあります")
        self._picture.boxes[self._box] = rect


class _ThumbReader(_FigureReader):
    """The one small picture of an option; ``instance`` is the id without the number and ``-svg``."""

    def _expected(self, attrs: dict, width: int, height: int) -> bool:
        return (attrs.get("class") == "ve-fig-thumb" and width in THUMB_WIDTHS and height in THUMB_HEIGHTS
                and re.fullmatch(re.escape(self.instance) + r"[1-9][0-9]*-svg", attrs.get("id") or "") is not None)


def _findings(reader: _FigureReader, markup: str) -> list[str]:
    """Everything wrong inside the pictures of the markup; the reader keeps the pictures themselves."""
    reader.feed(markup)
    reader.close()
    for picture in reader.pictures:
        for line in picture.lines:
            reader.messages.extend(_line_messages(line, picture.boxes))
        reader.messages.extend("変化の線の端が点に届いていません" for trend in picture.trends
                               if len(trend.points) != 2 or trend.points != trend.dots)
        reader.messages.extend("上向きの矢印の先と棒がつながっていません" for climb in picture.climbs if not climb.joined)
        reader.messages.extend(unwritten_way_messages([line for line in picture.lines if len(line.points) > 1]))
    return reader.messages


def check_thumb(markup: str, id_prefix: str) -> list[Diagnostic]:
    """Every reason the picture of one option would mislead its reader."""
    reader = _ThumbReader(id_prefix)
    messages = _findings(reader, markup)
    if len(reader.pictures) != 1 or "</svg>" not in markup:
        messages.append("選択肢の図には <svg> がちょうど1つ必要です")
    return [Diagnostic(RENDERER_SVG_VIOLATION, message, f"thumb[{id_prefix}]") for message in messages]


def _line_messages(line: _DrawnLine, boxes: dict[str, Rect]) -> list[str]:
    missing = [ref for ref in (line.source, line.target) if ref not in boxes]
    if missing:
        return [f"線 '{line.id}' の参照先の箱がありません: '{ref}'" for ref in missing]
    if len(line.points) < 2 or any(a == b or (a[0] != b[0] and a[1] != b[1]) for a, b in segments(line.points)):
        return [f"線 '{line.id}' が直角につながっていません"]
    points = list(line.points)
    if line.relation not in HEADLESS:
        (ax, ay), (bx, by) = points[-2:]
        tip = (bx + ARROW * ((bx > ax) - (bx < ax)), by + ARROW * ((by > ay) - (by < ay)))
        if line.head is None or line.head[0] != tip:
            return [f"線 '{line.id}' の矢じりの先端が線の先にありません"]
        points[-1] = tip
    return [f"線 '{line.id}' の端が箱 '{box}' に届いていません"
            for box, point, toward in ((line.source, points[0], points[1]), (line.target, points[-1], points[-2]))
            if not leaves_edge(point, toward, boxes[box])]


def _heading_shows_certainty(body: str) -> bool:
    heading = _HEADING_RE.search(body)
    chip = _CERTAINTY_RE.search(heading.group(1)) if heading else None
    return chip is not None and CERTAINTY_WORDS[chip.group(1)] == chip.group(2)


def _step_messages(picture: _Picture) -> list[str]:
    """Every reason the figure could not be built up in reading order."""
    steps = {step for step, _must in picture.steps} - {0}
    if any(must and not step for step, must in picture.steps) or steps != set(range(1, len(steps) + 1)):
        return ["図の部品の順番（data-ve-step）が 1 からの連番になっていません"]
    line_steps = {line.id: line.step for line in picture.lines}
    messages = [f"線 '{line.id}' が、出る箱より先に現れます" for line in picture.lines
                if line.step < picture.box_steps.get(line.source, 0)]
    for words in picture.words:
        if words.line not in line_steps:
            messages.append(f"言葉「{words.text}」の線 '{words.line}' がありません")
        elif words.step != line_steps[words.line]:
            messages.append(f"線 '{words.line}' と言葉「{words.text}」が、別々に現れます")
    return messages


def _case_messages(reader: _FigureReader) -> list[str]:
    """Every reason a case would lead the reader along a way the figure does not show."""
    lines = {(line.source, line.target) for picture in reader.pictures for line in picture.lines}
    parts_ways = any(line.relation in ("branch", "back") for picture in reader.pictures for line in picture.lines)
    expected = str(len(reader.cases)) if parts_ways and reader.form == "flow" or reader.cases else None
    if reader.case_count != expected or [number for number, _way in reader.cases] != [str(n + 1) for n in range(len(reader.cases))]:
        return ["場合の一覧が図と合っていません"]
    return [f"場合 '{number}' の道が図の線とつながっていません" for number, way in reader.cases
            if len(way) < 2 or any(step not in lines for step in zip(way, way[1:]))]


def check_figures(content: str, *, motion: bool) -> list[Diagnostic]:
    """Every reason a finished figure section would mislead its reader.

    With ``motion`` the document belongs to a skeleton that builds figures up, so every part must say when it appears
    and every case must follow lines that are drawn.
    """
    diagnostics: list[Diagnostic] = []
    for match in _SECTION_RE.finditer(content):
        instance = _INSTANCE_RE.search(match.group(1))
        name = instance.group(1) if instance else ""
        path = f"figure[{name}]"
        body = match.group(2)
        if not _heading_shows_certainty(body):
            diagnostics.append(Diagnostic(DOCUMENT_STRUCTURE_VIOLATION, "図の見出しに確度の表示がありません", path))
        form = _FORM_RE.search(match.group(1))
        reader = _FigureReader(name, form.group(1) if form else "")
        messages = _findings(reader, body)
        if motion:
            messages.extend(message for picture in reader.pictures for message in _step_messages(picture))
            messages.extend(_case_messages(reader))
        kinds = [picture.kind for picture in reader.pictures]
        if kinds not in (["wide"], ["wide", "narrow"]):
            messages.append("図の <svg> がありません" if "wide" not in kinds else "許可されていない <svg> の並びです")
        diagnostics.extend(Diagnostic(RENDERER_SVG_VIOLATION, message, path) for message in messages)
    return diagnostics
