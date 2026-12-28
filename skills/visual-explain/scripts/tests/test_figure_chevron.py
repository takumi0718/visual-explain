"""Chevron figures: steps in one direction, what each hands over, and a loop that arrives."""
from __future__ import annotations

import re
import unittest
from dataclasses import replace

from figure_doc import build, check, document
from figure_ir import chevron_section
from first_screen_ir import assembly, messages
from test_figure_validation import FIRST, parsed
from ve_components.figures.chevron import layout_chevron
from ve_components.figures.model import ChevronFigure, ChevronStep
from ve_components.figures.scene import NARROW_W, WIDE_W, check_scene, label_rect

LOOP = parsed(chevron_section()).body
STRAIGHT = replace(LOOP, loop="")


def steps(count: int, **changes) -> ChevronFigure:
    """``count`` steps as long as the contract allows."""
    made = [replace(ChevronStep(f"step-{i}", "あ" * 12, "あ" * 30, "あ" * 12), **changes) for i in range(1, count + 1)]
    return ChevronFigure((*made[:-1], replace(made[-1], hands_over="")), "あ" * 12)


SIX_FULL = steps(6)


class ChevronContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = chevron_section()
        change(section["chevron"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_steps_become_typed(self):
        self.assertEqual(LOOP.steps[0], ChevronStep("step-1", "名前を待つ", "似た聞き間違いも名前とみなす", "呼ばれた合図"))
        self.assertEqual((len(LOOP.steps), LOOP.steps[4].hands_over, LOOP.loop), (5, "", "続きの声がない"))
        section = chevron_section()
        del section["chevron"]["loop"]
        self.assertEqual(parsed(section).body.loop, "")

    def test_last_step_cannot_hand_over(self):
        self.refuses("最後の段には次がないので、handsOver は書けません", lambda c: c["steps"][-1].update(handsOver="音声"))

    def test_seven_steps_are_refused(self):
        self.refuses("段は2〜6つです（7つ）。短くする", lambda c: c.update(steps=c["steps"][:1] * 7))
        self.refuses("段は2〜6つです（1つ）", lambda c: c.update(steps=c["steps"][-1:]))

    def test_text_limits(self):
        self.refuses("段1の name は12字以内です（13字）", lambda c: c["steps"][0].update(name="あ" * 13))
        self.refuses("段2の handsOver は12字以内です（13字）", lambda c: c["steps"][1].update(handsOver="あ" * 13))
        self.refuses("段1の note は30字以内です（31字）", lambda c: c["steps"][0].update(note="あ" * 31))
        self.refuses("loop は12字以内です（13字）", lambda c: c.update(loop="あ" * 13))
        self.refuses("不正なフィールド 'when'", lambda c: c["steps"][0].update(when="朝"))

    def test_a_loop_is_a_condition_in_words(self):
        for wrong in (True, {"to": "step-1"}, " "):
            self.refuses("loop には、最後の段から最初の段へ戻る条件を書いてください", lambda c: c.update(loop=wrong))


class ChevronLayoutTest(unittest.TestCase):
    def scenes(self, figure: ChevronFigure):
        result = layout_chevron(figure)
        self.assertIsInstance(result, tuple, result)
        self.assertEqual([(s.viewport, s.width) for s in result], [("wide", WIDE_W), ("narrow", NARROW_W)])
        for scene in result:
            self.assertEqual(check_scene(scene), [])
        return result

    def test_the_loop_reaches_both_boxes(self):
        for scene in self.scenes(LOOP):
            (back,) = [line for line in scene.lines if line.relation == "back"]
            self.assertEqual((back.source, back.target), ("step-5", "step-1"))
            self.assertTrue(any("続きの声がない" in label.text for label in scene.labels if label.role == "back"))

    def test_no_loop_leaves_no_room_above(self):
        wide, narrow = self.scenes(STRAIGHT)
        self.assertEqual((wide.boxes[0].rect.y0, wide.lines), (0, ()))
        self.assertEqual((narrow.boxes[0].rect.x0, {line.relation for line in narrow.lines}), (0, {"next"}))

    def test_steps_are_arrows_in_a_row(self):
        wide, narrow = self.scenes(LOOP)
        self.assertEqual([box.shape for box in wide.boxes], ["arrow-first"] + ["arrow"] * 4)
        self.assertEqual({b.rect.x0 - a.rect.x1 for a, b in zip(wide.boxes, wide.boxes[1:])}, {6})
        self.assertEqual({box.shape for box in narrow.boxes}, {"rect"})
        self.assertEqual([(line.source, line.target) for line in narrow.lines if line.relation == "next"],
                         [(f"step-{i}", f"step-{i + 1}") for i in range(1, 5)])

    def test_six_steps_with_full_length_handovers_do_not_touch(self):
        wide, _ = self.scenes(SIX_FULL)
        given = sorted((label_rect(label) for label in wide.labels if label.role == "handover" and "あ" in label.text),
                       key=lambda rect: rect.x0)
        self.assertEqual(len(given), 5)
        for left, right in zip(given, given[1:]):
            self.assertGreaterEqual(right.x0 - left.x1, 8)
        # One of them is too wide for one line, so all of them say it in two.
        self.assertEqual(sum(label.text == "渡す" for label in wide.labels), 5)

    def test_short_handovers_stay_on_one_line(self):
        wide, _ = self.scenes(LOOP)
        self.assertIn("渡す: 呼ばれた合図", [label.text for label in wide.labels])

    def test_every_handover_hangs_from_its_seam(self):
        wide, _ = self.scenes(LOOP)
        for bar, left, right in zip(wide.bars, wide.boxes, wide.boxes[1:]):
            self.assertTrue(left.rect.x1 <= bar.rect.x0 and bar.rect.x1 <= right.rect.x0, bar)
            self.assertGreater(bar.rect.y0, left.rect.y1)

    def test_without_handovers_the_notes_move_up(self):
        plain = replace(STRAIGHT, steps=tuple(replace(step, hands_over="") for step in STRAIGHT.steps))
        self.assertLess(self.scenes(plain)[0].height, self.scenes(STRAIGHT)[0].height)
        self.assertEqual(self.scenes(plain)[0].bars, ())

    def test_every_count_of_steps_is_drawn(self):
        for count in range(2, 7):
            for loop in ("", "あ" * 12):
                with self.subTest(count=count, loop=loop):
                    self.scenes(replace(steps(count), loop=loop))

    def test_a_long_latin_name_is_refused(self):
        found = layout_chevron(steps(6, name="DEPLOYMENTS"))
        self.assertTrue(any("名前「DEPLOYMENTS」が箱に入りません" in m for m in found), found)


class ChevronPageTest(unittest.TestCase):
    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(chevron_section()))
        self.assertEqual(check(html), [])
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(len(items), 5 + 1)
        self.assertEqual(items[0], "1. 名前を待つ: 似た聞き間違いも名前とみなす（次へ渡す: 呼ばれた合図）")
        self.assertEqual(items[4], "5. 読み上げる: 声が聞こえたら一時停止する")
        self.assertEqual(items[5], "読み上げる から 名前を待つ へ戻る（続きの声がない）")


if __name__ == "__main__":
    unittest.main()
