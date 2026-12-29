"""Contract of the figure and points sections: shape, limits, references, and their place in a document."""
from __future__ import annotations

import json
import unittest
from decimal import Decimal
from pathlib import Path

from build_explainer import build_document
from figure_doc import COMPONENTS, REGISTRY, SKELETON, document, mixed
from figure_ir import enumeration_section, evidence_section, flow_section, points_section
from first_screen_ir import assembly, messages, narr
from ve_components.diagnostics import (
    ALL_CODES, FIGURE_CONTRACT_VIOLATION, FIGURE_LAYOUT_VIOLATION, RENDER_CHECK_VIOLATION, TEXT_REASON_REQUIRED,
    ContractError,
)
from ve_components.figures.model import FORMS, EnumerationFigure, EvidenceFigure, FigureSection, FlowFigure, Graph
from ve_components.model import NarrativeSection
from ve_components.renderers import TRUSTED_RENDERERS
from ve_components.validation import validate_assembly

FIRST = {"conclusion": "限定対象で開始する。"}
SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "references" / "assembly.schema.json").read_text("utf-8"))


def parsed(section: dict) -> object:
    return validate_assembly(assembly(FIRST, section)).sections[1]


class FigureTest(unittest.TestCase):
    def refuses(self, part: str, section: dict) -> None:
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)


class ValidSectionTest(FigureTest):
    def test_flow_becomes_a_typed_figure(self):
        section = parsed(flow_section(sources=["build_explainer.py"],
                                      details=[{"heading": "検査の内訳", "body": "<p>四層ある。</p>"}]))
        self.assertIsInstance(section, FigureSection)
        self.assertIsInstance(section.body, FlowFigure)
        self.assertEqual((section.form, section.certainty, section.sources),
                         ("flow", "confirmed", ("build_explainer.py",)))
        self.assertEqual(section.details[0].heading, "検査の内訳")
        self.assertEqual([edge.kind for edge in section.body.edges],
                         ["next", "next", "branch", "back", "next", "next", "back"])
        self.assertEqual(section.body.edges[3].label, "不合格")

    def test_evidence_map_keeps_its_three_graphs(self):
        body = parsed(evidence_section()).body
        self.assertIsInstance(body, EvidenceFigure)
        self.assertEqual([item.graph for item in body.evidence], [
            Graph("change", "%", ("前年", "今年"), (Decimal(100), Decimal(118))),
            Graph("range", "ヶ月", (), (Decimal(3), Decimal(4))),
            Graph("compare", "件", ("前", "後"), (Decimal(12), Decimal(8))),
        ])

    def test_graph_is_optional(self):
        section = evidence_section()
        del section["evidence-map"]["evidence"][0]["graph"]
        self.assertIsNone(parsed(section).body.evidence[0].graph)

    def test_enumeration_marks_attention(self):
        body = parsed(enumeration_section()).body
        self.assertIsInstance(body, EnumerationFigure)
        self.assertEqual([item.attention for item in body.items], [False, True])

    def test_points_become_an_enumeration(self):
        section = parsed(points_section())
        self.assertEqual(section.form, "enumeration")
        self.assertEqual([(i.name, i.value, i.unit) for i in section.body.items],
                         [("話し終わり", "0.9", "秒"), ("上限", "15", "秒")])

    def test_points_accept_plain_numbers(self):
        section = points_section()
        section["items"][0]["value"], section["items"][1]["value"] = Decimal("0.9"), 15
        self.assertEqual([i.value for i in parsed(section).body.items], ["0.9", "15"])

    def test_new_codes_are_registered(self):
        self.assertLessEqual({FIGURE_CONTRACT_VIOLATION, FIGURE_LAYOUT_VIOLATION, TEXT_REASON_REQUIRED,
                              RENDER_CHECK_VIOLATION}, ALL_CODES)


class SharedFieldTest(FigureTest):
    def test_claim_is_at_most_40_characters(self):
        self.refuses("claim は40字以内です（41字）。短くする、details へ移す、図を分ける のどれかで直してください",
                     flow_section(claim="あ" * 41))
        self.refuses("claim は空にできません", flow_section(claim=" "))

    def test_certainty_is_required(self):
        section = flow_section()
        del section["certainty"]
        self.refuses("certainty は confirmed / inferred / unverified のどれかが必要です", section)
        self.refuses("certainty は confirmed / inferred / unverified のどれかが必要です", points_section(certainty="確認済み"))

    def test_details_are_limited_and_plain(self):
        one = {"heading": "内訳", "body": "<p>本文。</p>"}
        self.refuses("details は2件まで", flow_section(details=[one, one, one]))
        self.refuses("見出し", flow_section(details=[{**one, "body": "<h2>別の節</h2>"}]))
        self.refuses("script", flow_section(details=[{**one, "body": "<script>1</script>"}]))
        self.refuses("予約 class", flow_section(details=[{**one, "body": '<p class="first-screen">x</p>'}]))

    def test_unknown_fields_are_refused(self):
        for key in ("sequence", "relationship", "selection", "caption"):
            self.refuses(f"不正なフィールド '{key}'", flow_section(**{key: {}}))
        section = flow_section()
        section["flow"]["order"] = []
        self.refuses("不正なフィールド 'order'", section)
        self.refuses("不正なフィールド 'enumeration'", flow_section(enumeration={}))

    def test_unknown_form_is_refused(self):
        found = messages(assembly(FIRST, flow_section(form="timeline")))
        self.assertIn(f"figure の form は {' / '.join(FORMS)} のどれかです", found)      # no older notation to go back to

    def test_body_must_sit_under_its_form_name(self):
        section = flow_section()
        section["nodes"] = section.pop("flow")
        self.refuses("中身は 'flow' キーに書いてください", section)

    def test_section_id_is_unique(self):
        self.assertIn("section id 'sec-loop' が重複しています", messages(assembly(FIRST, flow_section(), points_section("sec-loop"))))

    def test_section_id_can_be_an_html_id(self):
        self.refuses("id に空白は使えません", flow_section("sec loop"))

    def test_visual_stage_keeps_to_the_older_figures(self):
        raw = assembly(FIRST, flow_section())
        raw["document"]["profile"] = "visual-stage"
        self.assertTrue(any("visual-stage" in m and "figure" in m for m in messages(raw)))


class FlowContractTest(FigureTest):
    def flow(self, change) -> dict:
        section = flow_section()
        change(section["flow"])
        return section

    def test_text_limits(self):
        self.refuses("12字以内です（13字）", self.flow(lambda f: f["nodes"][0].update(name="あ" * 13)))
        self.refuses("12字以内です（13字）", self.flow(lambda f: f["edges"][3].update(label="あ" * 13)))
        self.refuses("laneAxis は1〜8字", self.flow(lambda f: f.update(laneAxis="")))
        self.refuses("laneAxis は1〜8字", self.flow(lambda f: f.update(laneAxis="あ" * 9)))

    def test_at_most_twelve_boxes(self):
        nodes = [{"id": f"n{i}", "name": f"手順{i}", "lane": "機械"} for i in range(13)]
        edges = [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(12)]
        self.refuses("箱は12個まで（13個）", self.flow(lambda f: f.update(nodes=nodes, edges=edges, lanes=["機械"])))

    def test_back_line_needs_its_condition(self):
        self.refuses("戻る線には条件のラベルが必要です", self.flow(lambda f: f["edges"][3].pop("label")))

    def test_references_must_exist(self):
        self.refuses("段 '法務' が lanes にありません", self.flow(lambda f: f["nodes"][0].update(lane="法務")))
        self.refuses("箱 'nowhere' がありません", self.flow(lambda f: f["edges"][0].update(to="nowhere")))
        self.refuses("lanes の '機械' が重複しています", self.flow(lambda f: f["lanes"].append("機械")))
        self.refuses("段 '法務' に箱がありません", self.flow(lambda f: f["lanes"].append("法務")))
        self.refuses("箱 'write' が重複しています", self.flow(lambda f: f["nodes"].append(dict(f["nodes"][0]))))

    def test_edge_kind_is_closed(self):
        self.refuses("kind は next / branch / back のどれかです", self.flow(lambda f: f["edges"][0].update(kind="順序遷移")))

    def test_forward_cycle_is_named(self):
        def cycle(f):
            f.update(lanes=["機械"], nodes=[{"id": i, "name": i, "lane": "機械"} for i in "ab"],
                     edges=[{"from": "a", "to": "b"}, {"from": "b", "to": "a", "kind": "branch"}])
        self.refuses("「進む」線だけで循環しています: a → b → a", self.flow(cycle))
        self.refuses("線 'b→a' の kind を back にして、label に戻る条件を書いてください", self.flow(cycle))

    def test_lonely_box_is_refused(self):
        self.refuses("箱 'alone' がどの線にもつながっていません",
                     self.flow(lambda f: f["nodes"].append({"id": "alone", "name": "孤立", "lane": "機械"})))

    def test_a_flow_needs_two_boxes_and_a_line(self):
        self.refuses("flow には箱が2つ以上、線が1本以上必要です", self.flow(lambda f: f.update(edges=[])))
        self.refuses("flow には箱が2つ以上、線が1本以上必要です", self.flow(lambda f: f.update(nodes=f["nodes"][:1])))

    def test_repeated_and_self_lines_are_refused(self):
        self.refuses("同じ線が2回書かれています", self.flow(lambda f: f["edges"].append(dict(f["edges"][0]))))
        self.refuses("同じ箱に戻る線は書けません", self.flow(lambda f: f["edges"][0].update(to="write")))


class EvidenceContractTest(FigureTest):
    def evidence(self, **changes) -> dict:
        section = evidence_section()
        section["evidence-map"]["evidence"][0].update(changes)
        return section

    def test_text_limits(self):
        self.refuses("12字以内です（13字）", self.evidence(supports="あ" * 13))
        self.refuses("30字以内です（31字）", self.evidence(note="あ" * 31))
        self.refuses("1文で書いてください（途中の「。」をやめて「、」でつなぐか、後ろの文を details へ移す）: 「費用が増えた。負担は重い。」",
                     self.evidence(note="費用が増えた。負担は重い。"))
        self.refuses("source は空にできません", self.evidence(source=""))

    def test_at_most_four_pieces(self):
        section = evidence_section()
        section["evidence-map"]["evidence"] = section["evidence-map"]["evidence"] * 2
        self.refuses("根拠は1〜4件です（6件）", section)

    def test_each_piece_states_its_certainty(self):
        self.refuses("certainty は confirmed / inferred / unverified のどれかが必要です", self.evidence(certainty=None))

    def test_graph_numbers(self):
        self.refuses("数値", self.evidence(graph={"kind": "change", "percent": 1.5, "from": "前", "to": "後"}))
        self.refuses("数値", self.evidence(graph={"kind": "change", "percent": -101, "from": "前", "to": "後"}))
        self.refuses("数値", self.evidence(graph={"kind": "range", "low": -1, "high": 2, "unit": "件"}))
        self.refuses("数値", self.evidence(graph={"kind": "range", "low": 4, "high": 3, "unit": "件"}))
        self.refuses("数値", self.evidence(graph={"kind": "compare", "from": {"name": "前", "value": True},
                                               "to": {"name": "後", "value": 1}, "unit": "件"}))

    def test_graph_shape_is_closed(self):
        self.refuses("graph.kind は compare / change / range のどれかです", self.evidence(graph={"kind": "pie"}))
        self.refuses("unit は1〜6字", self.evidence(graph={"kind": "range", "low": 1, "high": 2}))
        self.refuses("不正なフィールド 'color'",
                     self.evidence(graph={"kind": "range", "low": 1, "high": 2, "unit": "件", "color": "red"}))


class EnumerationContractTest(FigureTest):
    def test_item_limits(self):
        section = points_section()
        section["items"] = [{"name": f"項目{i}", "note": f"説明{i}"} for i in range(7)]
        self.refuses("項目は2〜6件です（7件）", section)
        for changes, part in (({"name": "あ" * 13}, "12字以内です（13字）"), ({"note": "あ" * 31}, "30字以内です（31字）"),
                              ({"note": "一つ目。二つ目"}, "1文で書いてください"), ({"value": ""}, "value は空にできません")):
            section = points_section()
            section["items"][0].update(changes)
            self.refuses(part, section)

    def test_unit_needs_a_value(self):
        section = points_section()
        del section["items"][0]["value"]
        self.refuses("unit は value と一緒に書いてください", section)

    def test_attention_belongs_to_the_figure_form(self):
        section = points_section()
        section["items"][0]["attention"] = True
        self.refuses("不正なフィールド 'attention'", section)


class NarrativeReasonTest(FigureTest):
    def test_reason_is_kept(self):
        section = parsed({**narr("sec-a", "見出し"), "textReason": "引用の原文なので図にできない"})
        self.assertIsInstance(section, NarrativeSection)
        self.assertEqual(section.text_reason, "引用の原文なので図にできない")
        self.assertIsNone(parsed(narr("sec-a", "見出し")).text_reason)

    def test_reason_length(self):
        for reason in ("あ" * 9, "あ" * 81, 5):
            self.refuses("textReason は10〜80字", {**narr("sec-a", "見出し"), "textReason": reason})


class DocumentPlaceTest(FigureTest):
    def test_overview_can_point_at_figures(self):
        first = {**FIRST, "overview": {"section": "sec-loop", "markers": [
            {"n": 1, "label": "終わり方", "target": "sec-listen"}, {"n": 2, "label": "理由", "target": "sec-why"}]}}
        self.assertEqual(messages(assembly(first, flow_section(), points_section(), evidence_section())), [])

    def test_figures_count_as_headed_sections(self):
        found = messages(assembly(FIRST, flow_section(), points_section(), evidence_section()))
        self.assertTrue(any("first-screen.overview が必要です" in m for m in found), found)

    def test_repeated_sentences_are_found_inside_figures(self):
        repeated = "運用費が前年より増えた"
        for section in (flow_section(claim=repeated),
                        points_section(items=[{"name": "一", "note": repeated}, {"name": "二", "note": "別の説明"}]),
                        flow_section(details=[{"heading": "補足", "body": f"<p>{repeated}</p>"}])):
            found = messages(assembly(FIRST, section, narr("sec-n", "見出し", f"<p>{repeated}。</p>")))
            self.assertTrue(any("同じ文が2回" in m for m in found), found)

    def test_a_figure_ends_the_text_before_the_first_figure(self):
        long_text = "<p>" + "".join(f"文{i}は長い説明。" for i in range(40)) + "</p>"
        self.assertEqual(messages(assembly(FIRST, points_section(), narr("sec-n", "見出し", long_text))), [])


class SchemaTest(unittest.TestCase):
    def test_schema_lists_the_new_sections(self):
        refs = {entry["$ref"].rsplit("/", 1)[1] for entry in SCHEMA["$defs"]["section"]["oneOf"]}
        self.assertLessEqual({"figureSection", "pointsSection"}, refs)
        self.assertEqual(SCHEMA["$defs"]["figureSection"]["properties"]["form"]["enum"],
                         list(FORMS))
        self.assertIn("textReason", SCHEMA["$defs"]["narrativeSection"]["properties"])


class LaneNameTest(FigureTest):
    def test_a_long_lane_name_is_quoted(self):
        raw = flow_section()
        raw["flow"]["lanes"][0] = "とても長い段の名前をここに書く"
        with self.assertRaises(ContractError) as caught:
            validate_assembly(document(raw))
        self.assertIn("lanes の「とても長い段の名前をここに書く」 は12字以内です（15字）", str(caught.exception))


class AllAtOnceTest(unittest.TestCase):
    """One build tells everything it can, so an author does not meet the problems one at a time."""

    @staticmethod
    def chain(sid: str, count: int, *last: dict) -> dict:
        ids = [f"n{i}" for i in range(count)]
        return flow_section(sid, claim=f"{sid} は一本道で進む", flow={
            "laneAxis": "担当", "lanes": ["人"], "nodes": [{"id": i, "name": i, "lane": "人"} for i in ids],
            "edges": [{"from": a, "to": b} for a, b in zip(ids, ids[1:])] + list(last)})

    def found(self, *sections: dict) -> str:
        with self.assertRaises(ContractError) as caught:
            build_document(document(*sections), REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS,
                           document_path="x.html", new_document=True)
        return "\n".join(str(d) for d in caught.exception.diagnostics)

    def test_every_figure_that_cannot_be_drawn_is_named(self):
        found = self.found(self.chain("sec-a", 7), self.chain("sec-b", 8))
        self.assertIn("figure[sec-a]", found)
        self.assertIn("figure[sec-b]", found)

    def test_layout_is_reported_together_with_a_broken_contract(self):
        found = self.found(self.chain("sec-a", 7), points_section(claim="長" * 41))
        self.assertIn("figure[sec-a]", found)
        self.assertIn("claim は40字以内です", found)

    def test_layout_is_reported_together_with_the_gate(self):
        found = self.found(self.chain("sec-a", 7), narr("sec-text", "図のない節がここにある"))
        self.assertIn("figure[sec-a]", found)
        self.assertIn("text_reason_required", found)

    def test_a_cycle_that_would_also_be_too_long_says_so(self):
        found = self.found(self.chain("sec-a", 7, {"from": "n6", "to": "n0"}))
        self.assertIn("循環しています", found)
        self.assertIn("7列", found)


class OverviewCascadeTest(unittest.TestCase):
    def test_a_broken_target_section_is_reported_once(self):
        raw = mixed()
        overview = raw["sections"][0]["overview"]
        for broken in (overview["section"], overview["markers"][0]["target"]):
            raw = mixed()
            section = next(s for s in raw["sections"] if s.get("id") == broken)
            section["claim"] = "長" * 41
            with self.subTest(id=broken), self.assertRaises(ContractError) as caught:
                validate_assembly(raw)
            self.assertEqual(len(caught.exception.diagnostics), 1, caught.exception)

    def test_an_id_of_the_wrong_type_is_still_a_diagnostic(self):
        raw = mixed()
        raw["sections"][2]["id"] = ["x"]
        with self.assertRaises(ContractError):
            validate_assembly(raw)


if __name__ == "__main__":
    unittest.main()
