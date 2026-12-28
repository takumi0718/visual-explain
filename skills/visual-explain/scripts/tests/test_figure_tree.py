"""Logic trees: every branch and leaf is joined, and at most one branch stands out."""
from __future__ import annotations

import re
import unittest
from dataclasses import replace

from figure_doc import build, check, document
from figure_ir import tree_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.model import TreeBranch, TreeFigure
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene, label_rect
from ve_components.figures.tree import layout_tree

SAMPLE = parsed(tree_section()).body


def tree(branches: int, leaves: int, key: int | None = None) -> TreeFigure:
    """A tree whose texts are as long as the contract allows."""
    return TreeFigure("あ" * 12, tuple(TreeBranch(f"branch-{i}", "あ" * 12, ("あ" * 30,) * leaves, "あ" * 12 if i == key else "")
                                       for i in range(1, branches + 1)))


FOUR_BY_TWO = tree(4, 2)
KEY_ON_SECOND = tree(4, 2, key=2)


class TreeContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = tree_section()
        change(section["logic-tree"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_branches_become_typed(self):
        self.assertEqual(SAMPLE.root, "速く安全に出す")
        self.assertEqual(SAMPLE.branches[1], TreeBranch("branch-2", "頭脳との境目", ("橋に型の検査がない",), ""))
        self.assertEqual([branch.key for branch in SAMPLE.branches], ["いちばん効く", "", "", ""])

    def test_two_keys_are_refused(self):
        self.refuses("強調できる枝は1つだけです（'本体の中の境目' と '部品と守り'）", lambda t: t["branches"][3].update(key="次に効く"))

    def test_a_key_says_why(self):
        self.refuses("枝 '本体の中の境目' の key は空にできません", lambda t: t["branches"][0].update(key=True))
        self.refuses("key は12字以内です（13字）", lambda t: t["branches"][0].update(key="あ" * 13))

    def test_a_branch_without_a_leaf_is_refused(self):
        self.refuses("枝 '頭脳との境目' の leaves は1〜2件です（0件）", lambda t: t["branches"][1].update(leaves=[]))
        self.refuses("枝 '頭脳との境目' の leaves は1〜2件です（3件）", lambda t: t["branches"][1].update(leaves=["一", "二", "三"]))
        self.refuses("枝 '頭脳との境目' の leaves は、文の配列です", lambda t: t["branches"][1].pop("leaves"))

    def test_five_branches_are_refused(self):
        self.refuses("枝は2〜4本です（5本）。短くする", lambda t: t["branches"].append({"name": "五", "leaves": ["文"]}))
        self.refuses("枝は2〜4本です（1本）", lambda t: t.update(branches=t["branches"][:1]))

    def test_deeper_trees_are_refused(self):
        self.refuses("葉は1つの文です。その下に枝は作れません", lambda t: t["branches"][1].update(leaves=[{"name": "下の枝"}]))

    def test_text_limits(self):
        self.refuses("root は12字以内です（13字）", lambda t: t.update(root="あ" * 13))
        self.refuses("は30字以内です（31字）", lambda t: t["branches"][0]["leaves"].__setitem__(0, "あ" * 31))
        self.refuses("枝 '頭脳との境目' が重複しています", lambda t: t["branches"][3].update(name="頭脳との境目"))


class TreeLayoutTest(unittest.TestCase):
    def scenes(self, figure: TreeFigure):
        result = layout_tree(figure)
        self.assertIsInstance(result, tuple, result)
        self.assertEqual([(s.viewport, s.width) for s in result], [("wide", WIDE_W), ("narrow", NARROW_W)])
        for scene in result:
            self.assertEqual(check_scene(scene), [])
            self.assertEqual({line.relation for line in scene.lines}, {"split"})
        return result

    def test_every_branch_and_leaf_is_joined(self):
        wide, narrow = self.scenes(FOUR_BY_TWO)
        self.assertEqual({line.target for line in wide.lines}, {box.id for box in wide.boxes} - {"root"})
        self.assertEqual({line.target for line in narrow.lines}, {box.id for box in narrow.boxes} - {"root"})

    def test_only_the_key_branch_stands_out(self):
        wide, narrow = self.scenes(KEY_ON_SECOND)
        self.assertEqual({line.target for line in wide.lines if line.key},
                         {"branch-2", "branch-2-leaf-1", "branch-2-leaf-2"})
        self.assertEqual({line.target for line in narrow.lines if line.key}, {"branch-2"})
        for scene in (wide, narrow):
            roles = {box.id: box.role for box in scene.boxes if re.fullmatch(r"branch-\d", box.id)}
            self.assertEqual(roles, {"branch-1": "soft", "branch-2": "step", "branch-3": "soft", "branch-4": "soft"})

    def test_without_a_key_every_branch_weighs_the_same(self):
        wide, _ = self.scenes(FOUR_BY_TWO)
        self.assertEqual({box.role for box in wide.boxes}, {"root", "step", "leaf"})
        self.assertFalse(any(line.key for line in wide.lines))

    def test_the_key_label_does_not_touch_the_row_above(self):
        for key in range(1, 5):
            for scene in self.scenes(tree(4, 2, key=key)):
                (label,) = [label for label in scene.labels if label.role == "key"]
                box = next(box for box in scene.boxes if box.id == f"branch-{key}")
                self.assertTrue(0 <= box.rect.y0 - label_rect(label).y1 <= 10)
                if key > 1 and scene.viewport == "wide":
                    self.assertGreater(label_rect(label).y0, scene.bands[key - 2].y1)

    def test_every_size_is_drawn(self):
        for branches in range(2, 5):
            for leaves in (1, 2):
                with self.subTest(branches=branches, leaves=leaves):
                    self.assertLessEqual(self.scenes(tree(branches, leaves, key=1))[0].height, 400)

    def test_a_word_wider_than_its_box_is_refused(self):
        found = layout_tree(replace(SAMPLE, root="WWWWWWWWWWWW"))
        self.assertTrue(any("名前「WWWWWWWWWWWW」が箱に入りません" in m for m in found), found)


class TreePageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(tree_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items[0], "分ける元: 速く安全に出す")
        self.assertEqual(items[1], "本体の中の境目（いちばん効く）: 13の機能が、同じ状態を触っている / 1つ足すと、25以上のファイルに及ぶ")
        self.assertEqual(items[2], "頭脳との境目: 橋に型の検査がない")
        self.assertEqual(len(items), 5)

    def test_leaves_are_sentences_not_headings(self):
        html = build(document(tree_section()))
        leaf = re.search(r'<g data-ve-box="branch-2-leaf-1".*?</g>', html, re.S).group()
        self.assertNotIn("font-weight", leaf)


if __name__ == "__main__":
    unittest.main()
