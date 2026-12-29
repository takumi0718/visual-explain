"""Slope figures: two moments, how much each amount changed, and labels that never sit on a dot."""
from __future__ import annotations

import re
import unittest
from dataclasses import replace
from decimal import Decimal

from figure_doc import build, check, document
from figure_ir import slope_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.model import SlopeFigure, SlopeItem
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene, label_rect
from ve_components.figures.slope import layout_slope, spread


def slope(*pairs: tuple[object, object], unit: str = "秒", highlight: int | None = None, names: list[str] | None = None) -> SlopeFigure:
    names = names or [f"項目{number}" for number in range(len(pairs))]
    return SlopeFigure("前", "後", unit, tuple(SlopeItem(name, Decimal(str(a)), Decimal(str(b)))
                                             for name, (a, b) in zip(names, pairs)), highlight)


FIVE_CLOSE = slope(*((value, value) for value in ("10", "10.1", "10.2", "10.3", "10.4")))


class SlopeContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = slope_section()
        change(section["slope"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_items_become_typed(self):
        body = parsed(slope_section()).body
        self.assertEqual((body.before_name, body.after_name, body.unit, body.highlight), ("改良の前", "改良の後", "秒", 0))
        self.assertEqual(body.items[1], SlopeItem("ふつうの回答", Decimal(15), Decimal(14)))
        section = slope_section()
        section["slope"]["highlight"] = "none"
        self.assertIsNone(parsed(section).body.highlight)

    def test_highlight_is_required_and_known(self):
        self.refuses('結論に当たる項目を highlight に書いてください。どれも同じ重さなら "none" と書いてください',
                     lambda s: s.pop("highlight"))
        self.refuses("highlight の項目 '速い回答' が items にありません", lambda s: s.update(highlight="速い回答"))
        self.refuses("highlight の項目 '['none']' が items にありません", lambda s: s.update(highlight=["none"]))

    def test_moments_numbers_and_counts(self):
        self.refuses("from は空にできません", lambda s: s.pop("from"))
        self.refuses("to は12字以内です（13字）", lambda s: s.update(to="あ" * 13))
        self.refuses("from と to が同じ '改良の前' です", lambda s: s.update(to="改良の前"))
        self.refuses("項目 '最初の一語' の to は0以上の数値である必要があります", lambda s: s["items"][2].update(to=-1))
        self.refuses("項目は1〜5件です（6件）", lambda s: s.update(items=[{"name": str(n), "from": 1, "to": 2} for n in range(6)]))
        self.refuses("不正なフィールド 'change'", lambda s: s["items"][0].update(change="-20%"))


class SpreadTest(unittest.TestCase):
    def test_places_far_enough_apart_stay(self):
        self.assertEqual(spread([66, 100, 300], 30, 40, 316), [66, 100, 300])

    def test_close_places_move_both_ways_and_keep_their_order(self):
        self.assertEqual(spread([200, 200, 200], 30, 40, 316), [170, 200, 230])
        self.assertEqual(spread([66, 67, 68, 69, 70], 30, 40, 316), [40, 70, 100, 130, 160])
        self.assertEqual(spread([304, 304], 30, 40, 316), [286, 316])


class SlopeLayoutTest(unittest.TestCase):
    def scenes(self, figure: SlopeFigure):
        found = layout_slope(figure)
        self.assertIsInstance(found, tuple, found)
        self.assertEqual([check_scene(scene) for scene in found], [[], []])
        self.assertEqual([scene.width for scene in found], [WIDE_W, NARROW_W])
        return found

    def test_places_follow_the_scale_from_zero(self):
        wide, _ = self.scenes(slope((50, 40), (0, 25), highlight=0))
        self.assertEqual([(trend.start, trend.end, trend.key) for trend in wide.trends],
                         [((330, 66), (720, 114), True), ((330, 304), (720, 185), False)])
        self.assertEqual({label.text: label.role for label in wide.labels if "（" in label.text or "+" in label.text},
                         {"−10秒（−20%）": "key", "+25秒": "source"})

    def test_labels_of_nearly_equal_values_stay_apart_and_in_order(self):
        wide, _ = self.scenes(FIVE_CLOSE)
        for side in (lambda label: label.x < 330, lambda label: label.x > 720):
            numbers = sorted((label for label in wide.labels if label.role == "value" and side(label)), key=lambda label: label.y)
            self.assertEqual([label.text for label in numbers], ["10.4", "10.3", "10.2", "10.1", "10"])
            self.assertTrue(all(below.y - above.y >= 30 for above, below in zip(numbers, numbers[1:])))

    def test_a_moved_label_is_led_back_to_its_dot(self):
        wide, _ = self.scenes(FIVE_CLOSE)
        rects = [bar.rect for bar in wide.bars if bar.role == "leader"]
        upright = [rect for rect in rects if rect.width == 1 and rect.height > 1]
        self.assertGreater(len(upright), 4)
        for number, one in enumerate(upright):
            for other in upright[number + 1:]:
                self.assertFalse(one.x0 == other.x0 and one.y0 < other.y1 - 1 and other.y0 < one.y1 - 1, (one, other))
        numbers = {label.text: label.y - 7 for label in wide.labels if label.role == "value" and label.x < 330}
        led = {name: any(rect.x1 == trend.start[0] - trend.dot_r and rect.y0 == trend.start[1] for rect in rects)
               for name, trend in zip(("10", "10.1", "10.2", "10.3", "10.4"), wide.trends)}
        moved = {name: abs(numbers[name] - trend.start[1]) > 2 for name, trend in zip(led, wide.trends)}
        self.assertEqual(led, moved)
        self.assertEqual(sum(moved.values()), 4)
        still, _ = self.scenes(slope((50, 40), (20, 10)))
        self.assertFalse(still.bars)

    def test_no_label_touches_a_dot_or_a_trend(self):
        for figure in (slope((50, 5), (5, 50), (25, 25), highlight=1), slope((9, 9), (9, 0), (0, 9)),
                       slope((40, 40), (40, 39), (39, 40), (1, 1), (0, 1), highlight=2),
                       slope(("1234.5", "1200"), ("0.1", "1234.5"), highlight=0)):
            self.scenes(figure)

    def test_equal_values_fan_out_in_the_order_of_the_other_side(self):
        wide, _ = self.scenes(slope((20, 5), (20, 30)))
        names = sorted((label for label in wide.labels if label.text.startswith("項目")), key=lambda label: label.y)
        self.assertEqual([label.text for label in names], ["項目1", "項目0"])

    def test_same_values_say_unchanged(self):
        for scene in self.scenes(slope((5, 5), (3, 4))):
            self.assertIn("変わらない", [label.text for label in scene.labels])

    def test_all_zero_is_drawn_flat(self):
        wide, narrow = self.scenes(slope((0, 0), (0, 0)))
        self.assertEqual({y for trend in wide.trends for _x, y in (trend.start, trend.end)}, {304})
        self.assertFalse(narrow.bars)

    def test_long_names_and_units_move_the_axes_and_stay_clean(self):
        names = [f"十二字の名前がある項目{n}" for n in range(5)]
        figure = slope(*((9800 - n, 1200 + n) for n in range(5)), unit="件・週あたり", names=names, highlight=4)
        wide, _ = self.scenes(replace(figure, before_name="あ" * 12, after_name="い" * 12))
        self.assertGreater(wide.trends[0].start[0], 330)
        self.assertLess(wide.trends[0].end[0], 720)
        self.assertLessEqual(max(label_rect(label).x1 for label in wide.labels), WIDE_W)

    def test_numbers_without_room_for_the_lines_are_refused_with_advice(self):
        found = layout_slope(slope((123456789012, 0), unit="件・週あたり", names=["十二字の名前がある項目一"]))
        self.assertTrue(any("桁を減らすか、単位を短くするか、大きい単位に変えてください" in message for message in found), found)

    def test_the_narrow_picture_explains_its_two_bars(self):
        _, narrow = self.scenes(slope((50, 40), (20, 10), highlight=0))
        self.assertEqual([bar.role for bar in narrow.bars], ["base", "current", "base", "pair"])
        self.assertEqual(narrow.labels[-1].text, "薄い棒: 前／濃い棒: 後")

    def test_a_long_explanation_breaks_between_its_two_parts(self):
        _, narrow = self.scenes(replace(slope((50, 40)), before_name="あ" * 12, after_name="い" * 12))
        self.assertEqual([label.text for label in narrow.labels[-2:]], ["薄い棒: " + "あ" * 12, "濃い棒: " + "い" * 12])


class SlopePageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(slope_section()))
        self.assertEqual(check(html), [])
        self.assertEqual(html.count('data-ve-trend="true" data-ve-key="true"'), 1)
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items, ["遅い1割の回答（結論の項目）: 改良の前 50秒 → 改良の後 40秒。−10秒（−20%）",
                                 "ふつうの回答: 改良の前 15秒 → 改良の後 14秒。−1秒（−7%）",
                                 "最初の一語: 改良の前 6秒 → 改良の後 5秒。−1秒（−17%）"])


if __name__ == "__main__":
    unittest.main()
