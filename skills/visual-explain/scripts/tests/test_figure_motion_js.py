"""The arithmetic behind the motion of figures, run with node alone."""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

NODE = shutil.which("node")
DRIVER = Path(__file__).resolve().parent / "runtime" / "figure_motion_driver.js"


def call(name: str, *args):
    done = subprocess.run([NODE, str(DRIVER)], input=json.dumps([[name, *args]]).encode("utf-8"),
                          capture_output=True, timeout=30)
    assert done.returncode == 0, done.stderr.decode("utf-8")
    return json.loads(done.stdout)[0]


@unittest.skipUnless(NODE, "node が無い環境ではスキップ（完了ゲートでは非スキップ実行が必須）")
class FigureMotionTest(unittest.TestCase):
    def test_a_line_is_named_as_the_build_names_it(self):
        self.assertEqual(call("lineId", "write", "build"), "write→build")

    def test_a_way_becomes_its_lines_and_keeps_repeats(self):
        self.assertEqual(call("wayLines", ["a", "b", "a", "b", "c"]), ["a→b", "b→a", "a→b", "b→c"])

    def test_a_line_with_a_stem_becomes_one_path_up_to_the_arrow_tip(self):
        stem, own = [[0, 10], [20, 10]], [[20, 10], [20, 50], [40, 50]]
        self.assertEqual(call("joinPoints", [stem, own], [50, 50]), [[0, 10], [20, 10], [20, 50], [40, 50], [50, 50]])

    def test_a_line_without_an_arrow_ends_where_it_is_drawn(self):
        self.assertEqual(call("joinPoints", [[[0, 0], [10, 0]]], None), [[0, 0], [10, 0]])

    def test_the_mark_hops_through_a_box_between_two_lines(self):
        self.assertEqual(call("routeSegments", [[[0, 0], [10, 0], [10, 5]], [[30, 5], [40, 5]]]), [
            {"from": [0, 0], "to": [10, 0], "travel": True},
            {"from": [10, 0], "to": [10, 5], "travel": True},
            {"from": [10, 5], "to": [30, 5], "travel": False},
            {"from": [30, 5], "to": [40, 5], "travel": True},
        ])

    def test_no_line_means_no_travel(self):
        self.assertEqual(call("routeSegments", []), [])

    def test_a_long_figure_does_not_take_longer_than_a_few_seconds(self):
        self.assertEqual(call("stepDelay", 5), 420)
        self.assertEqual(call("stepDelay", 45), 100)

    def test_the_frame_keeps_the_part_in_the_middle(self):
        self.assertEqual(call("scrollLeftFor", 500, 1, 400, 1080), 300)
        self.assertEqual(call("scrollLeftFor", 500, 0.5, 100, 540), 200)

    def test_the_frame_stops_at_both_ends(self):
        self.assertEqual(call("scrollLeftFor", 10, 1, 400, 1080), 0)
        self.assertEqual(call("scrollLeftFor", 1070, 1, 400, 1080), 680)
        self.assertEqual(call("scrollLeftFor", 200, 1, 400, 300), 0)

    def test_the_numbered_list_shares_the_screen_of_the_overview(self):
        kinds = ["first-screen", "figure", "overview-nav", "narrative", "ask", "closing", "decision-panel"]
        self.assertEqual(call("slideGroups", kinds), [[0], [1, 2], [3], [4], [5], [6]])

    def test_a_list_with_nothing_before_it_still_gets_a_screen(self):
        self.assertEqual(call("slideGroups", ["overview-nav", "points"]), [[0], [1]])

    def test_a_figure_fills_the_screen_but_stays_near_its_size(self):
        # Limited in turn by the frame, by the height left, by 1.5 times and by 0.8 times.
        self.assertEqual(call("showWidth", 1200, 900, 1080, 392), 1200)
        self.assertEqual(call("showWidth", 1200, 400, 1080, 432), 1000)
        self.assertEqual(call("showWidth", 1200, 900, 432, 200), 648)
        self.assertEqual(call("showWidth", 1200, 100, 1080, 520), 864)

    def test_presenting_starts_at_the_section_being_read(self):
        tops = [60, 300, 900, 1500]
        self.assertEqual(call("slideAt", tops, 720, 0, False), 0)
        self.assertEqual(call("slideAt", [-840, -600, 0, 600], 720, 900, False), 2)
        self.assertEqual(call("slideAt", [-700, -460, 280, 740], 720, 760, False), 2)
        self.assertEqual(call("slideAt", [-1000, -760, -160, 440], 720, 1060, True), 3)


if __name__ == "__main__":
    unittest.main()
