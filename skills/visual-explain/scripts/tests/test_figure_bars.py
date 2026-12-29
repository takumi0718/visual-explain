"""Bars figures: amounts from one zero line, and the gap between the two that carry the conclusion."""
from __future__ import annotations

import re
import unittest
from decimal import Decimal

from figure_doc import build, check, document
from figure_ir import bars_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.amounts import length
from ve_components.figures.bars import layout_bars
from ve_components.figures.model import Amount, BarsFigure
from ve_components.figures.scene import MAX_HEIGHT, NARROW_W, WIDE_W, check_scene, label_rect


def bars(*values: object, unit: str = "秒", compare: tuple[int, int] | None = None, names: list[str] | None = None) -> BarsFigure:
    names = names or [f"{number}回" for number in range(len(values))]
    return BarsFigure(unit, tuple(Amount(name, Decimal(str(value))) for name, value in zip(names, values)), compare)


SEVEN = bars(5, 8, 14, 18, 21, 23, 40, compare=(0, 6))


class BarsContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = bars_section()
        change(section["bars"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_bars_become_typed(self):
        body = parsed(bars_section()).body
        self.assertEqual((body.unit, body.items[3], body.compare), ("秒", Amount("3回以上", Decimal(40)), (0, 3)))
        section = bars_section()
        section["bars"]["compare"] = "none"
        self.assertIsNone(parsed(section).body.compare)

    def test_compare_is_required_and_names_two_rows(self):
        needed = ('結論に関わる2本を compare に書いてください（base が比べる相手、main が主役）。'
                  '差を示す必要がなければ "none" と書いてください')
        self.refuses(needed, lambda b: b.pop("compare"))
        for wrong in ("0回", ["0回", "1回"], {"base": "0回"}, {}):
            self.refuses(needed, lambda b: b.update(compare=wrong))
        self.refuses("compare の main '4回' が items にありません", lambda b: b.update(compare={"base": "0回", "main": "4回"}))
        self.refuses("compare の base と main が同じ '0回' です", lambda b: b.update(compare={"base": "0回", "main": "0回"}))
        self.refuses("不正なフィールド 'ratio'", lambda b: b["compare"].update(ratio=8))

    def test_a_float_or_a_negative_value_is_refused(self):
        for wrong in (1.5, -3, "5", True, None):
            self.refuses("棒 '0回' の value は0以上の数値である必要があります", lambda b: b["items"][0].update(value=wrong))

    def test_a_number_nobody_can_read_is_refused(self):
        for wrong in (Decimal("1E+400"), Decimal("0.0000001"), 10 ** 15):
            self.refuses("棒 '0回' の value の桁が多すぎます", lambda b: b["items"][0].update(value=wrong))

    def test_names_and_counts(self):
        self.refuses("棒 '0回' が重複しています", lambda b: b["items"][1].update(name="0回"))
        self.refuses("棒は2〜10本です（1本）", lambda b: b.update(items=b["items"][:1], compare="none"))
        self.refuses("棒は2〜10本です（11本）", lambda b: b.update(
            items=[{"name": f"{n}回", "value": n} for n in range(11)], compare="none"))
        self.refuses("unit は6字以内です（7字）", lambda b: b.update(unit="あいうえおかき"))
        self.refuses("unit は空にできません", lambda b: b.pop("unit"))


class BarsLayoutTest(unittest.TestCase):
    def scenes(self, figure: BarsFigure):
        found = layout_bars(figure)
        self.assertIsInstance(found, tuple, found)
        self.assertEqual([check_scene(scene) for scene in found], [[], []])
        self.assertEqual([scene.width for scene in found], [WIDE_W, NARROW_W])
        return found

    def test_the_gap_joins_exactly_the_two_rows(self):
        wide, _ = self.scenes(SEVEN)
        (upright,) = [bar.rect for bar in wide.bars if bar.role == "gap" and bar.rect.height > 2]
        self.assertEqual((upright.y0, upright.y1, upright.x0), (26, 6 * 52 + 27, 900))
        arms = [bar.rect for bar in wide.bars if bar.role == "gap" and bar.rect.height == 2]
        self.assertEqual([arm.cy for arm in arms], [26, 6 * 52 + 26])
        numbers = [label_rect(label).x1 for label in wide.labels if label.role == "value"]
        self.assertEqual([arm.x0 for arm in arms], [numbers[0] + 14, numbers[6] + 14])
        self.assertTrue(all(arm.x1 == upright.x1 for arm in arms))
        words = {label.text: label for label in wide.labels}
        self.assertEqual((words["8倍"].x, words["8倍"].font, words["差 35秒"].font), (920, 30, 14))

    def test_bars_keep_the_ratio_from_zero(self):
        wide, narrow = self.scenes(SEVEN)
        drawn = [bar for bar in wide.bars if bar.role != "gap"]
        self.assertEqual({bar.rect.x0 for bar in drawn}, {230})
        self.assertEqual([bar.rect.width for bar in drawn], [65, 104, 182, 234, 273, 299, 520])
        self.assertEqual([bar.role for bar in drawn], ["pair", *["base"] * 5, "current"])
        longest = narrow.bars[-1].rect.width
        self.assertGreater(longest, 200)
        self.assertEqual({bar.rect.x0 for bar in narrow.bars}, {narrow.bars[0].rect.x0})
        self.assertEqual([bar.rect.width for bar in narrow.bars], [length(Decimal(v), Decimal(40), longest) for v in (5, 8, 14, 18, 21, 23, 40)])

    def test_order_of_the_two_does_not_matter_to_the_line(self):
        (_, main_first), (_, base_first) = (self.scenes(bars(40, 14, 5, compare=pair)) for pair in ((2, 0), (0, 2)))
        for scene, text in ((main_first, "0回は、2回と比べて 8倍（差 35秒）"), (base_first, "2回は、0回と比べて 1/8（差 35秒）")):
            self.assertIn(text, [label.text for label in scene.labels if label.role == "key"])

    def test_without_a_pair_no_gap_is_drawn(self):
        for scene in self.scenes(bars(5, 8, 13)):
            self.assertEqual({bar.role for bar in scene.bars}, {"base"})
            self.assertFalse([label for label in scene.labels if label.role == "key"])

    def test_ten_rows_fit_in_520px(self):
        wide, _ = self.scenes(bars(*range(1, 11), compare=(8, 9)))
        self.assertEqual(wide.height, MAX_HEIGHT)

    def test_zero_and_tiny_amounts(self):
        wide, _ = self.scenes(bars(0, "0.01", 40, compare=(0, 2)))
        self.assertEqual([bar.rect.width for bar in wide.bars if bar.role != "gap"], [2, 520])
        self.assertIn("差 40秒", [label.text for label in wide.labels])
        self.scenes(bars(0, 0, compare=(0, 1)))

    def test_a_long_gap_in_words_moves_the_line_instead_of_leaving_the_picture(self):
        wide, _ = self.scenes(bars("7.5", 20, "45.3", unit="%", compare=(0, 2)))
        words = next(label for label in wide.labels if label.role == "key")
        self.assertEqual(words.text, "差 37.8ポイント")
        self.assertLessEqual(label_rect(words).x1, WIDE_W)

    def test_a_wide_number_never_reaches_the_gap_line(self):
        for unit in ("件", "ヶ月あたり"):
            figure = bars(1234567890, 1234567880, 5, unit=unit, compare=(0, 2))
            wide, _ = self.scenes(figure)
            upright = max((bar.rect for bar in wide.bars if bar.role == "gap"), key=lambda rect: rect.height)
            for label in wide.labels:
                if label.role == "value":
                    self.assertLessEqual(label_rect(label).x1, upright.x0 - 20)

    def test_narrow_rows_place_their_numbers_alike(self):
        _, narrow = self.scenes(bars(1234567, 5, unit="件・週あたり", names=["名前が十二字もある窓口一", "窓口"]))
        numbers = [label.y for label in narrow.labels if label.role == "value"]
        self.assertEqual({number - bar.rect.cy for number, bar in zip(numbers, narrow.bars)}, {6})

    def test_a_number_that_cannot_fit_is_refused_with_advice(self):
        found = layout_bars(bars("1" * 25, 5, compare=(0, 1)))
        self.assertTrue(any("桁を減らすか、単位を短くするか、大きい単位に変えてください" in message for message in found), found)


class BarsPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(bars_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items, ["0回: 5秒", "1回: 14秒", "2回: 22秒", "3回以上: 40秒", "0回と3回以上の差: 8倍（差 35秒）"])
        self.assertEqual(html.count('data-ve-asset="figure-v3-3.css"'), 1)


if __name__ == "__main__":
    unittest.main()
