"""The drawn page is measured when Chrome is there, and nothing at all happens when it is not."""
from __future__ import annotations

import contextlib
import fcntl
import io
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import build_explainer
from conftest import REAL_CHROME
from figure_doc import COMPONENTS, SKILL, TESTS, build, document, mixed
from figure_ir import evidence_section, flow_section, grid_section, kpi_section
from ve_components.diagnostics import RENDER_CHECK_VIOLATION, ContractError, Diagnostic
from ve_components.render_probe import find_chrome, probe_document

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

    def test_older_figures_are_not_judged(self):
        found = self.found((TESTS / "v4-proposal-doc.html").read_text("utf-8"))
        self.assertEqual([m for m in found if m.startswith("図 ")], [])


if __name__ == "__main__":
    unittest.main()
