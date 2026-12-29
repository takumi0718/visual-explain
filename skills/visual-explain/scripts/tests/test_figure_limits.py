"""The past breakages stay away, and inputs at the limits are either drawn or refused with advice."""
from __future__ import annotations

import json
import unittest
from decimal import Decimal

from conftest import REAL_CHROME
from figure_doc import TESTS, build, check, document
from figure_ir import (
    chevron_section, enumeration_section, evidence_section, flow_section, grid_section, slope_section, tree_section,
)
from test_render_probe import one_browser
from ve_components.diagnostics import ContractError, DiagnosticCollector
from ve_components.figures.forms import (
    MAX_BRANCHES, MAX_CELL_NOTE, MAX_COLUMNS, MAX_EDGES, MAX_GRID_COLS, MAX_GRID_ROWS, MAX_LEAVES, MAX_NODES, MAX_REGIONS,
    MAX_ROWS, MAX_STEPS,
)
from ve_components.figures.measures import (
    MAX_BARS, MAX_CHANGES, MAX_CONDITION, MAX_MEASURES, MAX_SLOPES, MAX_STAIRS, MAX_TIERS, MAX_WHY,
)
from ve_components.figures.model import FORMS
from ve_components.figures.reader import MAX_AXIS, MAX_UNIT
from ve_components.figures.render import LAYOUTS
from ve_components.figures.scene import check_scene, label_rect, leaves_edge
from ve_components.figures.validation import (
    MAX_CASE_NAME, MAX_CASES, MAX_CLAIM, MAX_EVIDENCE, MAX_FLOW_NODES, MAX_ITEMS, MAX_NAME, MAX_NOTE, MAX_OUTCOME, MAX_WAY,
    validate_figure_section,
)
from ve_components.render_probe import probe_document

ADVICE = "短くする、details へ移す、図を分ける のどれかで直してください"
# Long English words do not fit a name of 12 characters; the author is told how to go on.
# Seven rows of four cells, each as long as a cell may be, are higher than a figure may be.
REFUSED = {"matrix-full": [f"図の高さが742pxあります（上限520px）。{ADVICE}"], "enumeration-english": [
    f"項目1の name は12字以内です（17字）。{ADVICE}",
    f"項目1の note は30字以内です（33字）。{ADVICE}",
    f"項目2の note は30字以内です（31字）。{ADVICE}",
]}
NAMES = [f"{form}-{size}" for form in FORMS for size in ("min", "full", "english")]


def limit(name: str) -> dict:
    return json.loads((TESTS / f"figure-limit-{name}.json").read_text("utf-8"), parse_float=Decimal)


def scenes(section: dict):
    figure = validate_figure_section(section, "section", DiagnosticCollector(), set())
    return LAYOUTS[figure.form](figure.body)


def past_breakages() -> list[dict]:
    """The spec's section 1 as far as it is redrawn: branches, forks, notes, a loop, a tree, a word cut in two, and a dot on a word."""
    word = enumeration_section("sec-word", claim="関門は3条件のAND確認で資料化を止める")
    word["enumeration"]["items"][0]["name"] = "3条件のAND確認"
    grid = grid_section("sec-grid", claim="資料にする前に、3条件のAND確認を必ず通る")
    grid["grid-diagram"]["nodes"][5]["name"] = "3条件のAND確認"
    return [evidence_section("sec-branches"), flow_section("sec-fork"), word, chevron_section("sec-loop"),
            tree_section("sec-tree"), grid, closing_dot()]


def closing_dot() -> dict:
    """The highest amount stands at the end, right under the word that names it."""
    section = slope_section("sec-dot", claim="終わりには、始めの3倍まで増えた")
    section["slope"].update({"from": "開始", "to": "終了", "highlight": "申し込み",
                             "items": [{"name": "申し込み", "from": 30, "to": 90}, {"name": "取り消し", "from": 88, "to": 89}]})
    return section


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
        for section in (past_breakages()[2], past_breakages()[5]):
            for scene in scenes(section):
                lines = next(box.lines for box in scene.boxes if "AND" in "".join(box.lines))
                self.assertTrue(any("AND" in line for line in lines), lines)

    def test_the_way_back_of_a_chevron_arrives(self):
        for scene in scenes(chevron_section()):
            (back,) = [line for line in scene.lines if line.relation == "back"]
            boxes = {box.id: box.rect for box in scene.boxes}
            self.assertTrue(leaves_edge(back.points[-1], back.points[-2], boxes["step-1"]))
            self.assertTrue(leaves_edge(back.points[0], back.points[1], boxes["step-5"]))

    def test_no_branch_of_a_tree_is_cut_off(self):
        for scene in scenes(tree_section()):
            boxes = {box.id: box.rect for box in scene.boxes}
            self.assertEqual({line.target for line in scene.lines}, set(boxes) - {"root"})
            for line in scene.lines:
                self.assertTrue(leaves_edge(line.points[0], line.points[1], boxes[line.source]), line.id)
                self.assertTrue(leaves_edge(line.points[-1], line.points[-2], boxes[line.target]), line.id)

    def test_no_dot_touches_the_name_of_its_moment(self):
        wide = scenes(closing_dot())[0]
        (end,) = [label_rect(label) for label in wide.labels if label.text == "終了"]
        self.assertTrue(all(y - trend.dot_r > end.y1 for trend in wide.trends for _x, y in (trend.start, trend.end)))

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

    def test_full_cases_reach_the_limits(self):
        cases = limit("flow-full")["flow"]["cases"]
        self.assertEqual(len(cases), MAX_CASES)
        self.assertEqual({len(case["name"]) for case in cases}, {MAX_CASE_NAME})
        self.assertEqual({len(case["outcome"]) for case in cases}, {MAX_OUTCOME})
        self.assertEqual(max(len(case["way"]) for case in cases), MAX_WAY)

    def test_full_inputs_of_the_second_phase_reach_the_limits(self):
        matrix, chevron, tree, grid = (limit(f"{form}-full")[form] for form in ("matrix", "chevron", "logic-tree", "grid-diagram"))
        self.assertEqual({len(limit(f"{form}-full")["claim"]) for form in FORMS}, {MAX_CLAIM})
        self.assertEqual((len(matrix["rows"]), len(matrix["columns"])), (MAX_ROWS, MAX_COLUMNS))
        self.assertEqual((len(chevron["steps"]), len(tree["branches"])), (MAX_STEPS, MAX_BRANCHES))
        self.assertEqual({len(branch["leaves"]) for branch in tree["branches"]}, {MAX_LEAVES})
        self.assertEqual((len(grid["nodes"]), len(grid["edges"]), len(grid["regions"])), (MAX_NODES, MAX_EDGES, MAX_REGIONS))
        self.assertEqual(tuple(max(node["cell"][axis] for node in grid["nodes"]) for axis in (0, 1)), (MAX_GRID_COLS, MAX_GRID_ROWS))
        cells = [cell for row in matrix["rows"] for cell in row["cells"]]
        for names in ([row["name"] for row in matrix["rows"]], matrix["columns"], [c["text"] for c in cells if isinstance(c, dict)],
                      [s["name"] for s in chevron["steps"]], [s["handsOver"] for s in chevron["steps"][:-1]], [chevron["loop"]],
                      [tree["root"]], [b["name"] for b in tree["branches"]], [n["name"] for n in grid["nodes"]]):
            self.assertEqual(max(map(len, names)), MAX_NAME)
        for notes in ([c for c in cells if isinstance(c, str)], [s["note"] for s in chevron["steps"]],
                      [leaf for branch in tree["branches"] for leaf in branch["leaves"]]):
            self.assertEqual({len(note) for note in notes}, {MAX_NOTE})
        self.assertEqual(max(len(c["note"]) for c in cells if isinstance(c, dict)), MAX_CELL_NOTE)

    def test_full_inputs_of_the_third_phase_reach_the_limits(self):
        bars, kpi, slope, waterfall, stairs, pyramid = (
            limit(f"{form}-full")[form] for form in ("bars", "kpi", "slope", "waterfall", "stairs", "pyramid"))
        parts = (bars["items"], kpi["items"], slope["items"], waterfall["steps"], stairs["steps"], pyramid["tiers"])
        self.assertEqual(tuple(map(len, parts)), (MAX_BARS, MAX_MEASURES, MAX_SLOPES, MAX_CHANGES, MAX_STAIRS, MAX_TIERS))
        for group in (*parts, [waterfall["start"], waterfall["end"]], [{"name": slope["from"]}, {"name": slope["to"]}]):
            self.assertEqual(max(len(part["name"]) for part in group), MAX_NAME)
        self.assertEqual({len(raw["unit"]) for raw in (bars, slope, waterfall, kpi["items"][0])}, {MAX_UNIT})
        self.assertEqual(max(len(step.get("reason", "")) for step in waterfall["steps"]), MAX_NOTE)
        self.assertEqual({len(step["toNext"]) for step in stairs["steps"][:-1]}, {MAX_CONDITION})
        self.assertEqual({len(tier["why"]) for tier in pyramid["tiers"]}, {MAX_WHY})
        self.assertEqual(len(pyramid["axis"]), MAX_AXIS)

    @unittest.skipUnless(REAL_CHROME, "Chrome is not installed")
    def test_drawn_limits_are_clean_in_the_browser(self):
        for name in NAMES:
            if name not in REFUSED:
                with self.subTest(name=name), one_browser():
                    self.assertEqual(probe_document(build(document(limit(name))), chrome=REAL_CHROME), [])


if __name__ == "__main__":
    unittest.main()
