"""Stairs figures: levels that rise, where we stand now, and what it takes to reach the next one."""
from __future__ import annotations

import re
import unittest

from figure_doc import build, check, document
from figure_ir import stairs_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.model import Stair, StairsFigure
from ve_components.figures.scene import MAX_HEIGHT, NARROW_W, WIDE_W, check_scene
from ve_components.figures.stairs import layout_stairs


def stairs(count: int, now: int | None = None, *, name: str = "段", to_next: str = "条件を満たす") -> StairsFigure:
    return StairsFigure(tuple(Stair(f"{name}{number}", to_next if number < count - 1 else "") for number in range(count)), now)


class StairsContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = stairs_section()
        change(section["stairs"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_steps_become_typed(self):
        body = parsed(stairs_section()).body
        self.assertEqual((body.now, body.steps[0], body.steps[-1]),
                         (1, Stair("各自で書く", "書き方の見本を1つ選ぶ"), Stair("数で見直す", "")))
        section = stairs_section()
        section["stairs"]["now"] = "none"
        self.assertIsNone(parsed(section).body.now)

    def test_conditions_are_required_below_the_top(self):
        self.refuses("段 '各自で書く' に toNext がありません。次の段へ上がる条件を20字以内で書いてください", lambda s: s["steps"][0].pop("toNext"))
        self.refuses("段 '各自で書く' の toNext は20字以内です（21字）", lambda s: s["steps"][0].update(toNext="あ" * 21))
        self.refuses("いちばん高い段 '数で見直す' に toNext は書けません。上の段があるなら steps に足してください",
                     lambda s: s["steps"][-1].update(toNext="さらに上へ"))

    def test_now_is_required_and_known(self):
        self.refuses('いまいる段を now に書いてください。当てはまる段がなければ "none" と書いてください', lambda s: s.pop("now"))
        self.refuses("now の段 '頂上' が steps にありません", lambda s: s.update(now="頂上"))

    def test_counts_and_names(self):
        self.refuses("段は3〜5段です（2段）", lambda s: s.update(steps=s["steps"][2:], now="none"))
        self.refuses("段 '各自で書く' が重複しています", lambda s: s["steps"][1].update(name="各自で書く"))
        self.refuses("不正なフィールド 'level'", lambda s: s["steps"][1].update(level=2))


class StairsLayoutTest(unittest.TestCase):
    def scenes(self, figure: StairsFigure):
        found = layout_stairs(figure)
        self.assertIsInstance(found, tuple, found)
        self.assertEqual([check_scene(scene) for scene in found], [[], []])
        self.assertEqual([scene.width for scene in found], [WIDE_W, NARROW_W])
        self.assertLessEqual(found[0].height, MAX_HEIGHT)
        return found

    def test_each_step_is_higher_than_the_last(self):
        for count in (3, 4, 5):
            wide, _ = self.scenes(stairs(count, 1))
            tops = [box.rect.y0 for box in wide.boxes]
            self.assertEqual([low - high for low, high in zip(tops, tops[1:])], [66] * (count - 1))
            self.assertEqual({box.rect.y1 for box in wide.boxes}, {wide.height})
            self.assertEqual([climb.tip for climb in wide.climbs], [top + 10 for top in tops[1:]])

    def test_five_steps_with_full_conditions_stay_apart(self):
        for word in ("条件をすべて満たしたと二人で確かめること", "全員が同じ手順で三週間つづけて使えること", "main を2人が approve"):
            self.assertLessEqual(len(word), 20)
            self.scenes(stairs(5, 2, name="十二字ちょうどの段の名", to_next=word))

    def test_roles_tell_what_is_reached(self):
        for scene in self.scenes(stairs(4, 1)):
            self.assertEqual({box.id: box.role for box in scene.boxes},
                             {"step1": "reached", "step2": "now", "step3": "ahead", "step4": "ahead"})
            self.assertEqual([box.id for box in scene.boxes if box.caption == "いまここ"], ["step2"])
        for scene in self.scenes(stairs(3)):
            self.assertEqual({box.role for box in scene.boxes}, {"reached"})

    def test_only_the_next_climb_stands_out(self):
        for now, keys in ((None, 0), (0, 1), (2, 1), (3, 0)):
            for scene in self.scenes(stairs(4, now)):
                self.assertEqual(sum(climb.key for climb in scene.climbs), keys)
                self.assertEqual(sum(label.role == "key" for label in scene.labels), keys)

    def test_the_narrow_picture_keeps_the_top_on_top(self):
        _, narrow = self.scenes(stairs(5, 0))
        self.assertEqual([box.id for box in sorted(narrow.boxes, key=lambda box: box.rect.y0)],
                         ["step5", "step4", "step3", "step2", "step1"])
        self.assertEqual([box.rect.width for box in sorted(narrow.boxes, key=lambda box: box.rect.y0)],
                         [270, 292, 314, 336, 358])


class StairsPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(stairs_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items, ["1段目 各自で書く。次の段へ上がる条件: 書き方の見本を1つ選ぶ",
                                 "2段目 型を決める（いまここ）。次の段へ上がる条件: 型から外れたら出せなくする",
                                 "3段目 必ず型に通す。次の段へ上がる条件: 直しの回数を数え始める", "4段目 数で見直す"])


if __name__ == "__main__":
    unittest.main()
