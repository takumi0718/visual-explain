"""Lengths, gaps and changes are computed by the build and said the way a reader would say them."""
from __future__ import annotations

import unittest
from decimal import Decimal

from ve_components.figures.amounts import Gap, change, gap, length, signed


class AmountsTest(unittest.TestCase):
    def test_a_length_keeps_the_ratio_and_never_vanishes(self):
        for value, peak, expected in (("40", "40", 520), ("5", "40", 65), ("0", "40", 0), ("0.001", "40", 2),
                                      ("0", "0", 0), ("0.5", "104", 3)):
            with self.subTest(value=value, peak=peak):
                self.assertEqual(length(Decimal(value), Decimal(peak), 520), expected)

    def test_signed_uses_a_real_minus_and_percent_points(self):
        self.assertEqual(signed(Decimal("3"), "分"), "+3分")
        self.assertEqual(signed(Decimal("-1800.5"), "分"), "−1,800.5分")
        self.assertEqual(signed(Decimal("-4"), "%"), "−4ポイント")
        self.assertEqual(signed(Decimal("4"), "％"), "+4ポイント")

    def test_gap_says_what_a_reader_would_say(self):
        for base, main, unit, expected in (
                ("5", "40", "秒", Gap("8倍", "差 35秒")), ("4", "35", "秒", Gap("8.8倍", "差 31秒")),
                ("900", "10", "KB", Gap("1/90", "差 890KB")), ("100", "140", "件", Gap("+40%", "差 40件")),
                ("100", "70", "件", Gap("−30%", "差 30件")), ("0", "12", "件", Gap("差 12件", "")),
                ("12", "0", "件", Gap("差 12件", "")), ("7.5", "45.3", "%", Gap("差 37.8ポイント", "")),
                ("1000", "1001", "件", Gap("差 1件", "")), ("20", "20", "件", Gap("同じ", ""))):
            with self.subTest(base=base, main=main):
                self.assertEqual(gap(Decimal(base), Decimal(main), unit), expected)

    def test_gap_at_the_borders_of_its_wordings(self):
        for base, main, headline in (("10", "20", "2倍"), ("20", "10", "1/2"), ("1", "9.96", "10倍"), ("1", "1234", "1,234倍"),
                                     ("100", "199", "+99%"), ("100", "51", "−49%"), ("10", "4", "1/2.5"), ("0", "0", "同じ")):
            with self.subTest(base=base, main=main):
                self.assertEqual(gap(Decimal(base), Decimal(main), "件").headline, headline)

    def test_change_keeps_percent_points_apart(self):
        self.assertEqual(change(Decimal("50"), Decimal("40"), "分"), "−10分（−20%）")
        self.assertEqual(change(Decimal("50"), Decimal("40"), "%"), "−10ポイント")
        self.assertEqual(change(Decimal("0"), Decimal("4"), "件"), "+4件")
        self.assertEqual(change(Decimal("4"), Decimal("4"), "件"), "変わらない")
        self.assertEqual(change(Decimal("1000"), Decimal("1001"), "件"), "+1件")


if __name__ == "__main__":
    unittest.main()
