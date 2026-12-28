"""The past breakages stay away, and inputs at the limits are either drawn or refused with advice."""
from __future__ import annotations

import json
import unittest
from decimal import Decimal

from conftest import REAL_CHROME
from figure_doc import TESTS, build, check, document
from figure_ir import enumeration_section, evidence_section, flow_section
from test_render_probe import one_browser
from ve_components.diagnostics import ContractError, DiagnosticCollector
from ve_components.figures.render import LAYOUTS
from ve_components.figures.scene import check_scene
from ve_components.figures.validation import (
    MAX_CLAIM, MAX_EVIDENCE, MAX_FLOW_NODES, MAX_ITEMS, MAX_NAME, MAX_NOTE, validate_figure_section,
)
from ve_components.render_probe import probe_document

ADVICE = "短くする、details へ移す、図を分ける のどれかで直してください"
# Long English words do not fit a name of 12 characters; the author is told how to go on.
REFUSED = {"enumeration-english": [
    f"項目1の name は12字以内です（17字）。{ADVICE}",
    f"項目1の note は30字以内です（33字）。{ADVICE}",
    f"項目2の note は30字以内です（31字）。{ADVICE}",
]}
NAMES = [f"{form}-{size}" for form in ("flow", "evidence-map", "enumeration") for size in ("min", "full", "english")]


def limit(name: str) -> dict:
    return json.loads((TESTS / f"figure-limit-{name}.json").read_text("utf-8"), parse_float=Decimal)


def scenes(section: dict):
    figure = validate_figure_section(section, "section", DiagnosticCollector(), set())
    return LAYOUTS[figure.form](figure.body)


def past_breakages() -> list[dict]:
    """The spec's section 1 as far as phase 1 draws it: branches, forks, notes, and a word cut in two."""
    word = enumeration_section("sec-word", claim="関門は3条件のAND確認で資料化を止める")
    word["enumeration"]["items"][0]["name"] = "3条件のAND確認"
    return [evidence_section("sec-branches"), flow_section("sec-fork"), word]


class PastBreakageTest(unittest.TestCase):
    def test_scenes_are_clean(self):
        for section in past_breakages():
            for scene in scenes(section):
                with self.subTest(id=section["id"], viewport=scene.viewport):
                    self.assertEqual(check_scene(scene), [])

    def test_every_branch_leaves_the_edge_of_the_conclusion(self):
        for scene in scenes(evidence_section()):
            conclusion = next(box.rect for box in scene.boxes if box.id == "conclusion")
            self.assertEqual(len(scene.lines), 3)
            for line in scene.lines:
                x, y = line.points[0]
                self.assertTrue(x == conclusion.x1 or y == conclusion.y1, line.id)

    def test_a_latin_word_is_never_cut(self):
        for scene in scenes(past_breakages()[2]):
            lines = next(box.lines for box in scene.boxes if "AND" in "".join(box.lines))
            self.assertTrue(any("AND" in line for line in lines), lines)

    @unittest.skipUnless(REAL_CHROME, "Chrome is not installed")
    def test_drawn_page_is_clean(self):
        for section in past_breakages():
            with self.subTest(id=section["id"]), one_browser():
                self.assertEqual(probe_document(build(document(section)), chrome=REAL_CHROME), [])


class LimitTest(unittest.TestCase):
    def test_drawn_or_refused_with_advice(self):
        self.assertEqual({p.name for p in TESTS.glob("figure-limit-*.json")}, {f"figure-limit-{n}.json" for n in NAMES})
        for name in NAMES:
            with self.subTest(name=name):
                if name in REFUSED:
                    with self.assertRaises(ContractError) as caught:
                        build(document(limit(name)))
                    self.assertEqual([d.message for d in caught.exception.diagnostics], REFUSED[name])
                else:
                    self.assertEqual(check(build(document(limit(name)))), [])

    def test_full_inputs_reach_the_limits(self):
        flow, evidence, items = (limit(f"{form}-full") for form in ("flow", "evidence-map", "enumeration"))
        rows, points = evidence["evidence-map"]["evidence"], items["enumeration"]["items"]
        self.assertEqual({len(s["claim"]) for s in (flow, evidence, items)}, {MAX_CLAIM})
        self.assertEqual((len(flow["flow"]["nodes"]), len(rows), len(points)), (MAX_FLOW_NODES, MAX_EVIDENCE, MAX_ITEMS))
        for names in ([n["name"] for n in flow["flow"]["nodes"]], [r["supports"] for r in rows], [p["name"] for p in points]):
            self.assertEqual(max(map(len, names)), MAX_NAME)
        for notes in ([r["note"] for r in rows], [p["note"] for p in points]):
            self.assertEqual(max(map(len, notes)), MAX_NOTE)

    @unittest.skipUnless(REAL_CHROME, "Chrome is not installed")
    def test_drawn_limits_are_clean_in_the_browser(self):
        for name in NAMES:
            if name not in REFUSED:
                with self.subTest(name=name), one_browser():
                    self.assertEqual(probe_document(build(document(limit(name))), chrome=REAL_CHROME), [])


if __name__ == "__main__":
    unittest.main()
