"""Matrix figures: the contract, the highlighted conclusion, and cells that stay apart."""
from __future__ import annotations

import re
import unittest
from dataclasses import replace

from figure_doc import build, check, document
from figure_ir import matrix_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.matrix import layout_matrix
from ve_components.figures.model import MatrixCell, MatrixFigure, MatrixRow
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene, label_rect

COLUMN_HIGHLIGHT = parsed(matrix_section()).body
ROW_HIGHLIGHT = replace(COLUMN_HIGHLIGHT, highlight=("row", 1))


def table(rows: int, columns: int, cell: MatrixCell, highlight=None) -> MatrixFigure:
    return MatrixFigure("操作", tuple(f"列{c}" for c in range(columns)),
                        tuple(MatrixRow(f"行{r}", (cell,) * columns) for r in range(rows)), highlight)


class MatrixContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = matrix_section()
        change(section["matrix"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_cells_become_typed(self):
        self.assertEqual((COLUMN_HIGHLIGHT.row_axis, COLUMN_HIGHLIGHT.highlight), ("操作", ("column", 1)))
        self.assertEqual(COLUMN_HIGHLIGHT.rows[1].cells[0], MatrixCell("毎回聞く", note="覚えない", mark="partial"))
        section = matrix_section()
        section["matrix"].update(highlight={"row": "読むだけ"})
        section["matrix"]["rows"][0]["cells"] = ["そのまま通す", {"level": 3, "text": "速い"}]
        body = parsed(section).body
        self.assertEqual(body.highlight, ("row", 0))
        self.assertEqual(body.rows[0].cells, (MatrixCell("そのまま通す"), MatrixCell("速い", level=3)))

    def test_highlight_is_required(self):
        self.refuses('結論に当たる行か列を highlight に書いてください。どれも同じ重さなら "none" と書いてください',
                     lambda m: m.pop("highlight"))

    def test_highlight_must_name_a_row_or_a_column(self):
        self.refuses("highlight の列 '自動' が columns にありません", lambda m: m.update(highlight={"column": "自動"}))
        self.refuses("highlight の行 'ふだん' が rows にありません", lambda m: m.update(highlight={"row": "ふだん"}))
        for wrong in ("危険を許す", {}, {"row": "読むだけ", "column": "ふだん"}, ["ふだん"]):
            self.refuses("highlight は", lambda m: m.update(highlight=wrong))

    def test_a_row_and_a_column_may_share_a_name(self):
        section = matrix_section()
        section["matrix"]["rows"][0]["name"] = "危険を許す"
        self.assertEqual(parsed(section).body.highlight, ("column", 1))

    def test_duplicate_names_are_refused(self):
        self.refuses("行 '読むだけ' が重複しています", lambda m: m["rows"][1].update(name="読むだけ"))
        self.refuses("列 'ふだん' が重複しています", lambda m: m.update(columns=["ふだん", "ふだん "]))

    def test_a_mark_without_words_is_refused(self):
        self.refuses("行 '読むだけ' のセル1の text は空にできません", lambda m: m["rows"][0]["cells"][0].pop("text"))

    def test_marks_and_levels_are_closed(self):
        def cell(value):
            return lambda m: m["rows"][0]["cells"].__setitem__(0, value)
        self.refuses("mark は yes / partial / no のどれかです", cell({"mark": "○", "text": "通す"}))
        self.refuses("mark か level のどちらか1つ", cell({"text": "通す"}))
        self.refuses("mark か level のどちらか1つ", cell({"mark": "yes", "level": 1, "text": "通す"}))
        self.refuses("不正なフィールド 'tone'", cell({"mark": "yes", "text": "通す", "tone": "good"}))

    def test_level_must_be_1_to_3(self):
        for wrong in (0, 4, True, "2"):
            self.refuses("level は 1 / 2 / 3 のどれかです",
                         lambda m: m["rows"][0]["cells"].__setitem__(0, {"level": wrong, "text": "中"}))

    def test_a_row_with_a_missing_cell_is_refused(self):
        def change(m):
            m["columns"].append("自動")
        self.refuses("行 '読むだけ' のセルが2個です（列は3つ）", change)

    def test_one_column_is_sent_to_points(self):
        def change(m):
            m["columns"].pop()
            m["highlight"] = "none"
            for row in m["rows"]:
                row["cells"].pop()
        self.refuses('kind: "points"', change)

    def test_a_list_cell_is_sent_to_details(self):
        self.refuses("残りは details へ移す", lambda m: m["rows"][0]["cells"].__setitem__(0, ["一つ", "二つ"]))

    def test_limits(self):
        self.refuses("行は2〜7件です（1件）", lambda m: m.update(rows=m["rows"][:1]))
        self.refuses("行は2〜7件です（9件）", lambda m: m.update(rows=m["rows"] * 3))
        self.refuses("列は2〜4つです（5つ）", lambda m: m.update(columns=list("一二三四五")))
        self.refuses("rowAxis は1〜8字で、行が何を表すかを書いてください", lambda m: m.pop("rowAxis"))
        for change, limit in (({"text": "あ" * 13}, 12), ({"note": "あ" * 21}, 20)):
            self.refuses(f"は{limit}字以内です", lambda m: m["rows"][0]["cells"][0].update(change))
        self.refuses("は30字以内です（31字）", lambda m: m["rows"][0]["cells"].__setitem__(0, "あ" * 31))
        self.refuses("1文で書いてください", lambda m: m["rows"][0]["cells"].__setitem__(0, "通す。聞かない。"))


class MatrixLayoutTest(unittest.TestCase):
    def scenes(self, figure: MatrixFigure):
        result = layout_matrix(figure)
        self.assertIsInstance(result, tuple, result)
        self.assertEqual([(s.viewport, s.width) for s in result], [("wide", WIDE_W), ("narrow", NARROW_W)])
        for scene in result:
            self.assertEqual(check_scene(scene), [])
        return result

    def test_highlighted_column_is_one_shade_from_top_to_bottom(self):
        wide, _ = self.scenes(COLUMN_HIGHLIGHT)
        (shade,) = wide.shades
        self.assertEqual((shade.role, shade.rect.y0, shade.rect.y1), ("highlight", 0, wide.height))
        (head,) = wide.boxes
        self.assertEqual((head.label, head.rect.x0, head.rect.x1), ("危険を許す", shade.rect.x0, shade.rect.x1))

    def test_highlighted_row_is_one_shade_from_side_to_side(self):
        wide, _ = self.scenes(ROW_HIGHLIGHT)
        (shade,) = wide.shades
        self.assertEqual((shade.role, shade.rect.x0, shade.rect.x1), ("highlight", 0, WIDE_W))
        (name,) = wide.boxes
        self.assertEqual((name.label, name.rect.y0, name.rect.y1), ("取り消しにくい操作", shade.rect.y0, shade.rect.y1))

    def test_highlight_none_draws_no_shade(self):
        for scene in self.scenes(replace(COLUMN_HIGHLIGHT, highlight=None)):
            self.assertEqual((scene.shades, scene.boxes), ((), ()))

    def test_narrow_highlights_the_same_partner(self):
        _, narrow = self.scenes(COLUMN_HIGHLIGHT)
        self.assertEqual(len(narrow.shades), 3)          # the column once in every row
        self.assertEqual([box.label for box in narrow.boxes], ["危険を許す"] * 3)
        _, narrow = self.scenes(ROW_HIGHLIGHT)
        self.assertEqual((len(narrow.shades), [box.label for box in narrow.boxes]), (1, ["取り消しにくい操作"]))

    def test_the_axis_is_named_at_the_top_left(self):
        for scene in self.scenes(COLUMN_HIGHLIGHT):
            axis = next(label for label in scene.labels if label.text == "操作")
            self.assertEqual(axis.x, 0)
            self.assertEqual(axis.y, min(label.y for label in scene.labels))

    def test_seven_rows_of_short_cells_fit_in_520px(self):
        wide, _ = self.scenes(table(7, 4, MatrixCell("毎回聞く", note="覚えない", mark="partial")))
        self.assertLessEqual(wide.height, 520)

    def test_seven_rows_of_long_cells_are_refused_with_advice(self):
        found = layout_matrix(table(7, 4, MatrixCell("あ" * 30)))
        self.assertTrue(any("図の高さが" in m and "図を分ける" in m for m in found), found)

    def test_four_columns_of_30_characters_wrap_and_stay_apart(self):
        wide, _ = self.scenes(table(5, 4, MatrixCell("話の途中でも強制的に区切ると、あとで聞き返す手間が増えていく"), ("column", 3)))
        cells = [label for label in wide.labels if label.role == "note"]
        self.assertEqual(len(cells), 5 * 4 * 3)
        columns = sorted({label.x for label in cells})
        for label in cells:
            following = next((x for x in columns if x > label.x), WIDE_W)
            self.assertLessEqual(label_rect(label).x1, following - 12)

    def test_full_length_names_and_notes_fit(self):
        full = MatrixCell("あ" * 12, note="あ" * 20, mark="partial")
        for highlight in (("column", 0), ("row", 0)):
            figure = table(4, 4, full, highlight)
            self.scenes(replace(figure, columns=tuple("あ" * 11 + str(i) for i in range(4)),
                                rows=tuple(replace(row, name="あ" * 11 + str(i)) for i, row in enumerate(figure.rows))))

    def test_level_fills_as_many_bars_as_it_says(self):
        for scene in self.scenes(table(2, 2, MatrixCell("少し", level=2))):
            self.assertEqual([bar.role for bar in scene.bars[:3]], ["level-on", "level-on", "level-off"])
            self.assertEqual([bar.rect.height for bar in scene.bars[:3]], [8, 14, 20])
            self.assertEqual(len({bar.rect.y1 for bar in scene.bars[:3]}), 1)
            self.assertEqual(len(scene.bars), 12)

    def test_a_word_wider_than_its_cell_is_refused(self):
        found = layout_matrix(table(2, 4, MatrixCell("CONFIGURATION_DIRECTORY_PATH")))
        self.assertTrue(any("に入りません。短くするか、言い換えてください" in m for m in found), found)


class MatrixPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        section = matrix_section()
        section["matrix"]["rows"][0]["cells"] = [{"level": 3, "text": "速い"}, "そのまま通す"]
        html = build(document(section))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(len(items), 1 + 6)
        self.assertIn("結論の列: 危険を許す", items[0])
        for item in ("取り消しにくい操作 / ふだん: 毎回聞く（一部・覚えない）", "取り消しにくい操作 / 危険を許す: 通す（可）",
                     "本人だけの操作 / ふだん: 必ず断る（不可）", "読むだけ / ふだん: 速い（大）", "読むだけ / 危険を許す: そのまま通す"):
            self.assertIn(item, items)
        self.assertEqual(html.count('data-ve-asset="figure-v3-2.css"'), 1)

    def test_the_same_cell_in_two_rows_is_not_a_repeated_sentence(self):
        section = matrix_section()
        for row in section["matrix"]["rows"]:
            row["cells"][0] = "外の窓口が文字に直して返す"
        self.assertEqual(messages(assembly(FIRST, section)), [])
        section["details"] = [{"heading": "補足", "body": "<p>外の窓口が文字に直して返す。</p>"}]
        self.assertTrue(any("同じ文が2回" in m for m in messages(assembly(FIRST, section))))


if __name__ == "__main__":
    unittest.main()
