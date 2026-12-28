"""The finished HTML is re-read on its own: one broken spot anywhere in a figure is refused."""
from __future__ import annotations

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from figure_doc import SKILL, TESTS, build, check, document, mixed
from figure_ir import flow_section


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
