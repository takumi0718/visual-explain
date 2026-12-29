"""The shared line router: what flows drew before it was shared, and places that stay empty."""
from __future__ import annotations

import json
import random
import unittest
from hashlib import sha256

from figure_doc import TESTS
from test_figure_flow import _with_joins
from ve_components.diagnostics import DiagnosticCollector
from ve_components.figures.flow import layout_flow
from ve_components.figures.render import draw_svg
from ve_components.figures.routing import Board, Wire, connect
from ve_components.figures.scene import label_rect, segment_hits, segments, still
from ve_components.figures.validation import validate_figure_section
from ve_components.grid_layout import Rect

# Taken from the layout as it was released with phase 1; a new value means old flows are drawn differently.
FLOW_SCENES = "40405f9268d8a018dc3d89248c4c30ced5e79e4924bc19826a03eb476e020780"


def drawing(figure) -> str:
    """The pictures without the order of their parts, so only what is drawn counts as a change."""
    scenes = layout_flow(figure)
    return repr(scenes) if isinstance(scenes, list) else "".join(draw_svg(still(scene), "flow", "図") for scene in scenes)


class SharedRouterTest(unittest.TestCase):
    def test_flow_scenes_do_not_change(self):
        raw = json.loads((TESTS / "figure-trial-flows.json").read_text("utf-8"))
        raw += [json.loads((TESTS / f"figure-limit-flow-{size}.json").read_text("utf-8")) for size in ("english", "full", "min")]
        figures = [validate_figure_section(section, "section", DiagnosticCollector(), set()).body for section in raw]
        rng = random.Random(11)
        figures += [_with_joins(rng) for _ in range(500)]
        self.assertEqual(len(figures), 4 + 3 + 500)
        self.assertEqual(sha256("".join(map(drawing, figures)).encode()).hexdigest(), FLOW_SCENES)

    def test_wires_stay_out_of_blocked_places(self):
        rects = {"a": Rect(0, 100, 100, 156), "b": Rect(400, 100, 500, 156)}
        ways = [((100, 128), (400, 128)), ((50, 100), (50, 40), (450, 40), (450, 100)),
                ((50, 156), (50, 220), (450, 220), (450, 156))]
        wire = Wire("a→b", "a", "b", "next", "合格", 1)

        def drawn(*blocked: Rect):
            board = Board(rects, 500, 300, frozenset({("a", "b")}), blocked)
            return connect([wire], board, [], lambda _wire, _placed: iter(ways), "分けてください", "短くしてください")

        (line,), _ = drawn()
        self.assertEqual(line.points, ways[0])
        # One place on the straight way, one where the label of the upper way would stand first.
        blocked = (Rect(240, 118, 260, 138), Rect(230, 20, 270, 30))
        (line,), (label,) = drawn(*blocked)
        self.assertEqual(line.points, ways[1])
        self.assertFalse(any(segment_hits(a, b, rect) for a, b in segments(line.points) for rect in blocked))
        self.assertFalse(any(label_rect(label).overlaps(rect) for rect in blocked))
        self.assertEqual(drawn(Rect(200, 0, 210, 300)), ["線 'a→b' を、ほかの箱や線に重ねずに引けません。分けてください"])


if __name__ == "__main__":
    unittest.main()
