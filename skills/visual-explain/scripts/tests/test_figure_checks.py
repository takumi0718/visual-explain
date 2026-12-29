"""The finished HTML is re-read on its own: one broken spot anywhere in a figure is refused."""
from __future__ import annotations

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from figure_doc import SKILL, TESTS, build, check, document, mixed
from figure_ir import flow_section
from ve_components.figures.checks import check_figures
from ve_components.figures.render import draw_svg
from ve_components.figures.scene import Bar, Box, Climb, Disc, Label, Line, Scene, Trend, check_scene
from ve_components.grid_layout import Rect


def parts_scene() -> Scene:
    """One of every part that phase 2 adds: arrow boxes, a split line, a key line, shades and a number."""
    boxes = (Box("a", Rect(0, 100, 210, 164), "step", "始める", ("始める",), 16, shape="arrow-first"),
             Box("b", Rect(216, 100, 426, 164), "step", "続ける", ("続ける",), 16, shape="arrow"),
             Box("c", Rect(600, 100, 800, 164), "soft", "分かれる", ("分かれる",), 16))
    lines = (Line("b→a", "b", "a", "back", ((321, 100), (321, 60), (105, 60), (105, 100))),
             Line("b→c", "b", "c", "split", ((426, 132), (600, 132)), arrow=False, key=True))
    return Scene("wide", 1080, 200, boxes, lines, (Label("合格", 450, 124, "start", 13, "edge"),),
                 shades=(Bar(Rect(440, 90, 1000, 190), "region"),), discs=(Disc(1, 600, 100),))


def parts_page(scene: Scene) -> str:
    svg = draw_svg(scene, "sec-x", "部品")
    return ('<section data-ve-section-kind="figure" data-ve-component="flow" data-ve-instance="sec-x">'
            '<h2>部品 <span class="certainty confirmed">確認済み</span></h2>'
            f'<figure data-ve-figure="flow">{svg}</figure></section>')


class NewPartsTest(unittest.TestCase):
    def messages(self, markup: str) -> list[str]:
        return [d.message for d in check_figures(markup, motion=False)]

    def test_every_new_part_is_drawn_and_read_back(self):
        scene = parts_scene()
        self.assertEqual(check_scene(scene), [])
        page = parts_page(scene)
        self.assertEqual(self.messages(page), [])
        # The notch and the point are 20px deep; the first arrow has no notch.
        self.assertIn('<polygon class="ve-fig-box" points="0,100 190,100 210,132 190,164 0,164"></polygon>', page)
        self.assertIn('<polygon class="ve-fig-box" points="216,100 406,100 426,132 406,164 216,164 236,132"></polygon>', page)
        self.assertIn('data-ve-relation="split" data-ve-key="true"', page)
        self.assertIn('<g data-ve-disc="1"><circle class="ve-fig-disc" cx="600" cy="100" r="11"></circle>', page)
        self.assertIn('class="ve-fig-shade-region"', page)

    def test_a_moved_arrow_box_is_refused(self):
        page = parts_page(parts_scene())
        moved = page.replace('points="216,100 406,100 426,132', 'points="216,104 406,104 426,132')
        self.assertNotEqual(moved, page)
        self.assertIn("線 'b→a' の端が箱 'b' に届いていません", self.messages(moved))

    def test_a_missing_split_line_end_is_refused(self):
        page = parts_page(parts_scene())
        self.assertIn("線 'b→c' の端が箱 'c' に届いていません", self.messages(page.replace("426,132 600,132", "426,132 590,132")))

    def test_an_unknown_circle_attribute_is_refused(self):
        page = parts_page(parts_scene())
        for old, new in (('r="11"', 'r="11" style="fill:red"'), ('r="11"', 'r="11.5"'), ('data-ve-key="true"', 'data-ve-key="yes"')):
            with self.subTest(new=new):
                self.assertTrue(any("許可されていない" in m for m in self.messages(page.replace(old, new))))


class TrendAndTierTest(unittest.TestCase):
    def page(self) -> str:
        tier = Box("t", Rect(700, 20, 1000, 80), "soft", "層", ("層",), 16, shape="tier", slant=50)
        scene = Scene("wide", 1080, 200, (tier,), (), (), bars=(Bar(Rect(10, 150, 60, 151), "joint"),),
                      trends=(Trend((100, 40), (500, 120), True), Trend((100, 160), (500, 160), False)))
        self.assertEqual(check_scene(scene), [])
        return parts_page(scene)

    def messages(self, markup: str) -> list[str]:
        return [d.message for d in check_figures(markup, motion=False)]

    def test_both_are_drawn_and_read_back(self):
        page = self.page()
        self.assertEqual(self.messages(page), [])
        self.assertIn('<g data-ve-trend="true" data-ve-key="true"><polyline class="ve-fig-trend" points="100,40 500,120"></polyline>'
                      '<circle class="ve-fig-dot" cx="100" cy="40" r="6"></circle>'
                      '<circle class="ve-fig-dot" cx="500" cy="120" r="6"></circle></g>', page)
        self.assertIn('<circle class="ve-fig-dot" cx="100" cy="160" r="5"></circle>', page)
        self.assertIn('<polygon class="ve-fig-box" points="750,20 950,20 1000,80 700,80"></polygon>', page)
        self.assertIn('<polyline class="ve-fig-joint" points="10,150 60,150"></polyline>', page)

    def test_a_number_carries_its_unit_in_one_text(self):
        number = Label("94", 100, 100, "start", 48, "value", bold=True, tail="%", tail_font=23)
        page = parts_page(Scene("wide", 1080, 200, (), (), (number,)))
        self.assertEqual(self.messages(page), [])
        self.assertIn('text-anchor="start" font-size="48" font-weight="700">94<tspan font-size="23">%</tspan></text>', page)
        self.assertTrue(self.messages(page.replace('<tspan font-size="23">', '<tspan font-size="23" dx="4">')))

    def test_a_climb_is_drawn_and_read_back(self):
        page = parts_page(Scene("wide", 1080, 200, (), (), (), climbs=(Climb(248, 146, 198, True), Climb(500, 20, 80, False))))
        self.assertEqual(self.messages(page), [])
        self.assertIn('<g data-ve-climb="true" data-ve-key="true"><rect class="ve-fig-bar-climb" x="246" y="156" width="4" height="42"></rect>'
                      '<polygon class="ve-fig-tip" points="248,146 254,156 242,156"></polygon></g>', page)
        self.assertIn('<rect class="ve-fig-bar-climb" x="499" y="30" width="2" height="50"></rect>', page)
        for old, new in (('x="246" y="156"', 'x="246" y="160"'), ("248,146 254,156", "248,166 254,156"), ("248,146 254,156", "258,146 264,156")):
            with self.subTest(new=new):
                damaged = page.replace(old, new, 1)
                self.assertNotEqual(damaged, page)
                self.assertIn("上向きの矢印の先と棒がつながっていません", self.messages(damaged))

    def test_a_trend_whose_end_misses_its_dot_is_refused(self):
        page = self.page()
        for old, new in (("100,40 500,120", "100,40 500,110"), ('cx="100" cy="40"', 'cx="104" cy="40"'),
                         ('<circle class="ve-fig-dot" cx="500" cy="120" r="6"></circle>', ""),
                         ("100,40 500,120", "100,40 300,40 500,120")):
            with self.subTest(new=new):
                damaged = page.replace(old, new, 1)
                self.assertNotEqual(damaged, page)
                self.assertIn("変化の線の端が点に届いていません", self.messages(damaged))


class FigureChecksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = build(mixed())

    def broken(self, pattern: str, replacement, message: str) -> None:
        damaged, count = re.subn(pattern, replacement, self.html, count=1, flags=re.S)
        self.assertEqual(count, 1, pattern)
        self.assertNotEqual(damaged, self.html)
        found = check(damaged)
        self.assertTrue(any(re.search(message, m) for m in found), found)

    def test_untouched_document_passes(self):
        self.assertEqual(check(self.html), [])

    def test_documents_of_earlier_phases_still_pass(self):
        for phase in (1, 2, 3):
            with self.subTest(phase=phase):
                self.assertEqual(check((TESTS / f"figure-phase{phase}-doc.html").read_text("utf-8")), [])

    def test_moved_box_is_refused(self):
        self.broken(r'(<g data-ve-box="build"[^>]*><rect [^>]*?\bx=")(\d+)',
                    lambda m: m.group(1) + str(int(m.group(2)) + 5), "線 '.+' の端が箱 'build' に届いていません")

    def test_moved_evidence_box_is_refused(self):
        self.broken(r'(<g data-ve-box="evidence-1"[^>]*><rect [^>]*?\bx=")(\d+)',
                    lambda m: m.group(1) + str(int(m.group(2)) + 5), "線 '.+' の端が箱 'evidence-1' に届いていません")

    def test_detached_arrowhead_is_refused(self):
        self.broken(r'(<polygon [^>]*points=")(\d+)', lambda m: m.group(1) + str(int(m.group(2)) + 3), "矢じりの先端")

    def test_joined_lines_that_show_an_unwritten_way_are_refused(self):
        section = flow_section()
        section["flow"] = {"laneAxis": "担当", "lanes": ["上", "下"],
                           "nodes": [{"id": i, "name": f"手順{i}", "lane": lane} for i, lane in zip("abcd", "上下上下")],
                           "edges": [{"from": "a", "to": "c"}, {"from": "b", "to": "d"}, {"from": "a", "to": "d"}]}
        html = build(document(section))
        self.assertEqual(check(html), [])
        groups = {name: re.search(rf'<g [^>]*data-ve-line="{name}".*?</g>', html, re.S).group() for name in ("b→d", "a→d")}
        (start, turn, *_), (_, end) = ([p.split(",") for p in re.search(r'points="([^"]*)"', groups[name]).group(1).split()]
                                       for name in ("a→d", "b→d"))
        # Lead a→d onto the line and the arrowhead of b→d.
        moved = re.sub(r'(<polyline [^>]*points=")[^"]*', rf'\g<1>{",".join(start)} {",".join(turn)} {turn[0]},{end[1]} {",".join(end)}', groups["a→d"])
        moved = re.sub(r"<polygon.*?</polygon>", re.search(r"<polygon.*?</polygon>", groups["b→d"]).group(), moved)
        self.assertIn("線が途中でつながり、書いていない 'b' → 'c' の道に見えます", check(html.replace(groups["a→d"], moved)))

    def test_missing_arrowhead_is_refused(self):
        self.broken(r"<polygon [^>]*></polygon>", "", "矢じりの先端")

    def test_unknown_target_is_refused(self):
        self.broken(r'data-ve-to="check"', 'data-ve-to="nowhere"', "参照先の箱がありません")

    def test_unlisted_markup_is_refused(self):
        for pattern, replacement in (
                (r'(<g data-ve-box="build"[^>]*><rect [^>]*?\bx="\d+)', r"\1.5"),
                (r'(<polyline [^>]*points="\d+)', r"\1.5"),
                (r'(<g data-ve-box="build"[^>]*>)', r'\1<path d="M0 0"></path>'),
                (r'(<g data-ve-box="build")', r'\1 onclick="x()"'),
                (r'(<g data-ve-box="build")', r'\1 style="fill:red"'),
                (r'(data-ve-to="write" data-ve-relation=")back', r'\1sideways'),
                (r'(id="sec-loop-wide" viewBox="0 0 )1080', r"\g<1>1090")):
            with self.subTest(replacement=replacement):
                self.broken(pattern, replacement, "許可されていない")

    def test_picture_outside_the_figure_is_refused(self):
        self.broken(r"<!-- VE-CONTROLLED:CONTENT:END -->", '<svg id="x"></svg><!-- VE-CONTROLLED:CONTENT:END -->',
                    "セクション外の <svg>")
        self.broken(r"(</figure>)(\s*<p class=\"evidence\")", r'\1<svg id="x"></svg>\2', "図の枠の外に <svg>")

    def test_missing_certainty_is_refused(self):
        self.broken(r'(<h2[^>]*>検査に落ちたら[^<]*(?:<span class="certainty-tail">[^<]*)?)<span class="certainty confirmed">確認済み</span>',
                    r"\1", "確度の表示がありません")

    def test_missing_picture_and_reused_id_are_refused(self):
        self.broken(r'<svg class="ve-fig-wide" id="sec-loop-wide".*?</svg>', "", "図の <svg> がありません")
        self.broken(r'id="sec-why-narrow"', 'id="sec-why-wide"', "許可されていない")

    def test_changed_css_is_refused(self):
        self.broken(r'(data-ve-asset="figure-v3\.css"[^>]*>)', r"\1 ", "ダイジェストが一致しません")

    def test_check_script_accepts_new_and_old_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            fresh = Path(folder) / "mixed.html"
            fresh.write_text(self.html, "utf-8")
            for path in (fresh, TESTS / "v4-proposal-doc.html", TESTS / "grid-diagram-doc.html"):
                with self.subTest(path=path.name):
                    result = subprocess.run(["bash", str(SKILL / "scripts" / "check.sh"), str(path)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
