"""Kpi figures: every number stands next to its target or its last value, and says which way is good."""
from __future__ import annotations

import re
import unittest
from decimal import Decimal

from figure_doc import build, check, document
from figure_ir import kpi_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.kpi import layout_kpi, verdict
from ve_components.figures.model import KpiFigure, Measure
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene, label_rect


def measure(value: object, reference: object, kind: str = "target", better: str = "up", unit: str = "件", name: str = "件数") -> Measure:
    return Measure(name, Decimal(str(value)), unit, Decimal(str(reference)), kind, better)


class KpiContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = kpi_section()
        change(section["kpi"]["items"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_items_become_typed(self):
        items = parsed(kpi_section()).body.items
        self.assertEqual(items[0], Measure("試験の合格率", Decimal(94), "%", Decimal(90), "target", "up"))
        self.assertEqual((items[2].kind, items[2].reference, items[2].better), ("previous", Decimal(12), "down"))

    def test_target_and_previous_together_are_refused(self):
        self.refuses("指標 '試験の合格率' に target と previous の両方があります。比べる相手をどちらか1つにしてください",
                     lambda items: items[0].update(previous=80))

    def test_a_measure_without_reference_is_sent_to_points(self):
        self.refuses('目標（target）か前回（previous）の値を書いてください。比べる相手がなければ kind: "points" で value に数値を書けます',
                     lambda items: items[0].pop("target"))

    def test_the_good_direction_is_required(self):
        for wrong in (None, "high", True):
            self.refuses("better には up（大きいほどよい）か down（小さいほどよい）を書いてください",
                         lambda items: items[0].update(better=wrong))

    def test_numbers_names_and_counts(self):
        self.refuses("指標 '試験の合格率' の value は0以上の数値である必要があります", lambda items: items[0].update(value=-1))
        self.refuses("指標 '試験の合格率' の target は0以上の数値である必要があります", lambda items: items[0].update(target="90"))
        self.refuses("指標 '試験の合格率' が重複しています", lambda items: items[1].update(name="試験の合格率"))
        self.refuses("指標は1〜4個です（5個）", lambda items: items.extend([{**items[0], "name": "四"}, {**items[0], "name": "五"}]))
        self.refuses("指標は1〜4個です（0個）", lambda items: items.clear())
        self.refuses("不正なフィールド 'note'", lambda items: items[0].update(note="よい"))


class VerdictTest(unittest.TestCase):
    def test_verdict_words(self):
        for item, expected in (
                (measure(94, 90, unit="%"), ("✓ 目標に届いた（+4ポイント）", True)),
                (measure(90, 90, unit="%"), ("✓ 目標ちょうど", True)),
                (measure(84, 90, unit="%"), ("△ 目標まであと 6ポイント", False)),
                (measure("3.8", 3, better="down", unit="秒"), ("△ 目標まであと 0.8秒", False)),
                (measure("2.5", 3, better="down", unit="秒"), ("✓ 目標に届いた（−0.5秒）", True)),
                (measure(15, 12, "previous"), ("▲ 3件増えた（よい方へ）", True)),
                (measure(15, 12, "previous", "down"), ("▲ 3件増えた（悪い方へ）", False)),
                (measure(4, 12, "previous", unit="回"), ("▼ 8回減った（悪い方へ）", False)),
                (measure(12, 12, "previous", "down"), ("前回と同じ", True))):
            with self.subTest(expected=expected[0]):
                self.assertEqual(verdict(item), expected)

    def test_less_time_is_good_news(self):
        self.assertEqual(verdict(measure(4, 12, "previous", "down", "秒")), ("▼ 8秒減った（よい方へ）", True))
        for scene in layout_kpi(KpiFigure((measure(4, 12, "previous", "down", "秒"),))):
            self.assertEqual([label.role for label in scene.labels if "減った" in label.text], ["good"])


class KpiLayoutTest(unittest.TestCase):
    def scenes(self, *items: Measure):
        found = layout_kpi(KpiFigure(items))
        self.assertIsInstance(found, tuple, found)
        self.assertEqual([check_scene(scene) for scene in found], [[], []])
        self.assertEqual([scene.width for scene in found], [WIDE_W, NARROW_W])
        return found

    def test_columns_share_the_width_with_a_rule_between(self):
        wide, narrow = self.scenes(*parsed(kpi_section()).body.items)
        self.assertEqual(wide.height, 196)
        self.assertEqual([(rule.x0, rule.width) for rule in wide.bands], [(360, 1), (720, 1)])
        self.assertEqual([rule.height for rule in narrow.bands], [1, 1])
        self.assertEqual([label.x for label in wide.labels if label.role == "cell"], [0, 384, 744])

    def test_every_line_of_a_column_starts_at_its_left_edge(self):
        for scene in self.scenes(measure("99.95", 90, "previous", unit="%")):
            self.assertEqual({(label.x, label.anchor) for label in scene.labels}, {(0, "start")})

    def test_four_columns_hold_a_number_of_six_digits(self):
        for count, font in ((3, 48), (4, 40)):
            wide, narrow = self.scenes(*(measure(279031, 300000, unit="人", name=f"指標{n}") for n in range(count)))
            self.assertEqual({label.font for label in wide.labels if label.role == "value"}, {font})
            self.assertEqual({label.font for label in narrow.labels if label.role == "value"}, {48})

    def test_a_percentage_has_a_ground_up_to_100(self):
        wide, _ = self.scenes(measure(50, 25, unit="%"))
        ground, current, mark = [bar.rect for bar in wide.bars]
        self.assertEqual([bar.role for bar in wide.bars], ["base", "current", "mark"])
        self.assertEqual(current.width * 2, ground.width)
        self.assertEqual((mark.width, mark.height), (3, 28))
        self.assertLessEqual(abs(mark.cx - ground.width // 4), 1)

    def test_a_percentage_over_100_has_no_ground(self):
        for value, target in ((120, 100), (90, 110)):
            wide, _ = self.scenes(measure(value, target, unit="%"))
            self.assertEqual([bar.role for bar in wide.bars], ["current", "mark"])

    def test_the_target_label_stays_inside_the_column(self):
        for value, target in ((50, 0), (50, 100), (0, 100), (0, 0)):
            for count in (1, 4):
                items = [measure(value, target, unit="%", name=f"指標{n}") for n in range(count)]
                wide, _ = self.scenes(*items)
                pitch = WIDE_W // count
                for number, label in enumerate(label for label in wide.labels if label.text.startswith("目標 ")):
                    rect = label_rect(label)
                    self.assertGreaterEqual(rect.x0, number * pitch)
                    self.assertLessEqual(rect.x1, (number + 1) * pitch - 24)

    def test_the_last_value_is_drawn_under_the_current_one(self):
        wide, _ = self.scenes(measure(4, 12, "previous"))
        current, last = wide.bars
        self.assertEqual((current.role, last.role, current.rect.width * 3), ("current", "base", last.rect.width))
        self.assertLess(current.rect.y1, last.rect.y0)
        self.assertIn("前回 12件", [label.text for label in wide.labels])

    def test_four_measures_with_long_numbers_stay_in_their_columns(self):
        long = [measure(12345678, 12000000, "previous", unit="件・週あたり", name=f"十二字の名前がある指標{n}") for n in range(4)]
        found = layout_kpi(KpiFigure(tuple(long)))
        self.assertIsInstance(found, list)
        self.assertTrue(all("桁を減らすか、単位を短くするか、大きい単位に変えてください" in message for message in found), found)
        wide, _ = self.scenes(*(measure("1234", "1200.5", "previous", "down", "件/週", item.name) for item in long))
        for label in wide.labels:
            rect = label_rect(label)
            self.assertEqual(rect.x0 // 270, (rect.x1 + 23) // 270, label.text)


class KpiPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(kpi_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(items, ["試験の合格率: 94%（目標 90%）。目標に届いた（+4ポイント）", "返事が始まるまで: 5秒（目標 4秒）。目標まであと 1秒",
                                 "作り直しの回数: 4回（前回 12回）。8回減った（よい方へ）"])


if __name__ == "__main__":
    unittest.main()
