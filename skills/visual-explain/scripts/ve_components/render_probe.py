"""Measure the drawn page with Chrome when the machine has one.

The document is copied into a throwaway page that opens it at two widths and one
screen at a time, in two themes. Anything short of a clean measurement (no browser, a crash, a
timeout, unreadable output) means "nothing to say": this check only ever adds
findings, it never becomes a requirement.
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from .diagnostics import RENDER_CHECK_VIOLATION, Diagnostic

TIMEOUT_SECONDS = 15.0
_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
_MAC_PATHS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Chromium.app/Contents/MacOS/Chromium")
_FLAGS = ("--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
          "--disable-extensions", "--disable-background-networking", "--disable-sync", "--window-size=1280,900",
          "--virtual-time-budget=4000", "--dump-dom")
_RESULT_RE = re.compile(r'<pre id="ve-probe-result">(.*?)</pre>', re.DOTALL)
_THEMES = {"light": "ライト", "dark": "ダーク"}
_NOT_YOURS = "配色は書き手には直せません。この診断をそのまま報告してください"
_MESSAGES = {
    "overlap": "図 '{figure}' の文字「{text}」と「{other}」が重なっています（{seen}）。どちらかを短くするか、図を分けてください",
    "edge": "図 '{figure}' の文字「{text}」が箱か棒の縁に重なっています（{seen}）。短くするか、言い換えてください",
    "outside": "図 '{figure}' の文字「{text}」が図の外にはみ出しています（{seen}）。短くするか、図を分けてください",
    "contrast": "図 '{figure}' の文字「{text}」が背景に溶けています（明暗比 {ratio:.1f}、{seen}）。" + _NOT_YOURS,
    "tall": "図 '{figure}' が「見せる」の1画面（1280×720）に収まりません（{seen}）。見出しか出典を短くするか、図を分けてください",
    "scroll": "資料全体が横にスクロールします（{seen}）。はみ出しているのは '{figure}' の <{tag}> です。"
              "長い英数字や表を短くするか、分けてください",
}


def find_chrome() -> str | None:
    """The browser to use: VE_CHROME when set (empty means none), else a well-known one."""
    chosen = os.environ.get("VE_CHROME")
    if chosen is not None:
        return chosen or None
    found = next((path for name in _NAMES if (path := shutil.which(name))), None)
    return found or next((path for path in _MAC_PATHS if os.access(path, os.X_OK)), None)


def _probe_page(document: str) -> str:
    # "<" is escaped so the document can never close the script it travels in.
    source = json.dumps(document).replace("<", "\\u003c")
    script = Path(__file__).with_name("render_probe.js").read_text("utf-8")
    return (f'<!doctype html><meta charset="utf-8"><body><script>const PROBED_DOCUMENT = {source};</script>'
            f"<script>{script}</script></body>")


def _stop(process: subprocess.Popen) -> None:
    """Chrome starts helpers of its own, so the whole group goes."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
    except OSError:
        pass


@contextmanager
def _stoppable():
    """Let a plain "terminate" unwind the stack, so a stopped build leaves no browser behind."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    before = signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, before)


def dump_page(chrome: str, page_html: str, timeout: float, flags: tuple[str, ...] = ()) -> str:
    """The finished DOM of a throwaway page, or an empty string; a later flag wins over an earlier one."""
    with _stoppable(), tempfile.TemporaryDirectory(prefix="ve-probe-", ignore_cleanup_errors=True) as folder:
        page = Path(folder) / "probe.html"
        page.write_text(page_html, "utf-8")
        process = subprocess.Popen(
            [chrome, *_FLAGS, *flags, f"--user-data-dir={folder}/profile", page.as_uri()],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            output = b""
        finally:
            _stop(process)
            process.communicate()
    return output.decode("utf-8", "replace") if process.returncode == 0 else ""


def _diagnostics(findings: list[dict]) -> list[Diagnostic]:
    """One diagnostic per problem, naming every condition it was seen in."""
    seen: dict[tuple, list[dict]] = {}
    for finding in findings:
        key = tuple(finding.get(name, "") for name in ("kind", "figure", "text", "other"))
        seen.setdefault(key, []).append(finding)
    diagnostics = []
    for (kind, figure, _text, _other), group in seen.items():
        worst = min(group, key=lambda f: f.get("ratio", 0))
        conditions = " / ".join(dict.fromkeys(
            f"{'見せる' if f.get('show') else '幅' + str(f['width'])}・{_THEMES[f['theme']]}" for f in group))
        diagnostics.append(Diagnostic(RENDER_CHECK_VIOLATION, _MESSAGES[kind].format(**{**worst, "seen": conditions}),
                                      f"figure[{figure}]" if figure else "document"))
    return diagnostics


def probe_document(document: str, *, chrome: str | None, timeout: float = TIMEOUT_SECONDS) -> list[Diagnostic]:
    """Everything a reader would see go wrong; empty when all is well or nothing could be measured."""
    if chrome is None:
        return []
    try:
        result = _RESULT_RE.search(dump_page(chrome, _probe_page(document), timeout))
        return _diagnostics(json.loads(html.unescape(result.group(1)))) if result else []
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
