"""A new document draws its lists and sections, or writes down why they stay text."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import build_explainer
from figure_doc import COMPONENTS, REGISTRY, SKELETON, TESTS, document, mixed
from figure_ir import evidence_section, flow_section
from ve_components.figures.model import FORMS
from ve_components.renderers import TRUSTED_RENDERERS
from ve_components.text_gate import AuthoringError, _name_and_note, check_new_document
from ve_components.validation import validate_assembly

REASON = "用語の定義だけで、並べて比べるものがない"
NAMES = "<ul><li>上限：15秒</li><li>無音：0.9秒</li><li>入力：マイク</li></ul>"


def canonical(name: str) -> dict:
    raw = json.loads((TESTS / f"component-valid-{name}.json").read_text("utf-8"), parse_float=Decimal)
    return next(s for s in raw["sections"] if s["kind"] == "canonical")


# An older figure without a heading of its own; the only kind a new document may still carry as it is.
FIGURE = {"kind": "compatibility", "id": "sec-figure",
          "markup": '<figure class="figure"><figcaption>承認の流れ。</figcaption><p>図</p></figure>',
          "provenance": {"source": "legacy-html-insertion", "reason": "unmigrated-format", "format": "layers"}}


def narrative(markup: str, sid: str = "sec-text", **extra) -> dict:
    return {"kind": "narrative", "id": sid, "markup": markup, **extra}


def doc(*sections: dict) -> tuple[object, ...]:
    return validate_assembly(document(*sections)).sections


class TextGateTest(unittest.TestCase):
    def messages(self, *sections: dict) -> list[str]:
        return [f.diagnostic.message for f in check_new_document(doc(*sections))]

    def test_name_and_note_list_asks_for_points(self):
        findings = check_new_document(doc(narrative("<h2>聞き取り</h2>" + NAMES), FIGURE))
        self.assertEqual([f.diagnostic.code for f in findings], ["text_reason_required"])
        example = json.loads(findings[0].example)
        self.assertEqual(example["items"][0], {"name": "上限", "note": "15秒"})
        self.assertEqual((example["kind"], example["id"], example["claim"]), ("points", "sec-text", "聞き取り"))
        self.assertNotIn(example["certainty"], ("confirmed", "inferred", "unverified"))

    def test_long_or_missing_heading_leaves_the_claim_to_the_author(self):
        for heading in ("<h2>" + "あ" * 41 + "</h2>", ""):
            findings = check_new_document(doc(narrative(heading + NAMES), FIGURE))
            self.assertEqual(json.loads(findings[0].example)["claim"], "（言い切る一文を40字以内で）")

    def test_half_width_colon_and_inline_markup_count(self):
        items = "<ul><li><strong>上限</strong>: 15秒</li><li><p>無音: 0.9秒</p></li><li>そのほか</li></ul>"
        findings = check_new_document(doc(narrative("<h2>聞き取り</h2>" + items), FIGURE))
        self.assertEqual(json.loads(findings[0].example)["items"],
                         [{"name": "上限", "note": "15秒"}, {"name": "無音", "note": "0.9秒"},
                          {"name": "（名前を12字以内で）", "note": "そのほか"}])

    def test_times_and_urls_are_not_name_and_note(self):
        items = "<ul><li>10:30 に開始</li><li>https://example.com を読む</li><li>12:00 に終了</li></ul>"
        self.assertEqual(check_new_document(doc(narrative("<h2>予定</h2>" + items), FIGURE)), [])

    def test_a_name_may_end_with_a_number(self):
        for item, name in (("案1：段階的に移す", "案1"), ("Phase 1: 土台を作る", "Phase 1"),
                           ("手順2：確認する", "手順2"), ("GPT-5：速い", "GPT-5")):
            with self.subTest(item=item):
                example = json.loads(check_new_document(doc(narrative(f"<h2>案</h2><ul><li>{item}</li><li>上限：15秒</li><li>無音：0.9秒</li></ul>"), FIGURE))[0].example)
                self.assertEqual(example["items"][0]["name"], name)

    def test_a_name_may_end_in_a_number(self):
        for text, name in (("手順2：3回確認する", "手順2"), ("案1：2週間で終える", "案1"), ("段階3：10件ずつ配る", "段階3")):
            with self.subTest(text=text):
                self.assertEqual(_name_and_note(text), (name, text[len(name) + 1:]))

    def test_times_ratios_and_urls_have_no_name(self):
        for text in ("10:30 に開始", "比率 3:1 で配る", "10：30 に開始", "会議は10：30に始まる", "比率は3：1で配る", "https://x.y",
                     "受付は9：00から", "比率は3：1", "10：30開始"):
            with self.subTest(text=text):
                self.assertIsNone(_name_and_note(text))

    def test_ratios_are_not_name_and_note(self):
        items = "<ul><li>3:1 で配る</li><li>比率は 16:9 にする</li><li>https://example.com を読む</li></ul>"
        self.assertEqual(check_new_document(doc(narrative("<h2>比率</h2>" + items), FIGURE)), [])

    def test_two_items_are_left_alone(self):
        items = "<ul><li>上限：15秒</li><li>無音：0.9秒</li></ul><ol><li>書く</li><li>読む</li></ol>"
        self.assertEqual(self.messages(narrative("<h2>聞き取り</h2>" + items), FIGURE), [])

    def test_half_is_not_a_majority(self):
        items = "<ul><li>上限：15秒</li><li>無音：0.9秒</li><li>マイクを使う</li><li>音を保存しない</li></ul>"
        self.assertEqual(self.messages(narrative("<h2>聞き取り</h2>" + items), FIGURE), [])

    def test_nested_items_are_counted_with_their_own_list(self):
        items = ("<ul><li>録音<ul><li>上限：15秒</li><li>無音：0.9秒</li></ul></li><li>再生</li><li>保存</li></ul>")
        self.assertEqual(self.messages(narrative("<h2>聞き取り</h2>" + items), FIGURE), [])

    def test_ordered_list_suggests_chevron_or_flow(self):
        found = self.messages(narrative("<h2>手順</h2><ol><li>書く</li><li>作る</li><li>確かめる</li></ol>"), FIGURE)
        self.assertEqual(len(found), 1)
        self.assertIn("chevron", found[0])
        self.assertIn("flow", found[0])

    def test_raw_table_suggests_matrix(self):
        found = self.messages(narrative("<h2>比較</h2><table><tr><td>一</td></tr></table>"), FIGURE)
        self.assertEqual(len(found), 1)
        self.assertIn("matrix", found[0])

    def test_heading_without_a_figure_needs_a_reason(self):
        found = self.messages(FIGURE, narrative("<h2>背景</h2><p>長い説明。</p><h2>経緯</h2><p>別の説明。</p>"))
        self.assertEqual(len(found), 2)
        self.assertIn("「背景」", found[0])
        self.assertIn("「経緯」", found[1])

    def test_smaller_headings_cannot_hide_a_section(self):
        found = self.messages(narrative("<h3>背景</h3><p>長い説明。</p>"), narrative("<h2>次</h2>", "sec-b"), FIGURE)
        self.assertEqual(len(found), 1)
        self.assertIn("「背景」", found[0])

    def test_lead_in_before_a_figure_is_left_alone(self):
        self.assertEqual(self.messages(narrative("<p>まず全体を見る。</p>"), flow_section()), [])

    def test_text_after_a_figure_belongs_to_its_section(self):
        self.assertEqual(self.messages(flow_section(), narrative("<p>補足の一文。</p>")), [])

    def test_heading_followed_by_an_old_figure_counts_as_one_section(self):
        self.assertEqual(self.messages(narrative("<h2>権限</h2>"), narrative("<p>補足。</p>", "sec-b"), FIGURE), [])

    def test_heading_followed_by_a_new_figure_is_its_own_section(self):
        self.assertEqual(len(self.messages(narrative("<h2>権限</h2><p>説明。</p>"), flow_section())), 1)

    def test_first_screen_ask_and_closing_are_exempt(self):
        ask = {"kind": "ask", "id": "sec-ask", "askType": "hypothesis",
               "claim": {"text": "先に小さく試すほうが早い", "certainty": "inferred"}, "verify": "1週間後に件数を見る"}
        self.assertEqual(self.messages(flow_section(), ask), [])

    def test_reason_silences_every_finding_and_never_reaches_the_page(self):
        markup = ("<h2>用語</h2>" + NAMES + "<ol><li>一つ</li><li>二つ</li><li>三つ</li></ol>"
                  "<table><tr><td>一</td></tr></table>")
        raw = document(narrative(markup, textReason=REASON), flow_section())
        html = build_explainer.build_document(raw, REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS,
                                              document_path="x.html", new_document=True)
        self.assertNotIn(REASON, html)

    def test_the_old_notation_of_every_new_form_is_refused(self):
        for name in FORMS:
            with self.subTest(name=name):
                found = self.messages(canonical(name))
                self.assertEqual(len(found), 1)
                self.assertIn('kind: "figure"', found[0])
                self.assertIn(f'form: "{name}"', found[0])

    def test_forms_without_a_new_notation_are_still_accepted(self):
        for name in {component.id for component in REGISTRY.components} - set(FORMS):
            with self.subTest(name=name):
                self.assertEqual(self.messages(canonical(name)), [])

    def test_only_new_documents_are_held_to_this(self):
        raw = document(canonical("flow"))
        args = (raw, REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS)
        build_explainer.build_document(*args, document_path="x.html")
        with self.assertRaises(AuthoringError):
            build_explainer.build_document(*args, document_path="x.html", new_document=True)


class CommandLineTest(unittest.TestCase):
    def run_build(self, raw: dict) -> tuple[int, str, bool]:
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "ir.json", Path(folder) / "out.html"
            source.write_text(json.dumps(raw, ensure_ascii=False, default=float), "utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
                code = build_explainer.main(["--assembly", str(source), "--output", str(output)])
            return code, errors.getvalue(), output.exists()

    def test_example_is_printed_whole_even_when_long(self):
        items = "".join(f"<li>項目の名前その{chr(0x4E00 + i)}：{'長い説明' * 20}{i}</li>" for i in range(6))
        code, errors, _ = self.run_build(document(evidence_section(), narrative(f"<h2>一覧</h2><ul>{items}</ul>")))
        self.assertEqual(code, 1)
        # Longer than any single diagnostic may be, so it must travel outside them.
        lines = [line for line in errors.splitlines() if line.startswith("{")]
        self.assertEqual(len(lines), 1)
        self.assertGreater(len(lines[0]), 384)
        example = json.loads(lines[0])
        self.assertEqual(len(example["items"]), 6)
        self.assertTrue(example["items"][5]["note"].endswith("5"))

    def test_failed_gate_writes_no_file(self):
        code, errors, written = self.run_build(document(narrative("<h2>背景</h2><p>説明。</p>")))
        self.assertEqual((code, written), (1, False))
        self.assertIn("textReason", errors)

    def test_mixed_document_builds(self):
        self.assertEqual(self.run_build(mixed())[::2], (0, True))


if __name__ == "__main__":
    unittest.main()
