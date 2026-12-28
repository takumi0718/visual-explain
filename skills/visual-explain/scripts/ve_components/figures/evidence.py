"""Evidence map layout: conclusion -> what it rests on -> number and small graph -> certainty and source."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from ..grid_layout import Rect
from .model import Evidence, EvidenceFigure, Graph
from .parts import CERTAINTY_WORDS, Canvas, number_text
from .scene import NARROW_W, WIDE_W, Bar, Box, Label, Line, Scene, check_scene, label_rect, line_height
from .text import text_width, wrap_text

ROW_H = 120
CONCLUSION_W = 240
CONCLUSION_FONT = 19
SUPPORT_X = 312
SUPPORT_W = 150
SUPPORT_H = 56
SUPPORT_FONT = 16
TRUNK_X = 276
NUMBER_X = 486
NUMBER_W = 200
GRAPH_X = 700
BAR_MAX = 280
BAR_H = 12
NOTE_FONT = 15
SMALL_FONT = 13
NARROW_TRUNK_X = 12
NARROW_X = 32
_PAD = 18
_SUPPORT_PAD = 12
_NAME_GAP = 10
_GRAPH_H = 2 * BAR_H + 6


def _length(value: Decimal, peak: Decimal, longest: int) -> int:
    return int((value / peak * longest).to_integral_value(rounding=ROUND_HALF_UP)) if peak else 0


def _draw_graph(canvas: Canvas, graph: Graph, x: int, top: int, room: int) -> None:
    """Two bars from one zero line, or one band whose uncertain part stays open."""
    peak = max(graph.values)
    if graph.kind == "range":
        low, high = (_length(value, peak, min(BAR_MAX, room - _PAD)) for value in graph.values)
        bottom = top + BAR_H + 2
        canvas.bars.extend((Bar(Rect(x, top, x + low, bottom), "current"),
                            Bar(Rect(x + low, top, x + high, bottom), "range")))
        ticks = [Label("0", x, bottom + 14, "start", SMALL_FONT, "tick")]
        # The headline names both ends, so a tick that would touch another one is left out.
        for value, at in ((graph.values[1], x + high), (graph.values[0], x + low)):
            tick = Label(number_text(value), at, bottom + 14, "middle", SMALL_FONT, "tick")
            if not any(label_rect(tick).overlaps(label_rect(other)) for other in ticks):
                ticks.append(tick)
        canvas.labels.extend(ticks)
        return
    bar_x = x + max(text_width(name, SMALL_FONT) for name in graph.names) + _NAME_GAP
    longest = min(BAR_MAX, x + room - bar_x)
    for index, (name, value, role) in enumerate(zip(graph.names, graph.values, ("base", "current"))):
        y = top + index * (BAR_H + 6)
        canvas.labels.append(Label(name, x, y + BAR_H - 1, "start", SMALL_FONT, "graph-name"))
        canvas.bars.append(Bar(Rect(bar_x, y, bar_x + _length(value, peak, longest), y + BAR_H), role))


def _source_text(item: Evidence) -> str:
    return f"{CERTAINTY_WORDS[item.certainty]}・{item.source}"


def _wide(figure: EvidenceFigure) -> Scene | list[str]:
    canvas = Canvas()
    height = ROW_H * len(figure.evidence)
    middle = height // 2
    conclusion = canvas.name(figure.conclusion, CONCLUSION_W - 2 * _PAD, CONCLUSION_FONT, 3)
    half = (len(conclusion) * line_height(CONCLUSION_FONT) + 44) // 2
    canvas.boxes.append(Box("conclusion", Rect(0, middle - half, CONCLUSION_W, middle + half), "conclusion",
                            figure.conclusion, conclusion, CONCLUSION_FONT))
    for index, item in enumerate(figure.evidence):
        top, y = index * ROW_H, index * ROW_H + ROW_H // 2
        if index:
            canvas.rules.append(Rect(SUPPORT_X, top, WIDE_W, top + 1))
        support = canvas.name(item.supports, SUPPORT_W - _SUPPORT_PAD - 6, SUPPORT_FONT, 2)
        canvas.boxes.append(Box(item.id, Rect(SUPPORT_X, y - SUPPORT_H // 2, SUPPORT_X + SUPPORT_W, y + SUPPORT_H // 2),
                                "support", item.supports, support, SUPPORT_FONT))
        bend = ((TRUNK_X, middle),) if y == middle else ((TRUNK_X, middle), (TRUNK_X, y))
        points = ((CONCLUSION_W, middle), *bend, (SUPPORT_X, y))
        canvas.lines.append(Line(f"conclusion→{item.id}", "conclusion", item.id, "support", points,
                                 stem=len(points) - 1, certainty=item.certainty, arrow=False))
        text_x = GRAPH_X if item.graph else NUMBER_X
        notes = wrap_text(item.note, WIDE_W - text_x, NOTE_FONT, max_lines=2) or ()
        block = len(notes) * line_height(NOTE_FONT) + 4 + line_height(SMALL_FONT)
        if item.graph:
            canvas.number(item.graph, NUMBER_X, y + 12, NUMBER_W)
            start = y - (_GRAPH_H + 10 + block) // 2
            _draw_graph(canvas, item.graph, GRAPH_X, start, WIDE_W - GRAPH_X)
            start += _GRAPH_H + 10
        else:
            start = y - block // 2
        below = canvas.text(item.note, text_x, start, WIDE_W - text_x, NOTE_FONT, "note", 2)
        canvas.text(_source_text(item), text_x, below + 4, WIDE_W - text_x, SMALL_FONT, "source", 1)
    return canvas.messages or canvas.scene("wide", WIDE_W, height)


def _narrow(figure: EvidenceFigure) -> Scene | list[str]:
    canvas = Canvas()
    room = NARROW_W - NARROW_X
    conclusion = canvas.name(figure.conclusion, NARROW_W - 2 * _PAD, CONCLUSION_FONT, 2)
    bottom = len(conclusion) * line_height(CONCLUSION_FONT) + 32
    canvas.boxes.append(Box("conclusion", Rect(0, 0, NARROW_W, bottom), "conclusion",
                            figure.conclusion, conclusion, CONCLUSION_FONT))
    top = bottom + 20
    for item in figure.evidence:
        support = canvas.name(item.supports, room - _SUPPORT_PAD - 6, SUPPORT_FONT, 1)
        canvas.boxes.append(Box(item.id, Rect(NARROW_X, top, NARROW_W, top + 32), "support",
                                item.supports, support, SUPPORT_FONT))
        points = ((NARROW_TRUNK_X, bottom), (NARROW_TRUNK_X, top + 16), (NARROW_X, top + 16))
        canvas.lines.append(Line(f"conclusion→{item.id}", "conclusion", item.id, "support", points,
                                 stem=2, certainty=item.certainty, arrow=False))
        x, top = NARROW_X + _SUPPORT_PAD, top + 40
        inner = NARROW_W - x
        if item.graph:
            canvas.number(item.graph, x, top + 32, inner)
            _draw_graph(canvas, item.graph, x, top + 50, inner)
            top += 50 + _GRAPH_H + 10
        top = canvas.text(item.note, x, top, inner, NOTE_FONT, "note", 2) + 4
        top = canvas.text(_source_text(item), x, top, inner, SMALL_FONT, "source", 2) + 24
    return canvas.messages or canvas.scene("narrow", NARROW_W, top - 16)


def layout_evidence(figure: EvidenceFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the evidence cannot be drawn."""
    scenes = []
    for draw in (_wide, _narrow):
        scene = draw(figure)
        messages = scene if isinstance(scene, list) else check_scene(scene)
        if messages:
            return messages
        scenes.append(scene)
    return tuple(scenes)
