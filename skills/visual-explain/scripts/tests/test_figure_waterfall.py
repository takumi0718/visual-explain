"""Waterfall figures: steps that add up, the biggest one with its reason, and the ones that pull the other way."""
from __future__ import annotations

import re
import unittest
from decimal import Decimal

from figure_doc import build, check, document
from figure_ir import waterfall_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.model import Amount, Change, WaterfallFigure
from ve_components.figures.scene import MAX_HEIGHT, NARROW_W, WIDE_W, check_scene
from ve_components.figures.waterfall import layout_waterfall

REASON = "同じ記録を三つの場所で書き直していたため、ここが重かった"


def waterfall(start: object, *deltas: object, unit: str = "分", names: list[str] | None = None) -> WaterfallFigure:
    start, changes = Decimal(str(start)), [Decimal(str(delta)) for delta in deltas]
    biggest = max(range(len(changes)), key=lambda at: abs(changes[at]))
    names = names or ["始め", *(f"増減{number}" for number in range(len(changes))), "終わり"]
    return WaterfallFigure(unit, Amount(names[0], start),
                           tuple(Change(name, delta, REASON if at == biggest else "")
                                 for at, (name, delta) in enumerate(zip(names[1:], changes))),
                           Amount(names[-1], start + sum(changes)))


FALLING = waterfall(40, -6, -18, -5, 3)
RISING = waterfall(10, 4, 22, 3, 6)
UP_THEN_DOWN = waterfall(20, 30, -10, 25, -35)
BIGGEST_FIRST = waterfall(10, 60, 5, 5, 5, 5)
BIGGEST_LAST = waterfall(90, -5, -5, -5, -5, -60)
SMALL_STEPS = waterfall(100, -1, -2, -1, -1, 1)
PICTURES = (FALLING, RISING, UP_THEN_DOWN, BIGGEST_FIRST, BIGGEST_LAST, SMALL_STEPS)


class WaterfallContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = waterfall_section()
        change(section["waterfall"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_steps_become_typed(self):
        body = parsed(waterfall_section()).body
        self.assertEqual((body.unit, body.start, body.end), ("分", Amount("いまの時間", Decimal(50)), Amount("見込み", Decimal(21))))
        self.assertEqual(body.steps[1], Change("転記をやめる", Decimal(-20), "同じ表を二つの部署が作っていたため"))

    def test_steps_must_add_up_to_the_end(self):
        self.refuses("増減を足すと 21分 ですが、end は 22分 です。数値を確かめてください", lambda w: w["end"].update(value=22))

    def test_a_total_below_zero_is_refused(self):
        def sink(w):
            w["steps"][0]["delta"], w["end"]["value"] = -60, 0
        self.refuses("増減 '待ちをなくす' のあとで −10分 になり、0を下回ります。数値を確かめてください", sink)

    def test_a_step_moves_the_total(self):
        for delta in (0, "-8", True, None):
            self.refuses("増減 '待ちをなくす' の delta は0以外の数値である必要があります（増えるなら正、減るなら負）",
                         lambda w: w["steps"][0].update(delta=delta))
        self.refuses("増減 '待ちをなくす' の delta の桁が多すぎます", lambda w: w["steps"][0].update(delta=-(10 ** 20)))

    def test_the_biggest_step_needs_the_reason(self):
        advice = "いちばん大きい増減は '転記をやめる'（−20分）です。その理由を、この増減の reason に書いてください"
        self.refuses(advice, lambda w: w["steps"][1].pop("reason"))

        def elsewhere(w):
            w["steps"][0]["reason"] = w["steps"][1].pop("reason")
        self.refuses(advice, elsewhere)
        self.refuses("reason は、いちばん大きい増減の1つだけに書いてください。増減 '待ちをなくす' の reason は消すか、details へ移してください",
                     lambda w: w["steps"][0].update(reason="列が長かったため"))

    def test_equal_biggest_steps_choose_one_reason(self):
        def tie(w):
            w["steps"][0]["delta"], w["end"]["value"] = 20, 49
        section = waterfall_section()
        tie(section["waterfall"])
        self.assertEqual(messages(assembly(FIRST, section)), [])
        self.refuses("いちばん大きい増減は '待ちをなくす'・'転記をやめる'（どれも20分）です。その理由を、どれか1つの reason に書いてください",
                     lambda w: (tie(w), w["steps"][1].pop("reason")))
        self.refuses("reason は、いちばん大きい増減の1つだけに書いてください",
                     lambda w: (tie(w), w["steps"][0].update(reason="列が長かったため")))

    def test_counts_names_and_length(self):
        self.refuses("増減は2〜5件です（1件）", lambda w: w.update(steps=w["steps"][1:2]))
        self.refuses("'いまの時間' が重複しています", lambda w: w["end"].update(name="いまの時間"))
        self.refuses("reason は30字以内です（31字）", lambda w: w["steps"][1].update(reason="あ" * 31))
        self.refuses("start は name と value を持つオブジェクトである必要があります", lambda w: w.update(start=40))
        self.refuses("不正なフィールド 'total'", lambda w: w["steps"][0].update(total=42))


class WaterfallLayoutTest(unittest.TestCase):
    def scenes(self, figure: WaterfallFigure):
        found = layout_waterfall(figure)
        self.assertIsInstance(found, tuple, found)
        self.assertEqual([check_scene(scene) for scene in found], [[], []])
        self.assertEqual([scene.width for scene in found], [WIDE_W, NARROW_W])
        self.assertLessEqual(found[0].height, MAX_HEIGHT)
        return found

    def roles(self, figure: WaterfallFigure) -> list[str]:
        return [bar.role for bar in self.scenes(figure)[0].bars if bar.role not in ("joint", "floor")]

    def test_the_reason_finds_a_free_place(self):
        for figure in PICTURES:
            for scene in self.scenes(figure):
                self.assertIn(REASON, "".join(label.text for label in scene.labels))

    def test_a_reason_without_room_beside_its_bar_stands_right_above_it(self):
        wide, _ = self.scenes(BIGGEST_FIRST)
        caption = next(label for label in wide.labels if label.text == "いちばん効いた")
        reason = next(label for label in wide.labels if label.text.startswith("同じ記録"))
        self.assertLess(caption.y - reason.y, 60)

    def test_every_bar_starts_where_the_last_one_ended(self):
        for figure in PICTURES:
            wide, _ = self.scenes(figure)
            joints = [bar.rect for bar in wide.bars if bar.role == "joint"]
            bars = [bar.rect for bar in wide.bars if bar.role not in ("joint", "floor")]
            self.assertEqual(len(joints), len(bars) - 1)
            for joint, left, right in zip(joints, bars, bars[1:]):
                self.assertEqual((joint.x0, joint.x1), (left.x1, right.x0))
                self.assertTrue({joint.y0} & {left.y0, left.y1} and {joint.y0} & {right.y0, right.y1}, (joint, left, right))

    def test_the_narrow_picture_is_the_wide_one_turned(self):
        for figure in PICTURES:
            wide, narrow = self.scenes(figure)
            joints = [bar.rect for bar in narrow.bars if bar.role == "joint"]
            bars = [bar for bar in narrow.bars if bar.role not in ("joint", "floor")]
            self.assertEqual([bar.role for bar in bars], self.roles(figure))
            for joint, above, below in zip(joints, bars, bars[1:]):
                self.assertEqual((joint.y0, joint.y1), (above.rect.y1, below.rect.y0))
                self.assertTrue(joint.x0 in (above.rect.x0, above.rect.x1) and joint.x0 in (below.rect.x0, below.rect.x1))

    def test_bars_follow_the_scale(self):
        wide, _ = self.scenes(waterfall(40, -10, -20))
        self.assertEqual([(bar.rect.y0, bar.rect.y1) for bar in wide.bars if bar.role not in ("joint", "floor")],
                         [(70, 354), (70, 141), (141, 283), (283, 354)])

    def test_a_step_against_the_total_is_marked(self):
        self.assertEqual(self.roles(FALLING), ["current", "step", "step-key", "step", "against", "current"])

    def test_growth_in_a_growing_total_is_not_marked_against(self):
        self.assertEqual(self.roles(RISING), ["current", "step", "step-key", "step", "step", "current"])

    def test_nothing_is_against_when_the_total_stays(self):
        self.assertEqual(self.roles(waterfall(20, -5, 5)), ["current", "step-key", "step", "current"])

    def test_the_biggest_step_is_named(self):
        for figure, caption, role in ((FALLING, "いちばん効いた", "key"), (UP_THEN_DOWN, "いちばん大きい逆向き", "bad")):
            for scene in self.scenes(figure):
                self.assertEqual([label.role for label in scene.labels if label.text.startswith(caption)], [role])

    def test_a_total_of_zero_has_no_bar(self):
        wide, _ = self.scenes(waterfall(10, -4, -6))
        self.assertIn("0", [label.text for label in wide.labels])
        self.assertEqual(self.roles(waterfall(10, -4, -6)), ["current", "step", "step-key"])
        self.assertEqual(self.roles(waterfall(0, 4, 6)), ["step", "step-key", "current"])

    def test_every_order_of_sizes_is_drawn(self):
        sizes = (2, 9, 30, 55)
        for start in (0, 3, 60, 100):
            for a in sizes:
                for b in sizes:
                    for c in sizes:
                        for signs in ((1, 1, 1), (-1, -1, -1), (1, -1, 1), (-1, 1, -1), (1, 1, -1)):
                            deltas = [sign * size for sign, size in zip(signs, (a, b, c))]
                            totals = [start + sum(deltas[:n]) for n in range(4)]
                            if min(totals) >= 0:
                                with self.subTest(start=start, deltas=deltas):
                                    self.scenes(waterfall(start, *deltas))


class WaterfallPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(waterfall_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items, ["いまの時間: 50分", "待ちをなくす: −8分で 42分",
                                 "転記をやめる（いちばん効いた）: −20分で 22分。理由: 同じ表を二つの部署が作っていたため",
                                 "並べて進める: −5分で 17分", "確認を足す: +4分で 21分", "見込み: 21分"])


if __name__ == "__main__":
    unittest.main()
