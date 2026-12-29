"""On a narrow screen a figure whose order or position carries meaning stays in one piece."""
from __future__ import annotations

import json
import random
import unittest
from decimal import Decimal

from figure_doc import TESTS
from test_figure_random import random_section
from ve_components.diagnostics import DiagnosticCollector
from ve_components.figures.model import FigureSection
from ve_components.figures.render import LAYOUTS, draw_svg
from ve_components.figures.scene import Scene, label_rect
from ve_components.figures.validation import validate_figure_section

FORMS = ("waterfall", "bars", "pyramid", "stairs", "chevron")
RANDOM = 60


def read(raw: dict) -> FigureSection:
    return validate_figure_section(raw, "section", DiagnosticCollector(), set())


def limit(form: str, size: str) -> dict:
    raw = json.loads((TESTS / f"figure-limit-{form}-{size}.json").read_text("utf-8"), parse_float=Decimal)
    return raw if "form" in raw else next(s for s in raw["sections"] if s.get("form") == form)


def between(scene: Scene) -> list[str]:
    """The texts that stand between two marks, in the column the marks fill."""
    marks = [box.rect for box in scene.boxes] or [bar.rect for bar in scene.bars if bar.role not in ("joint", "floor")]
    left, right = min(mark.x0 for mark in marks), max(mark.x1 for mark in marks)
    first, last = min(mark.y0 for mark in marks), max(mark.y1 for mark in marks)
    found = []
    for label in scene.labels:
        rect = label_rect(label)
        beside_a_mark = any(mark.y0 <= rect.cy <= mark.y1 for mark in marks)
        if first < rect.cy < last and rect.x0 < right and rect.x1 > left and not beside_a_mark:
            found.append(label.text)
    return found


class NarrowPictureTest(unittest.TestCase):
    def test_no_text_comes_between_two_marks(self):
        for form in FORMS:
            rng, sections = random.Random(f"narrow-{form}"), [limit(form, size) for size in ("min", "full", "english")]
            if form != "chevron":
                # An amount of 0 has no mark of its own, so its number stands alone on purpose.
                sections += [raw for raw in (random_section(form, rng) for _ in range(RANDOM)) if ": Decimal('0')" not in repr(raw)]
            drawn = 0
            for raw in sections:
                scenes = LAYOUTS[form](read(raw).body)
                if isinstance(scenes, tuple):
                    drawn += 1
                    with self.subTest(form=form, raw=raw):
                        self.assertEqual(between(scenes[1]), [])
            self.assertGreater(drawn, len(sections) // 2, form)

    def test_a_joint_runs_the_way_the_bars_follow_each_other(self):
        wide, narrow = LAYOUTS["waterfall"](read(limit("waterfall", "min")).body)
        for scene, fixed in ((wide, 1), (narrow, 0)):
            joints = [bar.rect for bar in scene.bars if bar.role == "joint"]
            drawn = [line.split('points="')[1].split('"')[0] for line in draw_svg(scene, "x", "図").split("<polyline")[1:]]
            self.assertEqual(len(drawn), len(joints))
            for points in drawn:
                start, end = (tuple(map(int, pair.split(","))) for pair in points.split())
                self.assertEqual(start[fixed], end[fixed])
                self.assertNotEqual(start[1 - fixed], end[1 - fixed])


if __name__ == "__main__":
    unittest.main()
