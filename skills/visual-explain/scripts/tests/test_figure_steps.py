"""Every part of every figure says when it appears, so the page can build the figure up in reading order."""
from __future__ import annotations

import re
import unittest
from dataclasses import replace

import figure_ir
from figure_doc import REGISTRY, TESTS, check
from ve_components.diagnostics import DiagnosticCollector
from ve_components.figures.checks import check_figures
from ve_components.figures.grid import grid_scene
from ve_components.figures.model import FORMS
from ve_components.figures.render import LAYOUTS, draw_svg, render_figure
from ve_components.figures.scene import Bar, Scene, renumber
from ve_components.figures.validation import validate_figure_section
from ve_components.grid_layout import Rect

SAMPLES = {
    "flow": figure_ir.flow_section, "evidence-map": figure_ir.evidence_section, "enumeration": figure_ir.enumeration_section,
    "matrix": figure_ir.matrix_section, "chevron": figure_ir.chevron_section, "logic-tree": figure_ir.tree_section,
    "grid-diagram": figure_ir.grid_section, "bars": figure_ir.bars_section, "kpi": figure_ir.kpi_section,
    "slope": figure_ir.slope_section, "waterfall": figure_ir.waterfall_section, "stairs": figure_ir.stairs_section,
    "pyramid": figure_ir.pyramid_section,
}


def section(form: str, change=None):
    raw = SAMPLES[form]()
    if change is not None:
        change(raw[form])
    found = DiagnosticCollector()
    result = validate_figure_section(raw, "section", found, set())
    assert not found.diagnostics, [d.message for d in found.diagnostics]
    return result


def scenes(form: str, change=None) -> tuple[Scene, ...]:
    found = LAYOUTS[form](section(form, change).body)
    assert not isinstance(found, list), found
    return found


def marks(scene: Scene) -> list:
    """The parts that carry the figure; only the ground they stand on is always there."""
    return [*scene.boxes, *scene.lines, *(bar for bar in scene.bars if bar.role != "floor"), *scene.trends, *scene.climbs, *scene.discs]


def all_steps(scene: Scene) -> set[int]:
    return {part.step for part in (*marks(scene), *scene.labels)}


def step_of(scene: Scene, text: str) -> int:
    """When a name or a sentence appears; the first line of a wrapped one is enough."""
    found = [box.step for box in scene.boxes if box.label == text] or [
        label.step for label in scene.labels if label.text == text or len(label.text) > 2 and text.startswith(label.text)]
    assert found, text
    return found[0]


class StepOrderTest(unittest.TestCase):
    def in_order(self, scene: Scene, *texts: str) -> None:
        steps = [step_of(scene, text) for text in texts]
        self.assertEqual(steps, sorted(set(steps)), list(zip(texts, steps)))

    def test_every_figure_is_built_up_in_one_unbroken_order(self):
        self.assertEqual(set(SAMPLES), set(FORMS))
        for form in FORMS:
            for scene in scenes(form):
                with self.subTest(form=form, viewport=scene.viewport):
                    self.assertNotIn(0, {part.step for part in marks(scene)})
                    steps = all_steps(scene) - {0}
                    self.assertEqual(steps, set(range(1, len(steps) + 1)))
                    self.assertGreaterEqual(len(steps), 2)

    def test_the_ground_is_always_there(self):
        for form, roles in (("flow", {"lane", "axis"}), ("grid-diagram", {"region"}), ("matrix", {"axis"}), ("pyramid", {"axis"}),
                            ("slope", {"axis"})):
            ground = [label for label in scenes(form)[0].labels if label.role in roles and label.step == 0]
            self.assertTrue(ground, form)
        self.assertEqual({bar.step for scene in scenes("waterfall") for bar in scene.bars if bar.role == "floor"}, {0})
        self.assertEqual([label.text for label in scenes("matrix")[0].labels if label.step == 0], ["操作"])

    def test_a_line_never_comes_before_the_box_it_leaves(self):
        for form in ("flow", "grid-diagram", "logic-tree", "evidence-map", "chevron"):
            for scene in scenes(form):
                boxes = {box.id: box.step for box in scene.boxes}
                self.assertTrue(scene.lines, form)
                for line in scene.lines:
                    with self.subTest(form=form, viewport=scene.viewport, line=line.id):
                        self.assertGreaterEqual(line.step, boxes[line.source])

    def test_a_label_comes_with_its_line(self):
        for form, count in (("flow", 3), ("grid-diagram", 5), ("chevron", 1)):
            for scene in scenes(form):
                lines = {line.id: line.step for line in scene.lines}
                named = [label for label in scene.labels if label.line]
                self.assertEqual(len(named), count, form)
                for label in named:
                    self.assertEqual(label.step, lines[label.line], (form, label.text))

    def test_a_flow_goes_column_by_column(self):
        (scene,) = scenes("flow")
        boxes = {box.id: box.step for box in scene.boxes}
        lines = {line.id: line.step for line in scene.lines}
        order = [boxes["write"], lines["write→build"], boxes["build"], lines["build→check"], boxes["check"], lines["check→write"],
                 lines["check→look"], boxes["look"], lines["look→judge"], boxes["judge"], lines["judge→apply"], boxes["apply"],
                 lines["apply→write"]]
        self.assertEqual(order, list(range(1, 14)))

    def test_a_grid_goes_row_by_row(self):
        (scene,) = scenes("grid-diagram")
        boxes = {box.id: box.step for box in scene.boxes}
        lines = {line.id: line.step for line in scene.lines}
        self.assertEqual({boxes[name] for name in ("mic", "ear", "stt", "cloud")}, {1})
        self.assertEqual({lines[name] for name in ("mic→ear", "ear→stt", "stt→cloud")}, {2})
        self.assertEqual((boxes["brain"], lines["stt→brain"], boxes["tts"], lines["brain→tts"], lines["mouth→ear"]), (3, 4, 5, 6, 6))

    def test_each_other_form_follows_its_own_order(self):
        for scene in scenes("evidence-map"):
            self.in_order(scene, "今四半期で開始", "費用が増える", "時間がかかる", "障害が減る")
            self.assertEqual(step_of(scene, "運用費が前年より増えた"), 2)
        for scene in scenes("logic-tree"):
            self.in_order(scene, "速く安全に出す", "本体の中の境目", "頭脳との境目", "端末との境目", "部品と守り")
            self.assertEqual(step_of(scene, "いちばん効く"), step_of(scene, "本体の中の境目"))
        for scene in scenes("matrix"):
            self.in_order(scene, "読むだけ", "取り消しにくい操作", "本人だけの操作")
        wide = scenes("matrix")[0]
        self.assertEqual((step_of(wide, "ふだん"), step_of(wide, "危険を許す"), step_of(wide, "読むだけ")), (1, 1, 2))
        for scene in scenes("chevron"):
            self.in_order(scene, "名前を待つ", "渡す: 呼ばれた合図", "質問を聞く", "渡す: 録音", "文字にする")
            self.assertEqual(scene.lines[-1].step, max(all_steps(scene)))
        for scene in scenes("bars"):
            self.in_order(scene, "0回", "1回", "2回", "3回以上")
            self.assertEqual({label.step for label in scene.labels if label.role == "key"}, {5})
        for scene in scenes("kpi"):
            self.in_order(scene, "試験の合格率", "返事が始まるまで", "作り直しの回数")
        for scene in scenes("slope"):
            self.in_order(scene, "遅い1割の回答", "ふつうの回答", "最初の一語")
        for scene in scenes("pyramid"):
            self.in_order(scene, "だれに届けるか", "何を約束するか", "どう見せるか")

    def test_a_waterfall_ends_with_the_reason(self):
        for scene in scenes("waterfall"):
            self.in_order(scene, "いまの時間", "待ちをなくす", "転記をやめる", "並べて進める", "確認を足す", "見込み", "同じ表を二つの部署が作っていたため")
            joints = [bar.step for bar in scene.bars if bar.role == "joint"]
            self.assertEqual(joints, [2, 3, 4, 5, 6])          # each joint leads to the bar it comes with

    def test_stairs_climb_from_the_bottom_on_both_screens(self):
        for scene in scenes("stairs"):
            self.in_order(scene, "各自で書く", "書き方の見本を1つ選ぶ", "型を決める", "型から外れたら出せなくする", "必ず型に通す", "直しの回数を数え始める",
                          "数で見直す")
            self.assertEqual(step_of(scene, "各自で書く"), 1)
            self.assertEqual(sorted(climb.step for climb in scene.climbs), [2, 4, 6])

    def test_wide_and_narrow_tell_the_same_order(self):
        for form in FORMS:
            found = scenes(form)
            if len(found) == 1:
                continue
            with self.subTest(form=form):
                # Boxes where a form has them, otherwise the names beside its bars.
                order = [[box.label for box in sorted(scene.boxes, key=lambda box: box.step) if box.role not in ("leaf", "header")]
                         or [label.text for label in sorted(scene.labels, key=lambda label: label.step) if label.role == "cell"]
                         for scene in found]
                shared = [[text for text in texts if all(other.count(text) == 1 for other in order)] for texts in order]
                self.assertGreaterEqual(len(shared[0]), 2 if form != "matrix" else 3)
                self.assertEqual(shared[0], shared[1])

    def test_missing_parts_leave_no_gap(self):
        def zero(body):
            body["start"]["value"], body["end"]["value"] = 0, 5
            body["steps"] = [{"name": "足す", "delta": 8, "reason": "新しい窓口が増えた"}, {"name": "引く", "delta": -3}]
        for form, change in (("waterfall", zero), ("bars", lambda body: body.update(compare="none"))):
            for scene in scenes(form, change):
                self.assertEqual(all_steps(scene) - {0}, set(range(1, max(all_steps(scene)) + 1)), form)

    def test_renumber_closes_gaps_and_keeps_the_order(self):
        bars = tuple(Bar(Rect(0, at, 1, at + 1), "base", step=step) for at, step in enumerate((7, 0, 3, 7, 40)))
        scene = renumber(Scene("wide", 10, 10, (), (), (), bars=bars))
        self.assertEqual([bar.step for bar in scene.bars], [2, 0, 1, 2, 3])
        self.assertEqual([replace(bar, step=0) for bar in scene.bars], [replace(bar, step=0) for bar in bars])


class StepMarkupTest(unittest.TestCase):
    MESSAGE = "図の部品の順番（data-ve-step）が 1 からの連番になっていません"

    def messages(self, markup: str, *, motion: bool = True) -> list[str]:
        return [d.message for d in check_figures(markup, motion=motion)]

    def test_the_page_carries_every_step(self):
        for form in FORMS:
            page = render_figure(section(form), REGISTRY).markup
            with self.subTest(form=form):
                self.assertEqual(self.messages(page), [])
                for svg, scene in zip(re.findall(r"<svg.*?</svg>", page, re.S), scenes(form)):
                    self.assertEqual({int(n) for n in re.findall(r' data-ve-step="(\d+)"', svg)}, all_steps(scene) - {0})
        flow = render_figure(section("flow"), REGISTRY).markup
        self.assertRegex(flow, r'<text class="ve-fig-back"[^>]* data-ve-step="6" data-ve-for="check→write">不合格</text>')

    def test_a_small_picture_has_no_steps(self):
        scene = grid_scene(section("grid-diagram", lambda body: body.update(
            nodes=body["nodes"][:3], edges=body["edges"][:2], regions=[])).body, thumb=True)
        svg = draw_svg(scene, "opt", "小図")
        self.assertNotIn("data-ve-step", svg)
        self.assertNotIn("data-ve-for", svg)

    def test_a_missing_or_broken_step_is_refused(self):
        page = render_figure(section("flow"), REGISTRY).markup
        box = re.search(r'<g data-ve-box="check"[^>]*>', page).group(0)
        for name, broken in (
            ("all gone", re.sub(r' data-ve-step="\d+"', "", page)),
            ("one box without", page.replace(box, re.sub(r' data-ve-step="\d+"', "", box))),
            ("a gap", page.replace('data-ve-step="13"', 'data-ve-step="14"')),
        ):
            with self.subTest(name):
                self.assertNotEqual(broken, page)
                self.assertIn(self.MESSAGE, self.messages(broken))
                self.assertEqual(self.messages(broken, motion=False), [])
        for value in ("0", "x", "01", ""):
            self.assertTrue(any("許可されていない値です" in m for m in self.messages(page.replace('data-ve-step="13"', f'data-ve-step="{value}"'))))

    def test_a_line_or_its_words_out_of_step_are_refused(self):
        page = render_figure(section("flow"), REGISTRY).markup
        line = re.search(r'<g data-ve-line="check→look"[^>]*>', page).group(0)
        early = page.replace(line, line.replace('data-ve-step="7"', 'data-ve-step="1"'))
        self.assertIn("線 'check→look' が、出る箱より先に現れます", self.messages(early))
        words = re.search(r'<text [^>]*data-ve-for="check→look">', page).group(0)
        late = page.replace(words, words.replace('data-ve-step="7"', 'data-ve-step="9"'))
        self.assertIn("線 'check→look' と言葉「合格」が、別々に現れます", self.messages(late))
        lost = page.replace(words, words.replace("check→look", "check→nowhere"))
        self.assertIn("言葉「合格」の線 'check→nowhere' がありません", self.messages(lost))

    def test_earlier_documents_still_pass_without_steps(self):
        text = (TESTS / "figure-phase3-doc.html").read_text("utf-8")
        self.assertNotIn("data-ve-step", text)
        self.assertEqual(check(text), [])


if __name__ == "__main__":
    unittest.main()
