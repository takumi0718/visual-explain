"""What happens in each case: ways that really exist, words that can be read, and a question to the author."""
from __future__ import annotations

import contextlib
import html
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

import build_explainer
from figure_doc import COMPONENTS, REGISTRY, SKELETON, build, document
from figure_ir import flow_section, points_section
from ve_components.diagnostics import ContractError, DiagnosticCollector
from ve_components.figures.checks import check_figures
from ve_components.figures.model import Case
from ve_components.figures.render import render_figure
from ve_components.figures.validation import validate_figure_section
from ve_components.renderers import TRUSTED_RENDERERS
from ve_components.text_gate import AuthoringError, check_new_document
from ve_components.validation import validate_assembly

REASON = "分かれても、読み手がすることは変わらない"


def flow(change=None) -> dict:
    raw = flow_section()
    if change is not None:
        change(raw["flow"])
    return raw


def case(name: str, way: str, outcome: str = "見せられる。") -> dict:
    return {"name": name, "way": way.split(), "outcome": outcome}


def without_cases(body: dict) -> None:
    del body["cases"]


def straight(body: dict) -> None:
    body["edges"] = [edge for edge in body["edges"] if edge.get("kind") != "back"]
    for edge in body["edges"]:
        edge.pop("kind", None)


def read(raw: dict):
    found = DiagnosticCollector()
    return validate_figure_section(raw, "section", found, set()), [d.message for d in found.diagnostics]


def findings(raw: dict, **profile) -> list:
    return check_new_document(validate_assembly(document(raw)).sections, **profile)


class CaseContractTest(unittest.TestCase):
    def refuses(self, message: str, change) -> None:
        section, messages = read(flow(change))
        self.assertIsNone(section)
        self.assertIn(message, messages)

    def test_cases_become_typed(self):
        section, messages = read(flow())
        self.assertEqual(messages, [])
        self.assertEqual(section.body.cases[0], Case("一度で通る", ("write", "build", "check", "look", "judge", "apply"),
                                                     "作り直しなしで、判断まで進む。"))
        self.assertEqual((len(section.body.cases), section.body.cases_reason), (2, ""))

    def test_a_way_may_pass_the_same_line_twice(self):
        section, messages = read(flow())
        self.assertEqual(messages, [])
        self.assertEqual(section.body.cases[1].way.count("build"), 2)

    def test_a_way_follows_the_lines(self):
        self.refuses("場合「飛ばす」の way で、'write' から 'check' へ進む線がありません。edges に線を足すか、way を直してください",
                     lambda f: f["cases"].append(case("飛ばす", "write check look")))
        # A line leads one way only.
        self.refuses("場合「逆」の way で、'build' から 'write' へ進む線がありません。edges に線を足すか、way を直してください",
                     lambda f: f["cases"].append(case("逆", "build write")))

    def test_a_way_names_boxes_that_exist(self):
        self.refuses("場合「外へ」の way の箱 'nowhere' がありません", lambda f: f["cases"].append(case("外へ", "write nowhere")))

    def test_names_and_ways_are_told_apart(self):
        self.refuses("場合「一度で通る」が重複しています", lambda f: f["cases"].append(case("一度で通る", "write build")))
        self.refuses("場合「一度で通る」と「同じ道」は同じ道です。違いが出るように書き分けるか、1つにしてください",
                     lambda f: f["cases"].append(case("同じ道", "write build check look judge apply")))

    def test_a_straight_flow_has_no_cases(self):
        def two_cases(body):
            straight(body)
            body["cases"] = [case("全部", "write build check look judge apply"), case("途中", "write build")]
        self.refuses("一本道の流れには cases を書けません。cases を外してください", two_cases)

    def test_two_plain_lines_out_of_one_box_are_a_fork_too(self):
        def fork(body):
            straight(body)
            body["edges"].append({"from": "check", "to": "judge"})
            body["cases"] = [case("目で見る", "check look judge"), case("見ない", "check judge")]
        self.assertEqual(read(flow(fork))[1], [])

    def test_cases_or_a_reason_but_not_both(self):
        self.refuses("cases と casesReason は、どちらか一方だけ書いてください", lambda f: f.update(casesReason=REASON))

    def test_the_limits_name_what_to_change(self):
        self.refuses("場合は2〜4件です（1件）。読み手が知りたい違いだけに絞ってください", lambda f: f["cases"].pop())
        self.refuses("場合は2〜4件です（5件）。読み手が知りたい違いだけに絞ってください",
                     lambda f: f["cases"].extend(case(f"例{n}", "write build check look judge"[:length]) for n, length in
                                                 ((1, 11), (2, 17), (3, 22))))
        self.refuses("場合1の name は16字以内です（17字）。短くしてください", lambda f: f["cases"][0].update(name="あ" * 17))
        self.refuses("場合1の outcome は60字以内です（61字）。短くしてください", lambda f: f["cases"][0].update(outcome="あ" * 61))
        self.refuses("場合1の outcome は1文で書いてください（途中の「。」をやめて「、」でつないでください）: 「止まる。戻る。」",
                     lambda f: f["cases"][0].update(outcome="止まる。戻る。"))
        self.refuses("場合「一度で通る」の way は、通る箱の id を2〜24個、順に並べた配列です", lambda f: f["cases"][0].update(way=["write"]))
        self.refuses("場合「一度で通る」の way は、通る箱の id を2〜24個、順に並べた配列です",
                     lambda f: f["cases"][0].update(way=["write", "build", "check"] * 8 + ["write"]))
        self.refuses("場合「一度で通る」の way は、通る箱の id を2〜24個、順に並べた配列です", lambda f: f["cases"][0].update(way="write build"))
        self.refuses("casesReason は10〜80字で、場合に分けない理由を書いてください",
                     lambda f: (without_cases(f), f.update(casesReason="短い")))
        self.refuses("場合1 に不正なフィールド 'lines'", lambda f: f["cases"][0].update(lines=[]))
        self.refuses("cases は配列である必要があります", lambda f: f.update(cases="一度で通る"))
        self.assertEqual(read(flow(lambda f: f["cases"][0].update(
            name="あ" * 16, outcome="あ" * 59 + "。", way=["write", "build", "check"] * 7 + ["look", "judge", "apply"])))[1], [])

    def test_a_box_id_has_no_space(self):
        self.refuses("箱の id に空白は使えません: 'wri te'", lambda f: f["nodes"][0].update(id="wri te"))


class CaseMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.page = render_figure(read(flow())[0], REGISTRY).markup

    def messages(self, page: str, *, motion: bool = True) -> list[str]:
        return [d.message for d in check_figures(page, motion=motion)]

    def test_cases_are_readable_without_script(self):
        listed = re.search(r'</figure>\n<ol class="ve-cases" aria-label="場合ごとの道">(.*?)</ol>', self.page, re.S).group(1)
        self.assertEqual(re.findall(r"<li [^>]*>", listed), [
            '<li data-ve-case="1" data-ve-way="write build check look judge apply">',
            '<li data-ve-case="2" data-ve-way="write build check write build check look judge apply">'])
        self.assertEqual([html.unescape(re.sub(r"<[^>]+>", "", item)) for item in re.findall(r"<li [^>]*>(.*?)</li>", listed)],
                         ["一度で通る 作り直しなしで、判断まで進む。", "検査で落ちる HTMLは直さず、IRに戻って作り直す。"])
        built = build(document(flow()))
        self.assertEqual(len(re.findall(r'<li data-ve-case="\d" data-ve-way="[^"]+" data-ve-blk="\d+">', built)), 2)

    def test_the_list_stands_before_the_sources(self):
        page = render_figure(read({**flow(), "sources": ["手順書"]})[0], REGISTRY).markup
        self.assertLess(page.index("</ol>"), page.index("出典:"))

    def test_words_are_escaped(self):
        page = render_figure(read(flow(lambda f: f["cases"][0].update(name='<b>&"', outcome="<i>止まる")))[0], REGISTRY).markup
        self.assertIn("<b>&lt;b&gt;&amp;&quot;</b> <span>&lt;i&gt;止まる</span>", page)
        self.assertEqual(self.messages(page), [])

    def test_a_forged_way_is_refused(self):
        self.assertEqual(self.messages(self.page), [])
        for old, new in (("check write build", "check judge build"), ("check write build", "check nowhere build"),
                         ("write build check write build check look judge apply", "write")):
            with self.subTest(new=new):
                self.assertIn("場合 '2' の道が図の線とつながっていません", self.messages(self.page.replace(old, new)))

    def test_a_removed_case_is_refused(self):
        listed = re.search(r'\n<ol class="ve-cases".*?</ol>', self.page, re.S).group(0)
        second = re.search(r'<li data-ve-case="2".*?</li>', listed, re.S).group(0)
        for broken in (self.page.replace(listed, ""), self.page.replace(second, ""), self.page.replace('data-ve-case="2"', 'data-ve-case="3"'),
                       self.page.replace(' data-ve-cases="2"', "")):
            self.assertNotEqual(broken, self.page)
            self.assertIn("場合の一覧が図と合っていません", self.messages(broken))
            self.assertEqual(self.messages(broken, motion=False), [])

    def test_a_flow_without_cases_says_so(self):
        page = render_figure(read(flow(lambda f: (without_cases(f), f.update(casesReason=REASON))))[0], REGISTRY).markup
        self.assertIn('data-ve-cases="0"', page)
        self.assertNotIn('class="ve-cases"', page)
        self.assertNotIn(REASON, page)
        self.assertEqual(self.messages(page), [])


class CaseGateTest(unittest.TestCase):
    ASK = ("流れ図 'sec-loop' には分かれ道があります。読み手が選べるように、場合を2〜4件 cases に書いてください（name・way・outcome）。"
           "場合に分けても分かることが増えないなら、理由を casesReason（10〜80字）に書いてください")

    def test_a_fork_without_cases_is_asked_about(self):
        (found,) = findings(flow(without_cases))
        self.assertEqual((found.diagnostic.code, found.diagnostic.message, found.diagnostic.path),
                         ("figure_contract_violation", self.ASK, "figure[sec-loop]"))

    def test_cases_a_reason_or_a_straight_flow_pass(self):
        for change in (None, lambda f: (without_cases(f), f.update(casesReason=REASON)), lambda f: (without_cases(f), straight(f))):
            self.assertEqual(findings(flow(change)), [])

    def test_the_example_needs_only_words(self):
        (found,) = findings(flow(without_cases))
        example = json.loads("{" + found.example + "}")
        self.assertEqual([item["way"] for item in example["cases"]],
                         [["write", "build", "check", "look", "judge", "apply"],
                          ["write", "build", "check", "write", "build", "check", "look", "judge", "apply"]])
        # Pasted without writing the names it is refused, so a hint never reaches a reader.
        self.assertEqual([re.sub(r"（\d+字）", "", m) for m in read(flow(lambda f: f.update(example)))[1]],
                         ["場合1の name は16字以内です。短くしてください", "場合2の name は16字以内です。短くしてください"])
        for name, item in zip(("一度で通る", "検査で落ちる"), example["cases"]):
            item.update(name=name, outcome="見せられる。")
        self.assertEqual(read(flow(lambda f: f.update(example)))[1], [])

    def test_an_example_follows_the_other_branch(self):
        def fork(body):
            body.clear()
            body.update(laneAxis="結果", lanes=["判定", "許可", "拒否"],
                        nodes=[{"id": "ask", "name": "聞く", "lane": "判定"}, {"id": "ok", "name": "進める", "lane": "許可"},
                               {"id": "no", "name": "断る", "lane": "拒否"}],
                        edges=[{"from": "ask", "to": "ok", "kind": "branch", "label": "はい"}, {"from": "ask", "to": "no", "kind": "branch", "label": "いいえ"}])
        (found,) = findings(flow(fork))
        self.assertEqual([item["way"] for item in json.loads("{" + found.example + "}")["cases"]], [["ask", "ok"], ["ask", "no"]])

    def test_no_example_when_there_is_only_one_way(self):
        def lone(body):
            without_cases(body)
            straight(body)
            body["edges"][2].update(kind="branch", label="合格")
        (found,) = findings(flow(lone))
        self.assertEqual(found.example, "")

    def test_an_old_build_path_does_not_ask_for_cases(self):
        self.assertIn("sec-loop", build(document(flow(without_cases))))
        with self.assertRaises(AuthoringError):
            build_explainer.build_document(document(flow(without_cases)), REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS,
                                           document_path="x.html", new_document=True)

    def test_the_command_prints_the_example_under_its_name(self):
        with tempfile.TemporaryDirectory() as folder:
            source, err = Path(folder) / "ir.json", io.StringIO()
            raw = document(flow(without_cases))
            raw["document"]["id"] = "cases"
            source.write_text(json.dumps(raw, ensure_ascii=False, default=str), "utf-8")
            with contextlib.redirect_stderr(err):
                code = build_explainer.main(["--assembly", str(source), "--output", str(Path(folder) / "out.html")])
            self.assertEqual(code, 1)
            self.assertIn("cases の書き換え例（図 'sec-loop' の flow に足す）:\n\"cases\": [", err.getvalue())
            self.assertFalse((Path(folder) / "out.html").exists())


class CaseRepetitionTest(unittest.TestCase):
    def test_case_words_count_as_repetition(self):
        words = "その後、音が小さいままだったとき"
        with self.assertRaises(ContractError) as caught:
            validate_assembly(document(flow(lambda f: f["cases"][0].update(outcome=words)), points_section()))
        self.assertEqual([d.message for d in caught.exception.diagnostics], [f"同じ文が2回出てきます: 「{words}」"])


if __name__ == "__main__":
    unittest.main()
