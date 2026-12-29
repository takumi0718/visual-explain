"""Pyramid figures: what comes first stands on top, and every tier says why it stands where it does."""
from __future__ import annotations

import re
import unittest

from figure_doc import build, check, document
from figure_ir import pyramid_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.model import PyramidFigure, Tier
from ve_components.figures.pyramid import layout_pyramid
from ve_components.figures.scene import MAX_HEIGHT, NARROW_W, WIDE_W, check_scene


def pyramid(count: int, name: str = "層", why: str = "順の理由") -> PyramidFigure:
    return PyramidFigure("上ほど先", tuple(Tier(f"{name}{number}", why) for number in range(count)))


class PyramidContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = pyramid_section()
        change(section["pyramid"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_tiers_become_typed(self):
        body = parsed(pyramid_section()).body
        self.assertEqual((body.axis, body.tiers[1]), ("上ほど先に決める", Tier("何を約束するか", "約束がないと、機能を選べない")))

    def test_every_tier_says_why(self):
        self.refuses("層 'どう見せるか' に why がありません。なぜその順かを20字以内で書いてください", lambda p: p["tiers"][2].pop("why"))
        self.refuses("層 'どう見せるか' の why は20字以内です（21字）", lambda p: p["tiers"][2].update(why="あ" * 21))

    def test_two_tiers_are_refused(self):
        self.refuses("層は3〜4層です（2層）", lambda p: p["tiers"].pop())
        self.refuses("層は3〜4層です（5層）", lambda p: p["tiers"].extend({"name": str(n), "why": "理由"} for n in range(2)))

    def test_the_axis_and_names_are_checked(self):
        self.refuses("axis は空にできません", lambda p: p.pop("axis"))
        self.refuses("axis は8字以内です（9字）", lambda p: p.update(axis="あ" * 9))
        self.refuses("層 'だれに届けるか' が重複しています", lambda p: p["tiers"][1].update(name="だれに届けるか"))
        self.refuses("不正なフィールド 'rank'", lambda p: p["tiers"][0].update(rank=1))


class PyramidLayoutTest(unittest.TestCase):
    def scenes(self, figure: PyramidFigure):
        found = layout_pyramid(figure)
        self.assertIsInstance(found, tuple, found)
        self.assertEqual([check_scene(scene) for scene in found], [[], []])
        self.assertEqual([scene.width for scene in found], [WIDE_W, NARROW_W])
        self.assertLessEqual(found[0].height, MAX_HEIGHT)
        return found

    def test_tiers_widen_downwards_without_gaps_in_the_slope(self):
        for count in (3, 4):
            wide, _ = self.scenes(pyramid(count))
            first, last = wide.boxes[0], wide.boxes[-1]
            self.assertEqual((first.rect.width - 2 * first.slant, last.rect.width), (150, 560))
            corners = [corner for box in wide.boxes
                       for corner in ((box.rect.x0 + box.slant, box.rect.y0), (box.rect.x0, box.rect.y1))]
            (xa, ya), (xb, yb) = corners[0], corners[-1]
            for x, y in corners:
                self.assertAlmostEqual(x, xa + (xb - xa) * (y - ya) / (yb - ya), delta=1)
            self.assertEqual({box.rect.x0 + box.rect.x1 for box in wide.boxes}, {600})

    def test_full_length_names_fit_the_top_tier(self):
        for name in ("十二字まである層の名前", "PostgreSQL "):
            for scene in self.scenes(pyramid(4, name=name, why="二十字ちょうどの理由をここに書いておくこと")):
                self.assertEqual(["".join(box.lines).replace(" ", "") for box in scene.boxes],
                                 [f"{name}{number}".replace(" ", "") for number in range(4)])

    def test_only_the_top_tier_stands_out(self):
        for scene in self.scenes(pyramid(3)):
            self.assertEqual([box.role for box in scene.boxes], ["step", "soft", "soft"])
            self.assertEqual([label.bold for label in scene.labels if label.text == "順の理由"], [True, False, False])

    def test_the_axis_is_drawn(self):
        for scene in self.scenes(pyramid(3)):
            self.assertEqual([label.role for label in scene.labels if label.text == "上ほど先"], ["axis"])

    def test_the_narrow_picture_is_a_pyramid_too(self):
        boxes = self.scenes(pyramid(4))[1].boxes
        self.assertEqual({box.shape for box in boxes}, {"tier"})
        self.assertEqual([box.rect.width for box in boxes], [110, 140, 168, 196])
        self.assertEqual({below.rect.y0 - above.rect.y1 for above, below in zip(boxes, boxes[1:])}, {5})


class PyramidPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(pyramid_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items, ["並び: 上ほど先に決める", "上から1番目 だれに届けるか。理由: 相手が違えば、書くことが全部変わる",
                                 "上から2番目 何を約束するか。理由: 約束がないと、機能を選べない",
                                 "上から3番目 どう見せるか。理由: 中身が決まるまで、試しても捨てる"])


if __name__ == "__main__":
    unittest.main()
