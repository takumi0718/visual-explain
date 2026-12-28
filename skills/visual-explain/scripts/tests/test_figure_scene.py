"""Geometry checks shared by every figure drawn from a scene."""
from __future__ import annotations

import unittest
from dataclasses import replace

from ve_components.figures.scene import (
    WIDE_W, Bar, Box, Label, Line, Scene, check_scene, label_rect, segment_hits,
)
from ve_components.grid_layout import Rect


def box(box_id: str, x: int, y: int = 100, w: int = 126, h: int = 56, **changes) -> Box:
    return replace(Box(id=box_id, rect=Rect(x, y, x + w, y + h), role="step", label="検査する",
                       lines=("検査する",), font=15), **changes)


A, B = box("a", 100), box("b", 400)
E1 = Line(id="e1", source="a", target="b", relation="next", points=((226, 128), (400, 128)))


def label(text: str, x: int, y: int, **changes) -> Label:
    return replace(Label(text=text, x=x, y=y, anchor="start", font=13, role="edge"), **changes)


def scene(**changes) -> Scene:
    return replace(Scene(viewport="wide", width=WIDE_W, height=400, boxes=(A, B), lines=(E1,), labels=()), **changes)


class CheckSceneTest(unittest.TestCase):
    def assert_message(self, part: str, **changes) -> None:
        messages = check_scene(scene(**changes))
        self.assertTrue(any(part in message for message in messages), messages)

    def test_clean_scene_has_no_message(self):
        self.assertEqual(check_scene(scene(labels=(label("合格", 280, 118),))), [])

    def test_line_must_touch_both_boxes(self):
        self.assert_message("線 'e1' の始点が箱 'a' の縁に届いていません",
                            lines=(replace(E1, points=((230, 128), (400, 128))),))
        self.assert_message("線 'e1' の終点が箱 'b' の縁に届いていません",
                            lines=(replace(E1, points=((226, 128), (396, 128))),))

    def test_line_must_not_run_inside_its_box(self):
        self.assert_message("線 'e1' の始点が箱 'a' の縁に届いていません",
                            lines=(replace(E1, points=((200, 128), (400, 128))),))
        # Starts on the left edge but runs through its own box.
        self.assert_message("線 'e1' の始点が箱 'a' の縁に届いていません",
                            lines=(replace(E1, points=((100, 128), (400, 128))),))

    def test_line_must_not_come_back_through_its_own_box(self):
        points = ((226, 128), (300, 128), (300, 200), (150, 200), (150, 90), (463, 90), (463, 100))
        self.assert_message("線 'e1' が箱 'a' を横切っています", lines=(replace(E1, points=points),))

    def test_line_must_not_cross_another_box(self):
        self.assert_message("線 'e1' が箱 'c' を横切っています", boxes=(A, B, box("c", 250, w=100)))

    def test_diagonal_line_is_refused(self):
        self.assert_message("線 'e1' が直角に曲がっていません",
                            lines=(replace(E1, points=((226, 120), (400, 128))),))

    def test_line_to_an_unknown_box_is_refused(self):
        self.assert_message("線 'e1' の参照先の箱がありません: 'z'", lines=(replace(E1, target="z"),))

    def test_unnamed_relation_is_refused(self):
        self.assert_message("線 'e1' の関係", lines=(replace(E1, relation="link"),))

    def test_last_segment_must_hold_the_arrowhead(self):
        points = ((226, 128), (392, 128), (392, 140), (400, 140))
        self.assert_message("矢じりを描く長さ", lines=(replace(E1, points=points),))
        self.assertEqual(check_scene(scene(lines=(replace(E1, points=points, arrow=False),))), [])

    def test_joined_lines_must_not_show_an_unwritten_way(self):
        # a>b and a>d share the start, c>d and a>d share the end: c>b can be read too.
        c, d = box("c", 100, 250), box("d", 400, 250)
        lines = (E1, Line("e2", "c", "d", "next", ((226, 278), (400, 278))),
                 Line("e3", "a", "d", "next", ((226, 128), (310, 128), (310, 278), (400, 278))))
        self.assert_message("書いていない 'c' → 'b' の道に見えます", boxes=(A, B, c, d), lines=lines)
        apart = replace(lines[2], points=((226, 128), (310, 128), (310, 262), (400, 262)))
        self.assertEqual(check_scene(scene(boxes=(A, B, c, d), lines=(*lines[:2], apart))), [])

    def test_boxes_must_not_overlap(self):
        self.assert_message("箱 'a' と 'b' が重なっています", boxes=(A, box("b", 200)), lines=())

    def test_labels_must_not_overlap_labels_boxes_or_lines(self):
        self.assert_message("文字「不合格」が文字「合格」と重なっています",
                            labels=(label("合格", 280, 118), label("不合格", 290, 114)))
        self.assert_message("文字「合格」が箱 'b' と重なっています", labels=(label("合格", 390, 160),))
        self.assert_message("文字「合格」が線 'e1' と重なっています", labels=(label("合格", 280, 130),))

    def test_labels_must_not_overlap_bars(self):
        self.assert_message("文字「合格」が棒と重なっています",
                            labels=(label("合格", 280, 300),), bars=(Bar(Rect(270, 290, 320, 310), "base"),))

    def test_text_must_fit_its_box(self):
        self.assert_message("文字が箱 'a' に収まりません", boxes=(replace(A, lines=("検査の結果を確認する",)), B))
        self.assert_message("文字が箱 'a' に収まりません", boxes=(replace(A, lines=("一", "二", "三")), B))

    def test_everything_stays_inside_the_canvas(self):
        self.assert_message("図の外にはみ出しています", labels=(label("合格", 1070, 118),))
        self.assert_message("図の外にはみ出しています", boxes=(A, box("b", 1000)), lines=())

    def test_wide_scene_is_at_most_520px_high(self):
        self.assert_message("図の高さが521pxあります（上限520px）", height=521)
        self.assertEqual(check_scene(scene(viewport="narrow", height=521)), [])

    def test_unrelated_lines_must_not_share_a_path(self):
        c, d = box("c", 100, 300), box("d", 400, 300)
        e2 = Line(id="e2", source="c", target="d", relation="next",
                  points=((226, 328), (300, 328), (300, 128), (350, 128), (350, 328), (400, 328)))
        self.assert_message("線 'e1' と 'e2' が重なって1本に見えます", boxes=(A, B, c, d), lines=(E1, e2))

    def test_forward_lines_may_share_their_stem_and_their_arrival(self):
        c, d = box("c", 100, 300), box("d", 400, 300)
        split = Line(id="e2", source="a", target="d", relation="branch",
                     points=((226, 128), (310, 128), (310, 328), (400, 328)))
        merge = Line(id="e3", source="c", target="b", relation="next",
                     points=((226, 328), (290, 328), (290, 128), (400, 128)))
        self.assertEqual(check_scene(scene(boxes=(A, B, c, d), lines=(E1, split))), [])
        self.assertEqual(check_scene(scene(boxes=(A, B, c, d), lines=(E1, merge))), [])

    def test_back_lines_never_share_a_path(self):
        c = box("c", 700)
        first = Line(id="b1", source="b", target="a", relation="back",
                     points=((463, 100), (463, 60), (163, 60), (163, 100)))
        second = Line(id="b2", source="c", target="a", relation="back",
                      points=((763, 100), (763, 60), (163, 60), (163, 100)))
        self.assert_message("線 'b1' と 'b2' が重なって1本に見えます",
                            boxes=(A, B, c), lines=(first, second))


class GeometryTest(unittest.TestCase):
    def test_segment_hits_counts_touching_from_the_side(self):
        rect = Rect(0, 0, 10, 10)
        self.assertTrue(segment_hits((-5, 5), (15, 5), rect))
        self.assertTrue(segment_hits((-5, 10), (15, 10), rect))
        self.assertFalse(segment_hits((-5, 5), (0, 5), rect))
        self.assertFalse(segment_hits((-5, 11), (15, 11), rect))

    def test_label_rect_follows_the_anchor(self):
        self.assertEqual(label_rect(label("合格", 100, 50, anchor="start")).x0, 100)
        self.assertEqual(label_rect(label("合格", 100, 50, anchor="end")).x1, 100)
        middle = label_rect(label("合格", 100, 50, anchor="middle"))
        self.assertEqual((middle.x0, middle.x1), (87, 113))


if __name__ == "__main__":
    unittest.main()
