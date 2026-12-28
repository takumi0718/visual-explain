"""Text width estimates and line breaking for figure labels."""
from __future__ import annotations

import unittest

from ve_components.figures.text import text_width, wrap_text


class TextWidthTest(unittest.TestCase):
    def test_wide_characters_take_one_em(self):
        self.assertEqual(text_width("検査", 15), 30)
        self.assertEqual(text_width("ＡＢ", 15), 30)

    def test_latin_classes_are_estimated_on_the_safe_side(self):
        self.assertEqual(text_width("il", 100), 70)
        self.assertEqual(text_width("AB", 100), 150)
        self.assertEqual(text_width("WM", 100), 190)
        self.assertEqual(text_width("ab", 100), 124)

    def test_bold_and_fractions_round_up(self):
        self.assertEqual(text_width("ab", 100, bold=True), 131)
        self.assertEqual(text_width("", 15), 0)


class WrapTest(unittest.TestCase):
    def test_never_breaks_inside_a_latin_word(self):
        self.assertEqual(wrap_text("3条件のAND確認", 80, 15, max_lines=2), ("3条件の", "AND確認"))

    def test_a_word_wider_than_the_box_is_refused(self):
        self.assertIsNone(wrap_text("Authorization", 60, 15, max_lines=2))

    def test_no_line_starts_with_closing_punctuation(self):
        lines = wrap_text("検査に落ちたら、直して戻す。", 105, 15, max_lines=3)
        self.assertGreater(len(lines), 1)
        for line in lines[1:]:
            self.assertNotIn(line[0], "、。，．」』）")

    def test_text_that_needs_too_many_lines_is_refused(self):
        self.assertIsNone(wrap_text("あ" * 20, 90, 15, max_lines=2))

    def test_short_text_stays_on_one_line(self):
        self.assertEqual(wrap_text("IRを書く", 126, 15, max_lines=2), ("IRを書く",))

    def test_spaces_hyphens_and_slashes_are_break_points(self):
        self.assertEqual(wrap_text("read only", 45, 15, max_lines=2), ("read", "only"))
        self.assertEqual(wrap_text("read-only", 50, 15, max_lines=2), ("read-", "only"))
        self.assertEqual(wrap_text("read/only", 50, 15, max_lines=2), ("read/", "only"))

    def test_a_number_stays_with_its_unit(self):
        self.assertEqual(wrap_text("上限は15秒", 60, 15, max_lines=2), ("上限は", "15秒"))

    def test_words_are_kept_whole_when_another_break_fits(self):
        self.assertEqual(wrap_text("設計の確認手順", 80, 15, max_lines=2), ("設計の", "確認手順"))

    def test_a_line_ends_at_a_comma_when_that_needs_no_more_lines(self):
        note = "移行を終えたあとの、一か月あたりの障害件数の平均の見込み"
        self.assertEqual(wrap_text(note, 300, 14, max_lines=2), ("移行を終えたあとの、", "一か月あたりの障害件数の平均の見込み"))
        # Not when the rest would then need another line.
        self.assertEqual(len(wrap_text(note, 220, 14, max_lines=3)), 2)


if __name__ == "__main__":
    unittest.main()
