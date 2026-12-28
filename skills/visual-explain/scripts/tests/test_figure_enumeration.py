"""Enumeration layout: one row per item, numbers aligned, and no empty number column."""
from __future__ import annotations

import unittest
from dataclasses import replace

from ve_components.figures.enumeration import layout_enumeration
from ve_components.figures.model import EnumerationFigure, EnumItem
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene


def item(number: int, **changes) -> EnumItem:
    return replace(EnumItem(id=f"item-{number}", name=f"上限{number}", note="話の途中でも強制的に区切る", value="15", unit="秒",
                            attention=False), **changes)


def figure(*items: EnumItem) -> EnumerationFigure:
    return EnumerationFigure(tuple(items))


class EnumerationLayoutTest(unittest.TestCase):
    def scenes(self, made: EnumerationFigure):
        result = layout_enumeration(made)
        self.assertIsInstance(result, tuple, result)
        self.assertEqual([(s.viewport, s.width) for s in result], [("wide", WIDE_W), ("narrow", NARROW_W)])
        for scene in result:
            self.assertEqual(check_scene(scene), [])
            self.assertEqual((scene.lines, scene.bars), ((), ()))
        return result

    def test_six_items_fit_in_520px(self):
        full = item(1, name="あ" * 12, note="あ" * 30, value="0.25")
        wide, _ = self.scenes(figure(*(replace(full, id=f"item-{i}") for i in range(6))))
        self.assertLessEqual(wide.height, 520)

    def test_numbers_share_one_right_edge(self):
        wide, _ = self.scenes(figure(item(1, value="0.25"), item(2, value="6")))
        units = [label for label in wide.labels if label.role == "unit"]
        self.assertEqual(len({label.x for label in units}), 1)

    def test_items_without_values_close_the_gap(self):
        wide, _ = self.scenes(figure(item(1, value="", unit=""), item(2, value="", unit="")))
        self.assertEqual({label.x for label in wide.labels if label.role == "note"}, {238})
        mixed, _ = self.scenes(figure(item(1), item(2, value="", unit="")))
        self.assertEqual({label.x for label in mixed.labels if label.role == "note"}, {388})

    def test_attention_marks_only_the_named_item(self):
        for scene in self.scenes(figure(item(1), item(2, attention=True), item(3))):
            self.assertEqual([box.role for box in scene.boxes], ["item", "attention", "item"])

    def test_value_without_unit(self):
        wide, _ = self.scenes(figure(item(1, value="3割", unit=""), item(2)))
        self.assertIn("3割", [label.text for label in wide.labels])

    def test_long_latin_name_is_refused(self):
        result = layout_enumeration(figure(item(1, name="WWWWWWWWWWWW"), item(2)))
        self.assertIsInstance(result, list)
        self.assertTrue(any("「WWWWWWWWWWWW」" in m for m in result), result)

    def test_number_too_wide_is_refused(self):
        result = layout_enumeration(figure(item(1, value="1,234,567,890"), item(2)))
        self.assertIsInstance(result, list)
        self.assertTrue(any("数値の見出しが広すぎます" in m for m in result), result)

    def test_narrow_scenes_fit_358px(self):
        long = item(1, name="あ" * 12, note="あ" * 30, value="0.25", unit="秒")
        _, narrow = self.scenes(figure(long, replace(long, id="item-2", value="", unit="")))
        self.assertEqual(narrow.width, 358)


if __name__ == "__main__":
    unittest.main()
