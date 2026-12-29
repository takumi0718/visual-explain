"""Pyramid layout: one triangle cut into tiers, and beside each tier why it stands where it does."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import PyramidFigure
from .parts import Canvas, Run, draw_all
from .scene import NARROW_W, WIDE_W, Bar, Box, Label, Scene
from .text import wrap_text

CENTER_X = 300
TOP_W, BASE_W = 150, 560
TIER_H, TIER_GAP = 86, 6
FIRST_Y = 22
NAME_FONT, WHY_FONT, AXIS_FONT = 16, 16, 13
_LEADER_GAP, _LEADER_END = 10, 640
_WHY_X = 656
# The narrow picture keeps the triangle and the reasons beside it; long names only make its top wider.
_NARROW_TOPS, _NARROW_BASE_W = (84, 104, 124, 144), 196
_NARROW_TIER_H, _NARROW_TIER_GAP = 68, 5
_NARROW_WHY_X = 210
_NARROW_NAME_FONT, _NARROW_WHY_FONT = 13, 14


def _box(canvas: Canvas, figure: PyramidFigure, at: int, rect: Rect, slant: int, font: int, max_lines: int) -> None:
    name = figure.tiers[at].name
    lines = canvas.name(name, rect.width - 2 * slant - 12, font, max_lines)
    canvas.boxes.append(Box(f"tier{at + 1}", rect, "soft" if at else "step", name, lines, font,
                            shape="tier" if slant else "rect", slant=slant))


def _half(top_w: int, base_w: int, total: int, depth: int) -> int:
    """Half the width of a triangle ``total`` high, that far below its top side."""
    return (top_w * total + (base_w - top_w) * depth + total) // (2 * total)


def _wide(figure: PyramidFigure) -> Scene | list[str]:
    canvas = Canvas()
    count = len(figure.tiers)
    total = count * (TIER_H + TIER_GAP) - TIER_GAP

    canvas.labels.append(Label(figure.axis, CENTER_X, 14, "middle", AXIS_FONT, "axis", bold=True))
    for at, tier in enumerate(figure.tiers):
        depth = at * (TIER_H + TIER_GAP)
        top, upper, lower = FIRST_Y + depth, _half(TOP_W, BASE_W, total, depth), _half(TOP_W, BASE_W, total, depth + TIER_H)
        _box(canvas, figure, at, Rect(CENTER_X - lower, top, CENTER_X + lower, top + TIER_H), lower - upper, NAME_FONT, 2)
        middle = top + TIER_H // 2
        canvas.bars.append(Bar(Rect(CENTER_X + (upper + lower) // 2 + _LEADER_GAP, middle, _LEADER_END, middle + 1), "leader"))
        lines = canvas.wrap(tier.why, WIDE_W - _WHY_X, WHY_FONT, 1, bold=not at)
        canvas.middle([Run(lines, WHY_FONT, "cell", bold=not at)], _WHY_X, middle)
    return canvas.messages or canvas.scene("wide", WIDE_W, FIRST_Y + total + 2)


def _narrow(figure: PyramidFigure) -> Scene | list[str]:
    tops = [top for top in _NARROW_TOPS
            if wrap_text(figure.tiers[0].name, top - 12, _NARROW_NAME_FONT, max_lines=3, bold=True)]
    canvas = Canvas()
    count, center, top_w = len(figure.tiers), _NARROW_BASE_W // 2, (tops or _NARROW_TOPS[-1:])[0]
    total = count * (_NARROW_TIER_H + _NARROW_TIER_GAP) - _NARROW_TIER_GAP
    canvas.labels.append(Label(figure.axis, center, 14, "middle", AXIS_FONT, "axis", bold=True))
    for at, tier in enumerate(figure.tiers):
        depth = at * (_NARROW_TIER_H + _NARROW_TIER_GAP)
        top, upper, lower = FIRST_Y + depth, _half(top_w, _NARROW_BASE_W, total, depth), _half(top_w, _NARROW_BASE_W, total, depth + _NARROW_TIER_H)
        _box(canvas, figure, at, Rect(center - lower, top, center + lower, top + _NARROW_TIER_H), lower - upper, _NARROW_NAME_FONT, 3)
        middle = top + _NARROW_TIER_H // 2
        canvas.bars.append(Bar(Rect(center + (upper + lower) // 2 + 5, middle, _NARROW_WHY_X - 7, middle + 1), "leader"))
        lines = canvas.wrap(tier.why, NARROW_W - _NARROW_WHY_X, _NARROW_WHY_FONT, 3, bold=not at)
        canvas.middle([Run(lines, _NARROW_WHY_FONT, "cell", bold=not at)], _NARROW_WHY_X, middle)
    return canvas.messages or canvas.scene("narrow", NARROW_W, FIRST_Y + total + 2)


def layout_pyramid(figure: PyramidFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the tiers cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
