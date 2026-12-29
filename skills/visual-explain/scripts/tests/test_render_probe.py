"""The drawn page is measured when Chrome is there, and nothing at all happens when it is not."""
from __future__ import annotations

import contextlib
import fcntl
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from html import unescape
from pathlib import Path
from unittest import mock

import build_explainer
from conftest import REAL_CHROME
from figure_doc import COMPONENTS, SKILL, TESTS, build, document, mixed
from figure_ir import (
    evidence_section, flow_section, grid_section, kpi_section, pyramid_section, slope_section, stairs_section, waterfall_section,
)
from ve_components.diagnostics import RENDER_CHECK_VIOLATION, ContractError, Diagnostic
from ve_components.figures.model import FORMS
from ve_components.render_probe import dump_page, find_chrome, probe_document

MIXED = TESTS / "figure-valid-mixed.json"


@contextlib.contextmanager
def one_browser():
    """Parallel workers take turns: several browsers at once can exhaust the memory of a small machine."""
    with open(Path(tempfile.gettempdir()) / f"ve-one-browser-{os.getuid()}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def with_css(html: str, css: str) -> str:
    """The same page with one more rule; only for probing, it is not a valid document."""
    return html.replace("</head>", f"<style>{css}</style></head>", 1)


class SilentProbeTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def fake(self, body: str) -> str:
        path = self.folder / "fake-chrome"
        path.write_text(f"#!/bin/sh\n{body}\n", "utf-8")
        path.chmod(0o755)
        return str(path)

    def run_cli(self) -> tuple[int, str]:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            code = build_explainer.main(["--assembly", str(MIXED), "--output", str(self.folder / "out.html")])
        return code, printed.getvalue()

    def test_no_chrome_is_silent(self):
        self.assertEqual(probe_document("<p>x</p>", chrome=None), [])
        with mock.patch.dict(os.environ, {"VE_CHROME": ""}):
            code, printed = self.run_cli()
        self.assertEqual(code, 0)
        for word in ("Chrome", "chrome", "描画", "測定", "WARN"):
            self.assertNotIn(word, printed)

    def test_missing_chrome_file_is_silent(self):
        self.assertEqual(probe_document("<p>x</p>", chrome=str(self.folder / "nowhere")), [])

    def test_hanging_chrome_is_killed_and_silent(self):
        scratch = self.folder / "tmp"
        scratch.mkdir()
        chrome = self.fake(f"echo $$ > {self.folder}/parent\nsleep 60 &\necho $! > {self.folder}/child\nwait")
        started = time.monotonic()
        with mock.patch.object(tempfile, "tempdir", str(scratch)):
            self.assertEqual(probe_document("<p>x</p>", chrome=chrome, timeout=0.5), [])
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(list(scratch.iterdir()), [])
        self.assert_fakes_stopped()

    def assert_fakes_stopped(self) -> None:
        time.sleep(0.1)
        for name in ("parent", "child"):
            pid = (self.folder / name).read_text().strip()
            state = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
            self.assertTrue(state == "" or state.startswith("Z"), f"{name} is still running: {state}")

    def test_stopping_the_build_stops_the_browser_too(self):
        scratch = self.folder / "tmp"
        scratch.mkdir()
        chrome = self.fake(f"echo $$ > {self.folder}/parent\nsleep 60 &\necho $! > {self.folder}/child\nwait")
        code = f"from ve_components.render_probe import probe_document; probe_document('<p>x</p>', chrome={chrome!r})"
        process = subprocess.Popen([sys.executable, "-c", code], cwd=SKILL / "scripts",
                                   env={**os.environ, "TMPDIR": str(scratch)})
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not (self.folder / "child").exists():
            time.sleep(0.05)
        time.sleep(0.1)
        process.send_signal(signal.SIGTERM)
        self.assertNotEqual(process.wait(timeout=10), 0)
        self.assert_fakes_stopped()
        self.assertEqual(list(scratch.iterdir()), [])

    def test_garbage_output_is_silent(self):
        for body in ("echo garbage", "echo '<pre id=\"ve-probe-result\">{not json</pre>'",
                     "echo '<pre id=\"ve-probe-result\">[1, {\"kind\": \"new\"}]</pre>'", "printf '\\377\\376'"):
            with self.subTest(body=body):
                self.assertEqual(probe_document("<p>x</p>", chrome=self.fake(body)), [])

    def test_nonzero_exit_is_silent(self):
        body = "echo '<pre id=\"ve-probe-result\">[{\"kind\":\"scroll\",\"width\":390,\"theme\":\"light\"}]</pre>'\nexit 1"
        self.assertEqual(probe_document("<p>x</p>", chrome=self.fake(body)), [])

    def test_empty_ve_chrome_disables_the_search(self):
        with mock.patch.dict(os.environ, {"VE_CHROME": ""}):
            self.assertIsNone(find_chrome())
        with mock.patch.dict(os.environ, {"VE_CHROME": "/some/where"}):
            self.assertEqual(find_chrome(), "/some/where")

    def test_probe_code_never_reaches_the_output_file(self):
        with one_browser(), mock.patch.dict(os.environ, {"VE_CHROME": REAL_CHROME or ""}):
            self.assertEqual(self.run_cli()[0], 0)
        self.assertNotIn("ve-probe", (self.folder / "out.html").read_text("utf-8"))

    def test_a_finding_stops_the_build_and_writes_nothing(self):
        paths = build_explainer.BuildPaths(SKILL / "assets" / "skeleton.html", COMPONENTS / "registry.json",
                                           COMPONENTS, self.folder / "out.html")
        found = [Diagnostic(RENDER_CHECK_VIOLATION, "重なっています")]
        with mock.patch.object(build_explainer, "probe_document", return_value=found):
            with self.assertRaises(ContractError) as caught:
                build_explainer.build_to_path(mixed(), paths)
        self.assertEqual(caught.exception.codes, {RENDER_CHECK_VIOLATION})
        self.assertFalse((self.folder / "out.html").exists())


@unittest.skipUnless(REAL_CHROME, "Chrome is not installed")
class DrawnPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.flow = build(document(flow_section()))

    def found(self, html: str) -> list[str]:
        with one_browser():
            diagnostics = probe_document(html, chrome=REAL_CHROME)
        self.assertLessEqual({d.code for d in diagnostics}, {RENDER_CHECK_VIOLATION})
        return [d.message for d in diagnostics]

    def assertFinds(self, css: str, *parts: str) -> None:
        found = self.found(with_css(self.flow, css))
        self.assertTrue(any(all(part in m for part in parts) for m in found), found)

    def test_mixed_document_is_clean(self):
        self.assertEqual(self.found(build(mixed())), [])

    def test_a_number_on_the_corner_of_a_box_is_judged_by_its_disc(self):
        markers = [{"n": 1, "target": "ear"}, {"n": 2, "target": "gate"}]
        section = grid_section()
        section["grid-diagram"]["markers"] = markers
        raw = document(section, evidence_section())
        raw["sections"][0]["overview"] = {"section": "sec-map", "markers": [
            {"n": 1, "label": "根拠", "target": "sec-why"}, {"n": 2, "label": "限界", "target": "sec-closing"}]}
        html = build(raw)
        self.assertEqual(self.found(html), [])
        found = self.found(with_css(html, ".ve-fig-disc-number { font-size: 40px; }"))
        self.assertTrue(any("「1」" in m and "縁に重なっています" in m for m in found), found)

    def test_text_in_the_colour_of_its_background_is_found(self):
        self.assertFinds(".ve-fig-name { fill: var(--dg-primary) !important; }",
                         "図 'sec-loop' の文字「IRを書く」が背景に溶けています", "明暗比 1.0")

    def test_a_unit_is_measured_apart_from_its_number(self):
        page = build(document(kpi_section()))
        self.assertEqual(self.found(page), [])
        for css, part in (("[data-ve-figure] tspan { fill: var(--bg) !important; }", "「%」が背景に溶けています"),
                          (".ve-fig-value { transform: translateY(-3rem); }", "「試験の合格率」と「94」が重なっています")):
            found = self.found(with_css(page, css))
            self.assertTrue(any(part in message for message in found), found)

    def test_dark_only_problem_names_the_condition(self):
        css = ':root[data-theme="dark"] .ve-fig-back { fill: #222 !important; }'
        self.assertFinds(css, "「不合格」", "ダーク")
        self.assertFalse([m for m in self.found(with_css(self.flow, css)) if "ライト" in m])

    def test_overlapping_text_is_found(self):
        self.assertFinds(".ve-fig-lane { transform: translateY(-77px); }", "重なっています")

    def test_text_outside_the_figure_is_found(self):
        self.assertFinds(".ve-fig-lane { transform: translateX(-90px); }", "図の外にはみ出しています")

    def test_text_crossing_a_box_is_found(self):
        self.assertFinds(".ve-fig-name { font-size: 40px; }", "縁に重なっています")

    def test_too_wide_element_is_found(self):
        self.assertFinds("h1 { width: 2000px; }", "横にスクロールします")

    def test_a_figure_that_does_not_fit_the_screen_is_reported(self):
        source = "月次の集計表から、部署ごとの件数と待ち時間を抜き出したもの"
        found = self.found(build(document(flow_section(sources=[source] * 20))))
        self.assertEqual(found, ["図 'sec-loop' が「見せる」の1画面（1280×720）に収まりません（見せる・ライト / 見せる・ダーク）。"
                                 "見出しか出典を短くするか、図を分けてください"])

    def test_the_largest_flow_with_a_source_fits_the_screen(self):
        full = json.loads((TESTS / "figure-limit-flow-full.json").read_text("utf-8"))
        full["sources"] = ["窓口の受付手順書"]
        full["details"] = [{"heading": "審査の細かい基準", "body": "<p>上限額は年収の三割まで。</p>"}]
        self.assertEqual(self.found(build(document(full))), [])

    def test_a_problem_only_seen_while_presenting_names_the_condition(self):
        self.assertFinds(".ve-showing .ve-fig-name { fill: var(--dg-primary) !important; }", "背景に溶けています", "見せる・ライト")

    def test_older_figures_are_not_judged(self):
        found = self.found((TESTS / "v4-proposal-doc.html").read_text("utf-8"))
        self.assertEqual([m for m in found if m.startswith("図 ")], [])

    def test_a_document_without_presenting_is_not_presented(self):
        self.assertEqual(self.found((TESTS / "figure-phase3-doc.html").read_text("utf-8")), [])


# Runs in a throwaway page: opens the document at one width and hands it to a script that plays the reader.
_READER = """
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const results = await Promise.all(WIDTHS.map(async (width) => {
    const frame = document.createElement("iframe");
    frame.style.cssText = `width:${width}px;height:720px;border:0`;
    const loaded = new Promise((done) => frame.addEventListener("load", done, { once: true }));
    frame.srcdoc = DOCUMENT;
    document.body.append(frame);
    await loaded;
    const view = frame.contentWindow, doc = view.document;
    const $ = (query, from = doc) => from.querySelector(query);
    const $$ = (query, from = doc) => Array.from(from.querySelectorAll(query));
    const seen = (el) => el.getClientRects().length > 0;
    // Parts of the pictures in sight that a reader could not see in full.
    const missing = () => $$("[data-ve-step]").filter(seen).filter((el) => {
      const style = view.getComputedStyle(el);
      return style.opacity !== "1" || !["none", "matrix(1, 0, 0, 1, 0, 0)"].includes(style.transform);
    }).length;
    const left = () => $$(".ve-wait, .ve-dot").length;
    const press = (key, on = doc.body) => on.dispatchEvent(new view.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
    const screen = () => $(".ve-bar output").textContent;
    const [reading, showing] = $$(".ve-mode button");
    const [previous, next] = $$(".ve-bar button");
    try { return await (async () => { SCRIPT })(); } catch (error) { return `${error}\\n${error.stack}`; }
  }));
  const report = document.createElement("pre");
  report.id = "reader-result";
  report.textContent = JSON.stringify(results);
  document.body.replaceChildren(report);
})();
"""


# Skipped time brings timers but no frames, so frames come from a timer and a change of style is seen at once.
_NO_FRAMES = ("<script>window.requestAnimationFrame = (act) => setTimeout(() => act(performance.now()), 16);</script>"
              "<style>* { transition: none !important; }</style>")


@unittest.skipUnless(REAL_CHROME, "Chrome is not installed")
class MotionInChromeTest(unittest.TestCase):
    """What a reader is left with after playing, choosing, presenting and cutting in."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.flow = build(document(flow_section(), evidence_section()))

    def read(self, html: str, script: str, *, widths=(1280, 390), seconds: int = 20, flags=()) -> list:
        source = json.dumps(html.replace("<head>", f"<head>{_NO_FRAMES}", 1)).replace("<", "\\u003c")
        code = _READER.replace("WIDTHS", json.dumps(list(widths)), 1).replace("SCRIPT", script, 1)
        page = (f'<!doctype html><meta charset="utf-8"><body><script>const DOCUMENT = {source};</script>'
                f"<script>{code}</script></body>")
        with one_browser():
            dumped = dump_page(REAL_CHROME, page, 60, (f"--virtual-time-budget={seconds * 1000}", *flags))
        found = re.search(r'<pre id="reader-result">(.*?)</pre>', dumped, re.DOTALL)
        self.assertIsNotNone(found, "the page did not finish")
        return json.loads(unescape(found.group(1)))

    def test_every_part_is_back_after_playing(self):
        raw = mixed()
        raw["sections"][-1:-1] = [kpi_section(), slope_section(), waterfall_section(), stairs_section(), pyramid_section()]
        for result in self.read(build(raw), """
            const out = {};
            for (const figure of $$("figure[data-ve-figure]")) {
              $(".ve-play", figure.parentElement).click();
              await wait(500);
              const during = missing();
              await wait(5500);
              out[figure.dataset.veFigure] = [during > 0, missing(), left()];
            }
            return out;
        """, seconds=120):
            self.assertEqual(set(result), set(FORMS), result)
            self.assertEqual({form: seen for form, seen in result.items() if seen != [True, 0, 0]}, {})

    def test_the_numbered_list_under_a_tall_flow_is_not_cut_by_the_bar(self):
        flow = json.loads((TESTS / "figure-limit-flow-full.json").read_text("utf-8"))
        flow["claim"] = "書類の不備だけが申込者へ戻される"
        flow["sources"] = ["窓口の受付手順書"]
        raw = document(flow)
        raw["sections"][0]["overview"] = {"section": flow["id"], "markers": [{"n": 1, "label": "受付の流れ", "target": flow["id"]}]}
        [room] = self.read(build(raw), """
            showing.click();
            next.click();
            await wait(300);
            return $(".ve-bar").getBoundingClientRect().top - $(".ve-now .overview-markers").getBoundingClientRect().bottom;
        """, widths=(1280,))
        self.assertGreaterEqual(room, 0)

    def test_nothing_stays_hidden_when_interrupted(self):
        for result in self.read(self.flow, """
            const out = {};
            const play = $("#sec-loop .ve-play"), cases = $$("#sec-loop .ve-case-row button");
            const cut = async (name, act) => {
              play.click();
              await wait(1200);
              const during = left();
              act();
              await wait(600);
              out[name] = [during > 0, left()];
            };
            await cut("another figure", () => $("#sec-why .ve-play").click());
            await wait(6000);
            await cut("the same case twice", () => { cases[0].click(); cases[0].click(); });
            await cut("presenting", () => showing.click());
            next.click();
            await cut("the next screen", () => next.click());
            previous.click();
            await cut("reading again", () => reading.click());
            await cut("printing", () => view.dispatchEvent(new view.Event("beforeprint")));
            cases[1].click();
            await wait(700);
            out["a mark on its way"] = [left() === 1];
            play.click();
            await wait(6000);
            out["everything back"] = [missing(), left()];
            return out;
        """, seconds=60):
            self.assertEqual(result.pop("another figure")[0], True)
            self.assertEqual(result.pop("a mark on its way"), [True])
            self.assertEqual(result.pop("everything back"), [0, 0])
            self.assertEqual({name: seen for name, seen in result.items() if seen != [True, 0]}, {})

    def test_a_new_width_ends_the_motion_of_the_picture_it_hides(self):
        page = build(document(waterfall_section()))
        self.assertEqual(self.read(page, """
            $(".ve-play").click();
            await wait(900);
            const during = left();
            frame.style.width = width === 1280 ? "390px" : "1280px";
            view.dispatchEvent(new view.Event("resize"));   // sent with a frame, and there are none here
            return [during > 0, left(), missing()];
        """), [[True, 0, 0]] * 2)

    def test_a_case_leaves_exactly_its_way(self):
        for result in self.read(self.flow, """
            const cases = $$("#sec-loop .ve-case-row button");
            const state = () => ({
              bright: $$("#sec-loop [data-ve-step]").filter(seen).filter((el) => view.getComputedStyle(el).opacity === "1")
                .map((el) => el.dataset.veBox || el.dataset.veLine || `言葉 ${el.dataset.veFor}`).sort(),
              said: $$("#sec-loop .ve-case-said > * , #sec-loop .ve-case-said li").filter(seen).map((el) => el.textContent.trim()),
              pressed: cases.map((button) => button.getAttribute("aria-pressed")), left: left(), missing: missing(),
            });
            cases[0].click();
            await wait(15000);
            const chosen = state();
            cases[0].click();
            await wait(600);
            return [chosen, state()];
        """, seconds=30):
            chosen, whole = result
            way = ["write", "build", "check", "look", "judge", "apply"]
            self.assertEqual(chosen["bright"], sorted([*way, *(f"{a}→{b}" for a, b in zip(way, way[1:])), "言葉 check→look"]))
            self.assertEqual(chosen["said"][-1], "一度で通る 作り直しなしで、判断まで進む。")
            self.assertEqual((chosen["pressed"], chosen["left"]), (["true", "false"], 0))
            self.assertEqual(whole["said"][-1], "場合を選ぶと、通る道だけが残ります。もう一度押すと全体に戻ります。")
            self.assertEqual((whole["pressed"], whole["missing"], whole["left"]), (["false", "false"], 0, 0))

    def test_arrow_keys_stay_with_the_question_card(self):
        page = (SKILL / "examples" / "example-proposal.html").read_text("utf-8")
        self.assertEqual(self.read(page, """
            showing.click();
            while (!$(".ve-now [role=radio]")) next.click();
            const here = screen(), seenThere = [];
            for (const owner of [$(".ve-now [role=radio]"), $(".ve-now textarea")]) { press("ArrowRight", owner); seenThere.push(screen() === here); }
            press("ArrowRight");
            seenThere.push(screen() !== here);
            press("ArrowLeft");
            seenThere.push(screen() === here);
            press("Escape");
            return [...seenThere, doc.body.classList.contains("ve-showing")];
        """), [[True, True, True, True, False]] * 2)

    def test_an_unfinished_note_survives_the_next_screen(self):
        self.assertEqual(self.read(self.flow, """
            showing.click();
            next.click();
            const here = screen();
            press("Enter", $(".ve-now h2"));
            $(".ve-now .review-note").value = "書きかけ";
            press("ArrowRight");
            const stayed = screen() === here;
            next.click();
            const hidden = !seen($(".review-note"));
            previous.click();
            return [stayed, hidden, seen($(".review-note")), $(".review-note").value];
        """), [[True, True, True, "書きかけ"]] * 2)

    def test_print_shows_everything(self):
        # The command line cannot print and look, so the page is told that its screen is paper.
        paper = self.flow.replace("@media screen", "@media not all").replace("@media print", "@media all")
        self.assertEqual(self.read(paper, """
            showing.click();
            next.click();
            $("#sec-loop .ve-case-row button").click();
            await wait(300);
            $("#sec-loop .ve-play").click();
            await wait(600);
            return [$$("main > section").filter((el) => !seen(el)).length, missing(), $$(".ve-cases > li").filter(seen).length,
                    $$(".ve-bar, .ve-mode, .ve-play, .ve-case-row, .ve-case-hint").filter(seen).length];
        """), [[0, 0, 2, 0]] * 2)

    def test_the_play_button_stands_beside_the_heading(self):
        flow = json.loads((TESTS / "figure-limit-flow-full.json").read_text("utf-8"))
        for result in self.read(build(document(flow, evidence_section())), """
            const beside = () => $$(".ve-play").filter(seen).map((play) => {
              const section = play.parentElement, at = play.getBoundingClientRect();
              const heading = $(":scope > h2", section);
              return !!heading && Math.abs(at.top - heading.getBoundingClientRect().top) < 1
                && Math.abs(at.right - section.getBoundingClientRect().right) < 1
                && heading.getBoundingClientRect().right <= at.left;
            });
            const whileReading = beside();
            showing.click();
            next.click();
            return [whileReading, beside()];
        """):
            self.assertEqual(result, [[True, True], [True]])

    def test_a_short_screen_does_not_scroll(self):
        self.assertEqual(self.read(self.flow, """
            showing.click();
            return doc.documentElement.scrollHeight - view.innerHeight;
        """), [0, 0])

    def test_reduced_motion_has_no_play_button(self):
        self.assertEqual(self.read(self.flow, """
            const button = $("#sec-loop .ve-case-row button");
            button.click();
            await wait(100);
            return [$$(".ve-play").length, left(), button.getAttribute("aria-pressed"), $$("svg.ve-pick").length];
        """, flags=("--force-prefers-reduced-motion",)), [[0, 0, "true", 1]] * 2)

    def test_presenting_opens_and_closes_where_the_reader_is(self):
        self.assertEqual(self.read(self.flow, """
            const opened = doc.body.classList.contains("ve-showing");
            $("#sec-why").scrollIntoView();
            showing.click();
            const inside = $(".ve-now").id, one = $$("main > section").filter(seen).length;
            press("ArrowLeft");
            reading.click();
            return [opened, inside, one, Math.abs($("#sec-loop").getBoundingClientRect().top) < 2];
        """), [[False, "sec-why", 1, True]] * 2)


HEADING, PICTURE, LAST_BOX = "1 0 1", "0 1 1", "0 1 0"
_MARKS = """<style>
  section, figure { print-color-adjust: exact; }
  [data-ve-section-kind="figure"] > h2 { background: #f0f !important; }
  [data-ve-figure] svg { background: #0ff !important; }
  [data-ve-box="apply"] .ve-fig-box { fill: #0f0 !important; }
</style></head>"""
_PRESENTING = """<script>
  document.querySelector('.ve-mode button:last-child').click();
  document.querySelector('.ve-case-row button').click();
</script></body>"""


def print_page(html: str) -> bytes:
    """What the real print of Chrome makes of a document."""
    with one_browser(), tempfile.TemporaryDirectory(prefix="ve-print-", ignore_cleanup_errors=True) as folder:
        page, paper = Path(folder) / "page.html", Path(folder) / "paper.pdf"
        page.write_text(html, "utf-8")
        subprocess.run([REAL_CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={folder}/profile",
                        "--no-pdf-header-footer", f"--print-to-pdf={paper}", page.as_uri()],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True)
        return paper.read_bytes()


def _page_contents(pdf: bytes) -> list[str]:
    """The drawing instructions of every page, in order."""
    objects = {int(m[1]): m[2] for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", pdf, re.DOTALL)}
    contents = [int(re.search(rb"/Contents (\d+)", body)[1]) for _, body in sorted(objects.items()) if b"/Type /Page\n" in body]
    return [zlib.decompressobj().decompress(re.split(rb"stream\r?\n", objects[n], maxsplit=1)[1]).decode("latin-1") for n in contents]


def painted(pdf: bytes, colour: str) -> list[tuple[int, list[float], list[float]]]:
    """Every shape filled with a colour: its page, its whole extent, and the part no clip cuts away."""
    found = []
    for number, content in enumerate(_page_contents(pdf), 1):
        matrix, clip, fill = [1, 0, 0, 1, 0, 0], [-1e9, -1e9, 1e9, 1e9], ""
        saved, args, path, clips = [], [], [], False
        for token in content.split():
            if re.fullmatch(r"[-+]?[\d.]+", token):
                args.append(token)
                continue
            values, m = [float(arg) for arg in args], matrix
            if token == "q":
                saved.append((matrix, clip, fill))
            elif token == "Q":
                matrix, clip, fill = saved.pop()
            elif token == "cm":
                a, b, c, d, e, f = values
                matrix = [a * m[0] + b * m[2], a * m[1] + b * m[3], c * m[0] + d * m[2], c * m[1] + d * m[3],
                          e * m[0] + f * m[2] + m[4], e * m[1] + f * m[3] + m[5]]
            elif token == "rg":
                fill = " ".join(args)
            elif token in ("m", "l", "c", "v", "y", "re"):
                if token == "re":
                    x, y, width, height = values
                    values = [x, y, x + width, y + height]
                path += [(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x, y in zip(values[::2], values[1::2])]
            elif token in ("W", "W*"):
                clips = True
            elif token in ("f", "f*", "n", "S", "B"):
                if path:
                    xs, ys = zip(*path)
                    whole = [min(xs), min(ys), max(xs), max(ys)]
                    left = [max(whole[0], clip[0]), max(whole[1], clip[1]), min(whole[2], clip[2]), min(whole[3], clip[3])]
                    if clips:
                        clip = left
                    elif token in ("f", "f*") and fill == colour and left[0] < left[2] and left[1] < left[3]:
                        found.append((number, whole, left))
                path, clips = [], False
            args = []
    return found


@unittest.skipUnless(REAL_CHROME, "Chrome is not installed")
class PaperTest(unittest.TestCase):
    """The real print: every picture is whole, on one page, and right under its heading."""

    @classmethod
    def setUpClass(cls) -> None:
        raw = mixed()
        raw["sections"][-1:-1] = [kpi_section(), slope_section(), waterfall_section(), stairs_section(), pyramid_section()]
        cls.figures = sum(section["kind"] in ("figure", "points") for section in raw["sections"])
        marked = build(raw).replace("</head>", _MARKS, 1)
        cls.papers = {"読む": print_page(marked), "見せる": print_page(marked.replace("</body>", _PRESENTING, 1))}

    def assertWhole(self, shapes: list) -> None:
        for page, whole, left in shapes:
            for a, b in zip(whole, left):
                self.assertAlmostEqual(a, b, delta=1, msg=f"cut on page {page}")

    def test_every_picture_is_whole_and_under_its_heading(self):
        for state, paper in self.papers.items():
            with self.subTest(state=state):
                headings, pictures = painted(paper, HEADING), painted(paper, PICTURE)
                self.assertEqual((len(headings), len(pictures)), (self.figures, self.figures))
                self.assertEqual([page for page, *_ in headings], [page for page, *_ in pictures])
                self.assertWhole(pictures)

    def test_the_last_box_of_a_flow_is_on_paper(self):
        for state, paper in self.papers.items():
            with self.subTest(state=state):
                boxes = painted(paper, LAST_BOX)
                self.assertEqual(len(boxes), 1)
                self.assertWhole(boxes)


if __name__ == "__main__":
    unittest.main()
