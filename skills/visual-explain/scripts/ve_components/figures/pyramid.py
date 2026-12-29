"""Pyramid layout: one triangle cut into tiers, and beside each tier why it stands where it does."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import PyramidFigure
from .parts import Canvas, Run, draw_all
from .scene import NARROW_W, WIDE_W, Bar, Box, Label, Scene

CENTER_X = 300
TOP_W, BASE_W = 150, 560
TIER_H, TIER_GAP = 86, 6
FIRST_Y = 22
NAME_FONT, WHY_FONT, AXIS_FONT = 16, 16, 13
_LEADER_GAP, _LEADER_END = 10, 640
_WHY_X = 656
_NARROW_LEAST = 214
_NARROW_BOX_H, _NARROW_PITCH = 40, 76
_NARROW_NAME_FONT, _NARROW_WHY_FONT = 15, 14


def _box(canvas: Canvas, figure: PyramidFigure, at: int, rect: Rect, slant: int, font: int, max_lines: int) -> None:
    name = figure.tiers[at].name
    lines = canvas.name(name, rect.width - 2 * slant - 12, font, max_lines)
    canvas.boxes.append(Box(f"tier{at + 1}", rect, "soft" if at else "step", name, lines, font,
                            shape="tier" if slant else "rect", slant=slant))


def _wide(figure: PyramidFigure) -> Scene | list[str]:
    canvas = Canvas()
    count = len(figure.tiers)
    total = count * (TIER_H + TIER_GAP) - TIER_GAP

    def half(depth: int) -> int:
        """Half the width of the triangle that far below its top side."""
        return (TOP_W * total + (BASE_W - TOP_W) * depth + total) // (2 * total)

    canvas.labels.append(Label(figure.axis, CENTER_X, 14, "middle", AXIS_FONT, "axis", bold=True))
    for at, tier in enumerate(figure.tiers):
        depth = at * (TIER_H + TIER_GAP)
        top, upper, lower = FIRST_Y + depth, half(depth), half(depth + TIER_H)
        _box(canvas, figure, at, Rect(CENTER_X - lower, top, CENTER_X + lower, top + TIER_H), lower - upper, NAME_FONT, 2)
        middle = top + TIER_H // 2
        canvas.bars.append(Bar(Rect(CENTER_X + (upper + lower) // 2 + _LEADER_GAP, middle, _LEADER_END, middle + 1), "leader"))
        lines = canvas.wrap(tier.why, WIDE_W - _WHY_X, WHY_FONT, 1, bold=not at)
        canvas.middle([Run(lines, WHY_FONT, "cell", bold=not at)], _WHY_X, middle)
    return canvas.messages or canvas.scene("wide", WIDE_W, FIRST_Y + total + 2)


def _narrow(figure: PyramidFigure) -> Scene | list[str]:
    canvas = Canvas()
    middle, last = NARROW_W // 2, len(figure.tiers) - 1
    canvas.labels.append(Label(figure.axis, middle, 14, "middle", AXIS_FONT, "axis", bold=True))
    for at, tier in enumerate(figure.tiers):
        half, top = (_NARROW_LEAST + (NARROW_W - _NARROW_LEAST) * at // last) // 2, FIRST_Y + at * _NARROW_PITCH
        _box(canvas, figure, at, Rect(middle - half, top, middle + half, top + _NARROW_BOX_H), 0, _NARROW_NAME_FONT, 1)
        canvas.labels.extend(Label(line, middle, top + _NARROW_BOX_H + 19, "middle", _NARROW_WHY_FONT, "cell", bold=not at)
                             for line in canvas.wrap(tier.why, NARROW_W, _NARROW_WHY_FONT, 1, bold=not at))
    return canvas.messages or canvas.scene("narrow", NARROW_W, FIRST_Y + last * _NARROW_PITCH + _NARROW_BOX_H + 26)


def layout_pyramid(figure: PyramidFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the tiers cannot be drawn."""
    return draw_all(figure, _wide, _narrow)
