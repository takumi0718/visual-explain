"""Figures on the page: escaping, words, line styles, and one stylesheet per document."""
from __future__ import annotations

import re
import unittest
from hashlib import sha256

from figure_doc import COMPONENTS, REGISTRY, build, document, mixed
from figure_ir import enumeration_section, evidence_section, flow_section
from ve_components.diagnostics import FIGURE_LAYOUT_VIOLATION, ContractError
from ve_components.figures.render import style_assets
from ve_components.metrics import text_metrics

_TAG = re.compile(r"<[^>]*>")


def section_of(html: str, sid: str) -> str:
    start = html.index(f'data-ve-instance="{sid}"')
    return html[html.rindex("<section", 0, start):html.index("</section>", start) + len("</section>")]


class FigureRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = build(mixed())
        cls.flow = section_of(cls.html, "sec-loop")
        cls.evidence = section_of(cls.html, "sec-why")

    def test_section_has_the_fixed_shape(self):
        self.assertTrue(self.flow.startswith(
            '<section data-ve-section-kind="figure" data-ve-component="flow" data-ve-contract-version="3"'
            ' data-ve-instance="sec-loop" id="sec-loop">'))
        self.assertRegex(self.flow, r'<figure data-ve-figure="flow"[^>]*><div class="ve-fig-scroll"><svg class="ve-fig-wide"'
                                    r' id="sec-loop-wide" viewBox="0 0 1080 \d+" role="img" aria-label="検査に落ちたら')
        self.assertIn("出典: SKILL.md の手順 / 検査の実装</p>", self.flow)
        self.assertRegex(self.evidence, r'<details class="deep-dive"><summary>数値の出どころ</summary>')
        self.assertIn('<span class="link-domain">‹example.com›</span>', self.evidence)

    def test_text_is_escaped(self):
        raw = flow_section(claim='<b>主張&"')
        raw["flow"]["nodes"][0]["name"] = '<b>&"'
        section = section_of(build(document(raw)), "sec-loop")
        self.assertNotIn("<b>主張", section)
        self.assertNotIn("<b>&", section)
        self.assertIn("&lt;b&gt;&amp;&quot;", section)

    def test_marker_lands_on_the_claim_heading(self):
        self.assertRegex(self.evidence, r'<h2 data-ve-marker="1"[^>]*>移行は今四半期')

    def test_h2_shows_certainty_in_words(self):
        heading = re.search(r"<h2.*?</h2>", self.evidence, re.S).group(0)
        self.assertIn('<span class="certainty inferred">推論</span>', heading)

    def test_internal_words_never_reach_the_page(self):
        for sid in ("sec-loop", "sec-why", "sec-limits", "sec-listen"):
            text = _TAG.sub(" ", section_of(self.html, sid))
            for word in ("next", "branch", "back", "support", "confirmed", "inferred", "順序遷移", "分岐", "None"):
                self.assertNotIn(word, text)

    def test_dashed_only_for_back_lines_and_uncertain_evidence(self):
        css = (COMPONENTS / REGISTRY.figure_styles[0].path).read_text("utf-8")
        dashed = [rule.split("{")[0].strip() for rule in re.findall(r"[^{}]+\{[^{}]*\}", css) if "dasharray" in rule]
        self.assertEqual(len(dashed), 4)
        for selector, part in zip(sorted(dashed), sorted(
                ('[data-ve-relation="back"]', '[data-ve-certainty="inferred"]',
                 '[data-ve-certainty="unverified"]', ".ve-fig-bar-range"))):
            self.assertIn(part, selector)
        # The stem every branch shares stays solid.
        for group in re.findall(r'<g data-ve-line="[^"]*"[^>]*data-ve-certainty="inferred"[^>]*>(.*?)</g>', self.evidence):
            self.assertEqual(re.findall(r'class="([^"]+)"', group), ["ve-fig-stem", "ve-fig-line"])

    def test_same_input_builds_the_same_bytes(self):
        self.assertEqual(self.html, build(mixed()))

    def test_text_equivalent_lists_every_box_and_line(self):
        twin = re.search(r'<ul class="visually-hidden">(.*?)</ul>', self.flow, re.S).group(1)
        items = re.findall(r"<li>(.*?)</li>", twin)
        self.assertEqual(len(items), 6 + 7)
        self.assertIn("IRを書く（誰がやるか: エージェント）", items)
        self.assertIn("検査する → 目で確かめる（合格）", items)
        self.assertIn("検査する から IRを書く へ戻る（不合格）", items)
        twin = re.search(r'<ul class="visually-hidden">(.*?)</ul>', self.evidence, re.S).group(1)
        self.assertEqual(len(re.findall(r"<li>", twin)), 1 + 3)
        self.assertIn("+18%", twin)
        self.assertIn("前年 100、今年 118", twin)

    def test_arrowhead_tip_is_the_end_of_the_line(self):
        for group in re.findall(r"<g data-ve-line=.*?</g>", self.flow, re.S):
            self.assertEqual((group.count("<polyline"), group.count("<polygon")), (1, 1))

    def test_flow_has_one_picture_and_the_others_have_two(self):
        self.assertEqual(self.flow.count("<svg"), 1)
        self.assertEqual(self.evidence.count("<svg"), 2)
        self.assertRegex(self.evidence, r'<svg class="ve-fig-narrow" id="sec-why-narrow" viewBox="0 0 358 \d+" aria-hidden="true">')

    def test_metrics_count_a_figure_once(self):
        one = text_metrics(build(document(evidence_section())))
        none = text_metrics(build(document()))
        self.assertEqual((one.figures, none.figures), (1, 0))
        self.assertEqual(one.chars_before_figure, 0)
        wide = re.search(r'<svg class="ve-fig-wide".*?</svg>', self.evidence, re.S).group(0)
        heading = "移行は今四半期に始めるのがよい推論"
        self.assertEqual(one.body_chars - none.body_chars, len(re.sub(r"\s", "", _TAG.sub("", wide))) + len(heading))

    def test_style_asset_is_injected_once(self):
        self.assertEqual(self.html.count('data-ve-asset="figure-v3.css"'), 1)
        self.assertIn('<style data-ve-component="figure" data-ve-contract-version="3"', self.html)
        self.assertNotIn("figure-v3.css", build(document()))

    def test_each_phase_carries_only_its_stylesheets(self):
        sheets = ["figure-v3.css", "figure-v3-2.css", "figure-v3-3.css"]
        for forms, count in ((("flow", "evidence-map", "enumeration"), 1), (("matrix", "chevron", "logic-tree", "grid-diagram"), 2),
                             (("bars", "kpi", "slope", "waterfall", "stairs", "pyramid"), 3)):
            for form in forms:
                with self.subTest(form=form):
                    self.assertEqual([ref.asset.id for ref in style_assets(REGISTRY, form)], sheets[:count])

    def test_released_stylesheets_are_frozen(self):
        for name, digest in (("figure-v3.css", "025efde7d7737bf6ace06d46cd2e37911f2d49199152b471743dd994ab1b14a2"),
                             ("figure-v3-2.css", "cf5ee61df4238ca4ac42f7ff51bdf202333e2dc2ba40081d6474e1e802ef89fb")):
            self.assertEqual(sha256((COMPONENTS / name).read_bytes()).hexdigest(), digest, name)

    def test_no_sequence_or_script_in_figures(self):
        for part in ("<script", "data-stepper", "<animate", "transition", "@keyframes"):
            self.assertNotIn(part, self.flow + self.evidence)
        css = (COMPONENTS / REGISTRY.figure_styles[0].path).read_text("utf-8")
        self.assertNotRegex(css, r"animation|transition|@keyframes")

    def test_a_flow_wider_than_the_screen_shows_a_shadow_at_the_hidden_side(self):
        css = (COMPONENTS / REGISTRY.figure_styles[0].path).read_text("utf-8")
        scroller = re.search(r'\[data-ve-figure="flow"\] \.ve-fig-scroll \{([^}]*)\}', css).group(1)
        self.assertEqual((scroller.count("no-repeat local"), scroller.count("no-repeat scroll")), (2, 2))
        # The bands lie over that shadow, so they must let it through.
        self.assertRegex(css, r"\.ve-fig-band \{ fill: color-mix\([^{}]*, transparent\); \}")

    def test_layout_refusal_names_the_section(self):
        raw = enumeration_section()
        raw["enumeration"]["items"][0]["name"] = "WWWWWWWWWWWW"
        with self.assertRaises(ContractError) as caught:
            build(document(raw))
        found = caught.exception.diagnostics[0]
        self.assertEqual(found.code, FIGURE_LAYOUT_VIOLATION)
        self.assertIn("sec-limits", found.path)
        self.assertIn("「WWWWWWWWWWWW」", found.message)


if __name__ == "__main__":
    unittest.main()
