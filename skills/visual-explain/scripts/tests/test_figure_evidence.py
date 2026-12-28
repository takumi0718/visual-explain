"""Evidence map layout: every branch reaches its evidence and every bar starts at zero."""
from __future__ import annotations

import unittest
from dataclasses import replace
from decimal import Decimal

from ve_components.figures.evidence import layout_evidence
from ve_components.figures.model import Evidence, EvidenceFigure, Graph
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene


def graph(kind: str, low, high, *, unit: str = "件", names: tuple[str, ...] = ("前", "後")) -> Graph:
    return Graph(kind, unit, () if kind == "range" else names, (Decimal(str(low)), Decimal(str(high))))


def piece(number: int, made: Graph | None, **changes) -> Evidence:
    return replace(Evidence(id=f"evidence-{number}", supports=f"費用が増える{number}", note="運用費が前年より増えた",
                            certainty="confirmed", source="社内の月次集計", graph=made), **changes)


FOUR = EvidenceFigure("今四半期で開始", (
    piece(1, graph("change", 100, 118, unit="%", names=("前年", "今年"))),
    piece(2, graph("range", 3, 4, unit="ヶ月"), certainty="inferred"),
    piece(3, graph("compare", 12, 8), certainty="unverified"),
    piece(4, None),
))
CHANGE_18 = EvidenceFigure("今四半期で開始", FOUR.evidence[:1])
COMPARE_0_TO_0 = EvidenceFigure("変えない", (piece(1, graph("compare", 0, 0)),))


class EvidenceLayoutTest(unittest.TestCase):
    def scenes(self, figure: EvidenceFigure):
        result = layout_evidence(figure)
        self.assertIsInstance(result, tuple, result)
        self.assertEqual([(s.viewport, s.width) for s in result], [("wide", WIDE_W), ("narrow", NARROW_W)])
        for scene in result:
            self.assertEqual(check_scene(scene), [])
        return result

    def texts(self, scene) -> list[str]:
        return [label.text for label in scene.labels]

    def test_every_branch_reaches_its_evidence(self):
        for scene in self.scenes(FOUR):                      # four rows, all three graph kinds, one without a graph
            self.assertEqual({line.target for line in scene.lines},
                             {box.id for box in scene.boxes if box.role == "support"})
            self.assertEqual({(line.source, line.relation, line.arrow) for line in scene.lines},
                             {("conclusion", "support", False)})
            self.assertEqual([line.certainty for line in scene.lines],
                             ["confirmed", "inferred", "unverified", "confirmed"])

    def test_only_the_last_step_of_a_branch_carries_its_certainty(self):
        for scene in self.scenes(FOUR):
            for line in scene.lines:
                self.assertEqual(line.stem, len(line.points) - 1)

    def test_bars_start_at_zero_and_keep_the_ratio(self):
        wide, _ = self.scenes(CHANGE_18)                     # 100 vs 118
        base, current = wide.bars
        self.assertEqual(base.rect.x0, current.rect.x0)
        self.assertEqual((base.rect.width, current.rect.width), (237, 280))
        self.assertEqual((base.role, current.role), ("base", "current"))

    def test_zero_values_draw_zero_length_bars(self):
        wide, _ = self.scenes(COMPARE_0_TO_0)
        self.assertEqual([bar.rect.width for bar in wide.bars], [0, 0])
        self.assertIn("0→0", self.texts(wide))

    def test_change_down_to_zero_and_beyond_double(self):
        for percent, widths, text in ((-100, (280, 0), "-100"), (150, (112, 280), "+150"), (0, (280, 280), "0")):
            figure = EvidenceFigure("結論", (piece(1, graph("change", 100, 100 + percent, unit="%")),))
            wide, _ = self.scenes(figure)
            self.assertEqual(tuple(bar.rect.width for bar in wide.bars), widths)
            self.assertIn(text, self.texts(wide))

    def test_range_is_solid_to_low_and_open_to_high(self):
        wide, _ = self.scenes(EvidenceFigure("結論", (piece(1, graph("range", 3, 4, unit="ヶ月")),)))
        solid, open_part = wide.bars
        self.assertEqual((solid.role, solid.rect.width), ("current", 210))
        self.assertEqual((open_part.role, open_part.rect.x0, open_part.rect.width), ("range", solid.rect.x1, 70))
        self.assertLessEqual({"3〜4", "ヶ月", "0", "3", "4"}, set(self.texts(wide)))

    def test_range_edges_that_meet_stay_readable(self):
        for low, high in ((0, 0), (0, 5), (5, 5), ("4.9", 5), ("0.1", 5)):
            with self.subTest(low=low, high=high):
                self.scenes(EvidenceFigure("結論", (piece(1, graph("range", low, high)),)))

    def test_row_without_numbers_has_no_graph(self):
        wide, _ = self.scenes(EvidenceFigure("結論", (piece(1, None),)))
        self.assertEqual(wide.bars, ())
        note = next(label for label in wide.labels if label.role == "note")
        self.assertEqual(note.x, 486)

    def test_certainty_is_written_beside_the_source(self):
        wide, _ = self.scenes(FOUR)
        self.assertLessEqual({"確認済み・社内の月次集計", "推論・社内の月次集計", "未確認・社内の月次集計"},
                             set(self.texts(wide)))

    def test_number_too_wide_is_refused(self):
        result = layout_evidence(EvidenceFigure("結論", (piece(1, graph("compare", 1234567, 7654321, unit="円")),)))
        self.assertIsInstance(result, list)
        self.assertTrue(any("数値の見出しが広すぎます" in m for m in result), result)

    def test_long_latin_name_is_refused(self):
        result = layout_evidence(EvidenceFigure("結論", (piece(1, None, supports="DEPLOYMENTSX"),)))
        self.assertIsInstance(result, list)
        self.assertTrue(any("「DEPLOYMENTSX」" in m for m in result), result)

    def test_longest_allowed_text_fits(self):
        full = piece(1, graph("compare", 12, 8, names=("改修の前の月", "改修の後の月")), supports="あ" * 12,
                     note="あ" * 30, source="あ" * 24)
        wide, _ = self.scenes(EvidenceFigure("あ" * 12, tuple(replace(full, id=f"evidence-{i}") for i in range(4))))
        self.assertLessEqual(wide.height, 520)


if __name__ == "__main__":
    unittest.main()
