"""Logic tree layout: root, branches and leaves from left to right; under each other on a narrow screen."""
from __future__ import annotations

from ..grid_layout import Rect
from .model import TreeBranch, TreeFigure
from .parts import Canvas
from .scene import BOX_PAD, NARROW_W, WIDE_W, Box, Label, Line, Point, Scene, check_scene, line_height

ROW_H = 100
ROOT_W = 220
ROOT_FONT = 18
TRUNK_X = 260
BRANCH_X = 300
BRANCH_W = 230
BRANCH_H = 56
BRANCH_FONT = 16
SPLIT_X = 565
# The lines stop a little before the text of a leaf, whose box has no outline.
LEAF_X = 592
LEAF_H = 32
LEAF_FONT = 15
LEAF_STEP = 22
KEY_FONT = 13
_KEY_GAP = 8
NARROW_TRUNK_X = 12
NARROW_X = 32
NARROW_BRANCH_H = 36
_NARROW_INSET = 12


def _role(branch: TreeBranch, figure: TreeFigure) -> str:
    """Without an emphasised branch they all weigh the same."""
    return "step" if branch.key or not any(other.key for other in figure.branches) else "soft"


def _split(source: str, target: str, points: tuple[Point, ...], branch: TreeBranch) -> Line:
    straight = points if points[0][1] != points[-1][1] else (points[0], points[-1])
    return Line(f"{source}→{target}", source, target, "split", straight, arrow=False, key=bool(branch.key))


def _wide(figure: TreeFigure) -> Scene | list[str]:
    canvas = Canvas()
    height = ROW_H * len(figure.branches)
    middle = height // 2
    root = canvas.name(figure.root, ROOT_W - 36, ROOT_FONT, 3)
    half = (len(root) * line_height(ROOT_FONT) + 46) // 2
    canvas.boxes.append(Box("root", Rect(0, middle - half, ROOT_W, middle + half), "root", figure.root, root, ROOT_FONT))
    for index, branch in enumerate(figure.branches):
        top, y = index * ROW_H, index * ROW_H + ROW_H // 2
        if index:
            canvas.rules.append(Rect(BRANCH_X, top, WIDE_W, top + 1))
        rect = Rect(BRANCH_X, y - BRANCH_H // 2, BRANCH_X + BRANCH_W, y + BRANCH_H // 2)
        canvas.boxes.append(Box(branch.id, rect, _role(branch, figure), branch.name,
                                canvas.name(branch.name, BRANCH_W - 2 * BOX_PAD, BRANCH_FONT, 2), BRANCH_FONT))
        if branch.key:
            canvas.labels.append(Label(branch.key, BRANCH_X, rect.y0 - _KEY_GAP, "start", KEY_FONT, "key", bold=True))
        canvas.lines.append(_split("root", branch.id, ((ROOT_W, middle), (TRUNK_X, middle), (TRUNK_X, y), (BRANCH_X, y)), branch))
        for number, text in enumerate(branch.leaves):
            at = y + (2 * number - len(branch.leaves) + 1) * LEAF_STEP
            leaf = Box(f"{branch.id}-leaf-{number + 1}", Rect(LEAF_X, at - LEAF_H // 2, WIDE_W, at + LEAF_H // 2), "leaf", text,
                       canvas.wrap(text, WIDE_W - LEAF_X - 2 * BOX_PAD, LEAF_FONT, 1), LEAF_FONT)
            canvas.boxes.append(leaf)
            canvas.lines.append(_split(branch.id, leaf.id, ((rect.x1, y), (SPLIT_X, y), (SPLIT_X, at), (LEAF_X, at)), branch))
    return canvas.messages or canvas.scene("wide", WIDE_W, height)


def _narrow(figure: TreeFigure) -> Scene | list[str]:
    canvas = Canvas()
    root = canvas.name(figure.root, NARROW_W - 36, ROOT_FONT, 2)
    bottom = len(root) * line_height(ROOT_FONT) + 28
    canvas.boxes.append(Box("root", Rect(0, 0, NARROW_W, bottom), "root", figure.root, root, ROOT_FONT))
    top = bottom + 20
    for branch in figure.branches:
        if branch.key:
            canvas.labels.append(Label(branch.key, NARROW_X, top + KEY_FONT, "start", KEY_FONT, "key", bold=True))
            top += KEY_FONT + _KEY_GAP
        rect = Rect(NARROW_X, top, NARROW_W, top + NARROW_BRANCH_H)
        canvas.boxes.append(Box(branch.id, rect, _role(branch, figure), branch.name,
                                canvas.name(branch.name, rect.width - 2 * BOX_PAD, BRANCH_FONT, 1), BRANCH_FONT))
        canvas.lines.append(_split("root", branch.id, ((NARROW_TRUNK_X, bottom), (NARROW_TRUNK_X, rect.cy), (NARROW_X, rect.cy)),
                                   branch))
        top = rect.y1 + 10
        for text in branch.leaves:
            top = canvas.text(text, NARROW_X + _NARROW_INSET, top, NARROW_W - NARROW_X - _NARROW_INSET, LEAF_FONT, "note", 2) + 6
        top += 14
    return canvas.messages or canvas.scene("narrow", NARROW_W, top - 14)


def layout_tree(figure: TreeFigure) -> tuple[Scene, ...] | list[str]:
    """The wide and the narrow scene, or the reasons the tree cannot be drawn."""
    scenes = []
    for draw in (_wide, _narrow):
        scene = draw(figure)
        messages = scene if isinstance(scene, list) else check_scene(scene)
        if messages:
            return messages
        scenes.append(scene)
    return tuple(scenes)
