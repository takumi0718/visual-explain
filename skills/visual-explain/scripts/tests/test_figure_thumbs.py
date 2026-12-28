"""Option pictures drawn on the shared foundation, and the older ones that must keep working."""
from __future__ import annotations

import copy
import re
import unittest

from build_explainer import build_document
from figure_doc import COMPONENTS, REGISTRY, SKELETON, build, check
from test_grid_diagram_thumbnails import ALL, LIMITED, assembly as old_assembly
from test_grid_diagram_thumbnails import errors
from ve_components.diagnostics import ContractError
from ve_components.figures.grid import grid_scene
from ve_components.figures.model import GridFigure
from ve_components.figures.scene import check_scene
from ve_components.metrics import text_metrics
from ve_components.renderers import TRUSTED_RENDERERS
from ve_components.validation import validate_assembly

NEW = ({"nodes": [{"id": "limited", "name": "限定して公開", "cell": [1, 1], "tone": "primary"},
                  {"id": "check", "name": "影響を確かめる", "cell": [2, 1]}, {"id": "expand", "name": "全顧客へ広げる", "cell": [3, 1]}],
        "edges": [{"from": "limited", "to": "check"}, {"from": "check", "to": "expand", "label": "合格"}]},
       {"nodes": [{"id": "all", "name": "全顧客へ公開", "cell": [1, 1], "tone": "primary"},
                  {"id": "risk", "name": "誤りも全体へ", "cell": [2, 1], "tone": "warning"}],
        "edges": [{"from": "all", "to": "risk"}]})
OLD_IN_NEW = ("選択肢の図は新しい書き方に変わりました。grid と id 付きの線をやめ、nodes の label を name にしてください")


def assembly(*figures) -> dict:
    raw = old_assembly()
    for option, figure in zip(raw["sections"][1]["options"], figures or NEW):
        option["figure"] = copy.deepcopy(figure)
    return raw


def build_new(raw: dict) -> str:
    return build_document(raw, REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS, document_path="thumbs.html", new_document=True)


class ThumbContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        raw = assembly()
        change(raw["sections"][1]["options"][0]["figure"])
        found = errors(raw)
        self.assertTrue(any(part in message for message in found), found)

    def test_both_forms_are_read(self):
        figure = validate_assembly(assembly()).sections[1].options[0].figure
        self.assertIsInstance(figure, GridFigure)
        self.assertEqual((figure.cols, figure.rows, figure.nodes[0].label), (3, 1, "限定して公開"))
        self.assertNotIsInstance(validate_assembly(old_assembly()).sections[1].options[0].figure, GridFigure)

    def test_limits_of_a_small_picture(self):
        self.refuses("格子は3列×3行までです（4列×1行）", lambda f: f["nodes"][2].update(cell=[4, 1]))
        self.refuses("格子は3列×3行までです（3列×4行）", lambda f: f["nodes"][2].update(cell=[3, 4]))
        self.refuses("grid-diagram に不正なフィールド 'markers'", lambda f: f.update(markers=[{"n": 1, "target": "check"}]))
        self.refuses("箱は1〜9個です（0個）", lambda f: f.update(nodes=[], edges=[]))

    def test_half_changed_pictures_say_what_is_left(self):
        self.refuses("grid は書けません", lambda f: f.update(grid={"cols": 3, "rows": 1}))
        self.refuses("label ではなく name", lambda f: f["nodes"][0].update(label=f["nodes"][0].pop("name")))

    def test_all_options_or_none_carry_a_picture(self):
        raw = assembly()
        del raw["sections"][1]["options"][1]["figure"]
        self.assertIn("選択肢の図は、取り下げていない選択肢すべてに付ける必要があります", errors(raw))


class ThumbSceneTest(unittest.TestCase):
    def scene(self, figure: dict):
        scene = grid_scene(validate_assembly(assembly(figure)).sections[1].options[0].figure, thumb=True)
        self.assertNotIsInstance(scene, list, scene)
        self.assertEqual(check_scene(scene), [])
        return scene

    def test_the_size_follows_the_cells(self):
        scene = self.scene(NEW[0])
        self.assertEqual((scene.viewport, scene.width, scene.height), ("thumb", 648, 72))
        self.assertEqual({box.rect.height for box in scene.boxes}, {52})
        nine = {"nodes": [{"id": f"n{i}", "name": "あ" * 12, "cell": [1 + i % 3, 1 + i // 3]} for i in range(9)],
                "edges": [{"from": f"n{i}", "to": f"n{i + 3}"} for i in range(6)]}
        self.assertEqual((self.scene(nine).width, self.scene(nine).height), (648, 216))
        self.assertEqual(self.scene({"nodes": [{"id": "one", "name": "一つだけ", "cell": [1, 1]}]}).width, 216)

    def test_regions_have_room_for_their_names(self):
        scene = self.scene({**NEW[0], "regions": [{"name": "はじめ", "from": [1, 1], "to": [1, 1]},
                                                  {"name": "あとから", "from": [2, 1], "to": [3, 1]}]})
        self.assertEqual(len(scene.shades), 2)

    def test_a_picture_that_cannot_be_drawn_is_named(self):
        crowded = copy.deepcopy(NEW[0])
        crowded["edges"][1]["label"] = "とても長い条件の名前です"
        with self.assertRaises(ContractError) as caught:
            build(assembly(crowded, NEW[1]))
        (found,) = caught.exception.diagnostics
        self.assertIn("ラベル「とても長い条件の名前です」を置く場所がありません", found.message)
        self.assertEqual(found.path, "ask[sec-ask].options[1]")


class ThumbPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = build(assembly())
        cls.figures = re.findall(r"<figure [^>]*data-ve-thumb.*?</figure>", cls.html, re.S)

    def test_new_thumbs_pass_the_document_check(self):
        self.assertEqual(check(self.html), [])
        self.assertEqual(len(self.figures), 2)
        self.assertIn('<figure data-ve-figure="grid-diagram" data-ve-thumb', self.figures[0])
        self.assertIn('<svg class="ve-fig-thumb" id="sec-ask-opt-1-svg" viewBox="0 0 648 72" role="img"'
                      ' aria-label="限定対象で段階公開する の図">', self.figures[0])
        self.assertIn("<li>影響を確かめる → 全顧客へ広げる（合格）</li>", self.figures[0])
        self.assertNotIn("data-ve-blk", "".join(self.figures))
        self.assertEqual(build_new(assembly()), build(assembly()).replace(
            re.search(r'data-ve-document-path="[^"]*"', build(assembly())).group(), 'data-ve-document-path="thumbs.html"'))

    def test_only_the_new_stylesheets_are_shipped(self):
        self.assertIn('data-ve-asset="figure-v3-2.css"', self.html)
        self.assertNotIn('data-ve-asset="grid-diagram.css"', self.html)

    def test_old_thumbs_in_a_new_document_are_refused(self):
        with self.assertRaises(ContractError) as caught:
            build_new(assembly(LIMITED, ALL))
        self.assertEqual([d.message for d in caught.exception.diagnostics], [OLD_IN_NEW])

    def test_an_existing_document_with_old_thumbs_still_passes(self):
        html = build(old_assembly())
        self.assertEqual(check(html), [])
        self.assertEqual(html.count('class="ve-gd ve-gd-thumb"'), 2)

    def forged(self, old: str, new: str) -> list[str]:
        at = self.html.index(self.figures[0])
        changed = self.html[:at] + self.figures[0].replace(old, new, 1) + self.html[at + len(self.figures[0]):]
        self.assertNotEqual(changed, self.html)
        return check(changed)

    def test_a_thumb_with_a_broken_line_is_refused(self):
        points = re.search(r'<polyline class="ve-fig-line" points="(\d+),(\d+) ', self.figures[0])
        x, y = int(points.group(1)), points.group(2)
        found = self.forged(f'points="{x},{y} ', f'points="{x + 1},{y} ')
        self.assertIn("線 'limited→check' の端が箱 'limited' に届いていません", found)

    def test_a_thumb_of_another_size_or_name_is_refused(self):
        for old, new in (("0 0 648 72", "0 0 864 72"), ("0 0 648 72", "0 0 648 288"), ("0 0 648 72", "0 0 640 72"),
                         ('id="sec-ask-opt-1-svg"', 'id="other-svg"'), ('"ve-fig-thumb"', '"ve-fig-wide"')):
            with self.subTest(new=new):
                self.assertIn("許可されていない <svg> の id か大きさです", self.forged(old, new))
        self.assertTrue(any("onclick" in m for m in self.forged("<rect ", '<rect onclick="x" ')))
        self.assertIn("選択肢の図には <svg> がちょうど1つ必要です", self.forged("<svg ", "<p></p><svgx "))

    def test_a_thumb_outside_a_decision_is_refused(self):
        self.assertIn("選択肢の図は decision ask にだけ置けます",
                      check(self.html.replace('data-ve-ask-type="decision"', 'data-ve-ask-type="request"', 1)))
        moved = self.html.replace('<section data-ve-section-kind="closing"', self.figures[0] + '<section data-ve-section-kind="closing"', 1)
        self.assertNotEqual(check(moved), [])

    def test_thumb_text_is_not_counted_as_prose(self):
        plain = assembly()
        for option in plain["sections"][1]["options"]:
            del option["figure"]
        self.assertEqual(text_metrics(self.html).body_chars, text_metrics(build(plain)).body_chars)

    def test_thumbs_keep_their_size_on_a_phone(self):
        css = (COMPONENTS / "figure-v3-2.css").read_text("utf-8")
        rules = dict(re.findall(r'\.ve-fig-thumb\[viewBox\^="0 0 (\d+) "\] \{ width: ([\d.]+)rem; min-width: \2rem; \}', css))
        self.assertEqual({int(width): float(rem) * 16 for width, rem in rules.items()}, {216: 216, 432: 432, 648: 648})

    def test_the_answers_a_reader_copies_do_not_change(self):
        def digest(html: str) -> str:
            return re.search(r'data-ve-ask-digest="([^"]+)"', html).group(1)
        self.assertEqual(digest(self.html), digest(build(old_assembly())))


if __name__ == "__main__":
    unittest.main()
