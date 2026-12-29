"""Safety and skeleton layer of the four-layer component checker.

This module never executes scripts and never uses an HTML-repair parser that
could normalize unsafe input before validation. It enforces: exactly three
controlled marker pairs in order, byte-identical fixed regions outside the
controlled bodies, existing-rule content safety inside the content slot, and
trusted/allowlisted/hash-verified controlled assets. When ``expected`` is
provided (Task 7), manifest-to-DOM comparisons are added on top of these.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from .diagnostics import (
    ARTIFACT_SEMANTIC_MISMATCH,
    ASK_CONTRACT_VIOLATION,
    EVIDENCE_MAP_STRUCTURE_VIOLATION,
    FIXED_REGION_MISMATCH,
    FORBIDDEN_CONTENT_MARKUP,
    GRID_DIAGRAM_STRUCTURE_VIOLATION,
    INVALID_CONTROLLED_ASSET,
    MISSING_CONTROLLED_MARKER,
    MISSING_PROVENANCE,
    NOTATION_CERTAINTY_VOCABULARY,
    NOTATION_EMPHASIS_LIMIT,
    NOTATION_HIGHLIGHT_LIMIT,
    RENDERER_SVG_VIOLATION,
    SLOPE_STRUCTURE_VIOLATION,
    BARS_WIDTH_CLASSES,
    KPI_ITEM_LIMIT,
    KPI_STRUCTURE_VIOLATION,
    Diagnostic,
)
from .figures.checks import FIGURE_ASSET_OWNER, FIGURE_FORMS, FIGURE_VERSION, check_figures, check_thumb
from .grid_layout import MAX_GRID, MAX_THUMB_GRID, viewbox as grid_viewbox
from .validation import VOCABULARY, scan_author_markup_bans

_COMPAT_SOURCES = set(VOCABULARY["compatibility"]["sources"])
_COMPAT_REASONS = set(VOCABULARY["compatibility"]["reasons"])
_COMPONENTS = set(VOCABULARY["components"])
_SECTION_TAG_RE = re.compile(r"<section\b([^>]*)>")
_ATTR_RE = lambda name: re.compile(name + r'="([^"]*)"')

RENDERER_SVG_ALLOWLIST = frozenset({"slope@2", "waterfall@2", "grid-diagram@2"})

_SVG_ALLOWED_TAGS = frozenset({"svg", "g", "line", "circle", "text", "title", "desc", "rect"})
_SVG_ATTR_ALLOWLIST = {
    "svg": frozenset({"id", "class", "viewBox", "preserveAspectRatio", "role", "aria-label", "aria-describedby"}),
    "g": frozenset({"class", "data-ve-semantic-id", "data-ve-takeaway"}),
    "line": frozenset({"class", "x1", "y1", "x2", "y2"}),
    "circle": frozenset({"class", "cx", "cy", "r", "data-ve-semantic-id", "data-ve-takeaway"}),
    "text": frozenset({"class", "x", "y", "text-anchor"}),
    "rect": frozenset({"class", "x", "y", "width", "height"}),
    "title": frozenset(),
    "desc": frozenset(),
}
_SVG_INT_COORD_RE = re.compile(r"^-?[0-9]+$")
_SVG_R_RE = re.compile(r"^[0-9]+$")
_RENDERER_SVG_VIEWBOX = {
    "slope@2": "0 0 600 220",
    "waterfall@2": "0 0 640 360",
}
_SVG_PRESERVE_EXACT = "xMidYMid meet"
_SVG_TEXT_ANCHOR = frozenset({"start", "middle", "end"})
_SVG_OPEN_RE = re.compile(r"<svg\b([^>]*)>", re.IGNORECASE)
# grid-diagram declares its grid on the figure; the checker derives the viewBox from it.
_GRID_ATTR_RE = re.compile(r'\bdata-ve-grid="([1-9][0-9]*)x([1-9][0-9]*)"')
_THUMB_FIGURE_RE = re.compile(r"<figure\b([^>]*\bdata-ve-thumb\b[^>]*)>(.*?)</figure>", re.DOTALL)
_WRAPPER_SECTION_RE = re.compile(
    r'<section\b([^>]*)data-ve-section-kind="([^"]+)"([^>]*)>(.*?)</section>',
    re.DOTALL,
)

STYLES_BEGIN = "<!-- VE-CONTROLLED:COMPONENT-STYLES:BEGIN -->"
STYLES_END = "<!-- VE-CONTROLLED:COMPONENT-STYLES:END -->"
CONTENT_BEGIN = "<!-- VE-CONTROLLED:CONTENT:BEGIN -->"
CONTENT_END = "<!-- VE-CONTROLLED:CONTENT:END -->"
SCRIPTS_BEGIN = "<!-- VE-CONTROLLED:COMPONENT-SCRIPTS:BEGIN -->"
SCRIPTS_END = "<!-- VE-CONTROLLED:COMPONENT-SCRIPTS:END -->"

TITLE_BEGIN = "<!-- TITLE:BEGIN -->"
TITLE_END = "<!-- TITLE:END -->"

# (name, begin, end) in required document order.
CONTROLLED_SLOTS = (
    ("styles", STYLES_BEGIN, STYLES_END),
    ("content", CONTENT_BEGIN, CONTENT_END),
    ("scripts", SCRIPTS_BEGIN, SCRIPTS_END),
)

# Bodies normalized away before the fixed-region comparison.
_NORMALIZE_PAIRS = (
    (TITLE_BEGIN, TITLE_END),
    (STYLES_BEGIN, STYLES_END),
    (CONTENT_BEGIN, CONTENT_END),
    (SCRIPTS_BEGIN, SCRIPTS_END),
)

FORBIDDEN_CONTENT_TAGS = {"style", "script", "link", "base", "iframe", "object", "embed", "meta", "form"}


def is_component_document(text: str) -> bool:
    return ("VE-CONTROLLED:" in text or "data-ve-component" in text
            or "data-ve-section-kind" in text)


def extract_controlled_slots(text: str) -> tuple[dict[str, str], list[Diagnostic]]:
    """Return each controlled slot body, requiring one ordered pair per slot."""
    diagnostics: list[Diagnostic] = []
    slots: dict[str, str] = {}
    positions: list[int] = []
    for name, begin, end in CONTROLLED_SLOTS:
        if text.count(begin) != 1 or text.count(end) != 1:
            diagnostics.append(Diagnostic(MISSING_CONTROLLED_MARKER,
                                          f"{name} スロットの BEGIN/END マーカーは各1個必要です"))
            continue
        b = text.index(begin)
        e = text.index(end)
        if b + len(begin) > e:
            diagnostics.append(Diagnostic(MISSING_CONTROLLED_MARKER, f"{name} スロットのマーカー順序が不正です"))
            continue
        slots[name] = text[b + len(begin):e]
        positions.append(b)
    if len(positions) == len(CONTROLLED_SLOTS) and positions != sorted(positions):
        diagnostics.append(Diagnostic(MISSING_CONTROLLED_MARKER,
                                      "制御スロットは styles→content→scripts の順で並べてください"))
    return slots, diagnostics


def _blank_between(text: str, begin: str, end: str) -> str:
    if text.count(begin) != 1 or text.count(end) != 1:
        return text
    b = text.index(begin) + len(begin)
    e = text.index(end)
    if b > e:
        return text
    return text[:b] + text[e:]


def normalized_fixed_regions(candidate: str, skeleton: str) -> list[Diagnostic]:
    """Every byte outside the controlled/title bodies must match the skeleton."""
    cand = candidate
    skel = skeleton
    for begin, end in _NORMALIZE_PAIRS:
        cand = _blank_between(cand, begin, end)
        skel = _blank_between(skel, begin, end)
    if cand != skel:
        return [Diagnostic(FIXED_REGION_MISMATCH, "固定領域が skeleton.html と一致しません")]
    return []


_HREF_HTTPS_OR_ANCHOR_MSG = "外部リンクは https の絶対 URL か # アンカーだけ使えます"


def _is_absolute_https(url: str) -> bool:
    """True when url is an absolute https: URL with a non-empty hostname.

    Malformed https URLs that make ``urlsplit`` / ``.hostname`` / ``.port`` raise
    ``ValueError`` (e.g. broken IPv6 brackets, fullwidth ``＠`` in netloc,
    non-integer or out-of-range port) return False so callers emit the standard
    href diagnostic instead of crashing or accepting an unusable absolute URL.
    """
    from urllib.parse import urlsplit

    if not url.lower().startswith("https://"):
        return False
    try:
        parsed = urlsplit(url)
        if not parsed.hostname:
            return False
        # Access .port to reject :bad / :99999 etc. (raises ValueError).
        _ = parsed.port
        return True
    except ValueError:
        return False


class _ContentSafetyParser(HTMLParser):
    def __init__(self, *, href_policy: str = "https_or_anchor") -> None:
        super().__init__(convert_charrefs=True)
        self.diagnostics: list[Diagnostic] = []
        # "https_or_anchor": narrative / typed / final — https absolute + # only.
        # "legacy_no_external": compatibility — reject all external http(s)/protocol-relative.
        self.href_policy = href_policy
        self._open_anchors = 0

    def _check_src(self, v: str) -> None:
        scheme = v.split(":", 1)[0].lower() if ":" in v.split("/", 1)[0] else ""
        if v.startswith("//") or v.lower().startswith(("http://", "https://")):
            self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"外部参照は禁止です: {v}"))
        elif scheme not in {"", "file"} and not v.startswith("#"):
            self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"許可されない URL スキームです: {v}"))

    def _check_href(self, v: str) -> None:
        if self.href_policy == "legacy_no_external":
            scheme = v.split(":", 1)[0].lower() if ":" in v.split("/", 1)[0] else ""
            if v.startswith("//") or v.lower().startswith(("http://", "https://")):
                self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"外部参照は禁止です: {v}"))
            elif scheme not in {"", "file"} and not v.startswith("#"):
                self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"許可されない URL スキームです: {v}"))
            return
        # https_or_anchor (default for narrative / typed / final document)
        if v.startswith("#") or _is_absolute_https(v):
            return
        self.diagnostics.append(
            Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"{_HREF_HTTPS_OR_ANCHOR_MSG}: {v}")
        )

    def _check_namespaced_href(self, v: str) -> None:
        if self.href_policy == "legacy_no_external":
            self._check_href(v)  # compatibility は従来規則のまま（外部は既に拒否）
            return
        if v.startswith("#"):
            return
        self.diagnostics.append(Diagnostic(
            FORBIDDEN_CONTENT_MARKUP, f"名前空間つき href では外部リンクを使えません: {v}"))

    def _check(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in FORBIDDEN_CONTENT_TAGS:
            self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"禁止タグ <{tag}> が content スロットにあります"))
        for name, value in attrs:
            name = name.lower()
            if name.startswith("on"):
                self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, f"イベント属性 {name} は禁止です"))
            if name == "style":
                self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, "インライン style 属性は禁止です"))
            local = name.rsplit(":", 1)[-1]
            if local in {"href", "src"} and value is not None:
                v = value.strip()
                if local == "src":
                    self._check_src(v)
                elif ":" in name:
                    self._check_namespaced_href(v)
                else:
                    self._check_href(v)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            self._open_anchors += 1
        self._check(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # <a> is not a void element; self-closing form leaves an unannotated
        # external link in browsers. Reject at input so markers are never skipped.
        if tag.lower() == "a":
            self.diagnostics.append(
                Diagnostic(FORBIDDEN_CONTENT_MARKUP, "self-closing の <a> は使えません")
            )
            return
        self._check(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._open_anchors > 0:
            self._open_anchors -= 1

    def handle_comment(self, data: str) -> None:
        if "VE-CONTROLLED:" in data:
            self.diagnostics.append(Diagnostic(FORBIDDEN_CONTENT_MARKUP, "content スロット内に制御マーカーを入れ子にできません"))

    def close(self) -> None:
        super().close()
        # Unclosed <a> skips marker insertion (no handle_endtag). Reject at input.
        if self._open_anchors > 0:
            self.diagnostics.append(
                Diagnostic(FORBIDDEN_CONTENT_MARKUP, "未閉鎖の <a> は使えません")
            )
            self._open_anchors = 0


def validate_content_markup(
    content_markup: str,
    *,
    section_kind: str | None = None,
) -> list[Diagnostic]:
    """Reject style/script/link/base/iframe/object/embed, inline style, on* attrs,
    executable/external URLs, and nested controlled markers in content markup.

    When ``section_kind`` is ``\"narrative\"`` or ``\"compatibility\"``, also reject
    author-markup bans (h1/title; reserved class/data for narrative only). Final
    document content must call this with ``section_kind=None`` so rendered
    wrappers (first-screen / ask / data-ve-*) are not false-positive rejected.

    href policy: narrative / typed / final allow ``https:`` absolute URLs and ``#``
    anchors only; compatibility keeps the legacy ban on all external hrefs. src
    always rejects external references.
    """
    href_policy = "legacy_no_external" if section_kind == "compatibility" else "https_or_anchor"
    parser = _ContentSafetyParser(href_policy=href_policy)
    parser.feed(content_markup)
    parser.close()
    diagnostics = list(parser.diagnostics)
    if section_kind == "narrative":
        for code, message in scan_author_markup_bans(
            content_markup,
            section_label="narrative",
            forbid_reserved=True,
            code=FORBIDDEN_CONTENT_MARKUP,
        ):
            diagnostics.append(Diagnostic(code, message))
    elif section_kind == "compatibility":
        for code, message in scan_author_markup_bans(
            content_markup,
            section_label="compatibility",
            forbid_reserved=False,
            code=FORBIDDEN_CONTENT_MARKUP,
        ):
            diagnostics.append(Diagnostic(code, message))
    diagnostics.extend(validate_ask_blocks(content_markup))
    return diagnostics


_ASK_KINDS = frozenset({"decision", "request", "hypothesis"})
_ASK_ROLES = frozenset({"user", "agent", "third-party"})
_CERTAINTY_CLASSES = frozenset({"confirmed", "inferred", "unverified"})


class _AskParser(HTMLParser):
    """Collect structural and content-quality facts for each data-ask subtree.

    Nesting is depth-scoped (mirrors ``_DomSemanticParser``): a stack of open
    ``data-ask`` blocks plus a stack of open "text scopes" (question, option
    tradeoff, no-default-reason, request step, claim, verify). ``handle_data``
    appends to every text scope currently open for a block, so nested markup
    (e.g. a certainty badge inside a claim) still counts toward the claim's
    own text without a separate accumulator.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict] = []
        self._stack: list[tuple[dict, int]] = []
        self._scopes: list[tuple[int, dict, str, int | None]] = []
        self._depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._depth += 1
        attr = dict(attrs)
        classes = frozenset((attr.get("class") or "").split())
        if "data-ask" in attr:
            block = {
                "kind": attr.get("data-ask") or "",
                "question_texts": [],
                "options": 0,
                "option_records": [],
                "memos": 0,
                "defaults": 0,
                "no_default_reason_texts": [],
                "roles": [],
                "role_labels": 0,
                "role_texts": [],
                "claims": 0,
                "claim_texts": [],
                "claim_certainty": 0,
                "claim_certainty_valid": 0,
                "verify_texts": [],
                "_claim_depth": None,
            }
            self.blocks.append(block)
            self._stack.append((block, self._depth))
        for block, _block_depth in self._stack:
            if "ask-question" in classes:
                block["question_texts"].append("")
                self._scopes.append((self._depth, block, "question_texts", len(block["question_texts"]) - 1))
            if "data-ask-option" in attr:
                block["options"] += 1
                block["option_records"].append(
                    {"tradeoffs": 0, "text": "", "option_id": (attr.get("data-ask-option-id") or "").strip()})
            if "data-ask-memo" in attr and tag == "textarea":
                block["memos"] += 1
            if "ask-tradeoff" in classes and block["option_records"]:
                block["option_records"][-1]["tradeoffs"] += 1
                self._scopes.append((self._depth, block, "option_tradeoff_text", None))
            if "data-ask-default" in attr:
                block["defaults"] += 1
            if "ask-no-default-reason" in classes:
                block["no_default_reason_texts"].append("")
                self._scopes.append((self._depth, block, "no_default_reason_texts", len(block["no_default_reason_texts"]) - 1))
            if "data-ask-role" in attr:
                block["roles"].append(attr.get("data-ask-role") or "")
                if attr.get("data-ask-role-label"):
                    block["role_labels"] += 1
                block["role_texts"].append("")
                self._scopes.append((self._depth, block, "role_texts", len(block["role_texts"]) - 1))
            if "ask-claim" in classes:
                block["claims"] += 1
                block["claim_texts"].append("")
                self._scopes.append((self._depth, block, "claim_texts", len(block["claim_texts"]) - 1))
                block["_claim_depth"] = self._depth
            if "certainty" in classes and block["_claim_depth"] is not None and self._depth > block["_claim_depth"]:
                block["claim_certainty"] += 1
                if len(classes & _CERTAINTY_CLASSES) == 1:
                    block["claim_certainty_valid"] += 1
            if "ask-verify" in classes:
                block["verify_texts"].append("")
                self._scopes.append((self._depth, block, "verify_texts", len(block["verify_texts"]) - 1))

    def handle_data(self, data: str) -> None:
        for _depth, block, field, idx in self._scopes:
            if field == "option_tradeoff_text":
                block["option_records"][-1]["text"] += data
            else:
                block[field][idx] += data

    def handle_endtag(self, tag: str) -> None:
        while self._scopes and self._scopes[-1][0] == self._depth:
            self._scopes.pop()
        if self._stack and self._stack[-1][1] == self._depth:
            block, _ = self._stack[-1]
            if block["_claim_depth"] == self._depth:
                block["_claim_depth"] = None
            self._stack.pop()
        self._depth -= 1


def validate_ask_blocks(content_markup: str) -> list[Diagnostic]:
    """Validate every ``data-ask`` subtree's DOM structure and content quality."""
    parser = _AskParser()
    parser.feed(content_markup)
    parser.close()
    diags: list[Diagnostic] = []
    for block in parser.blocks:
        kind = block["kind"]
        if kind not in _ASK_KINDS:
            diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, f"未知の ask 種別 '{kind}'"))
            continue
        if kind == "decision":
            if len(block["question_texts"]) != 1 or not block["question_texts"][0].strip():
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "decision には非空の ask-question がちょうど1つ必要です"))
            if block["options"] < 2:
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "decision には選択肢が2件以上必要です"))
            if any(rec["tradeoffs"] != 1 or not rec["text"].strip() for rec in block["option_records"]):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "各選択肢には非空テキストの ask-tradeoff がちょうど1つ必要です"))
            if block["defaults"] > 1:
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "decision の既定案は最大1件です"))
            if block["defaults"] == 0 and (
                len(block["no_default_reason_texts"]) != 1 or not block["no_default_reason_texts"][0].strip()
            ):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "既定案なしの decision には非空の ask-no-default-reason が必要です"))
            option_ids = [rec["option_id"] for rec in block["option_records"]]
            if any(not oid for oid in option_ids):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "decision の各選択肢には非空の data-ask-option-id が必要です"))
            for oid in sorted({o for o in option_ids if o and any(ch in o for ch in (",", "="))}):
                diags.append(Diagnostic(
                    ASK_CONTRACT_VIOLATION,
                    f"decision の選択肢 id に使用できない文字（, や =）が含まれています: {oid}"))
            for oid in sorted({o for o in option_ids if o and option_ids.count(o) > 1}):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, f"decision の選択肢 id が重複しています: {oid}"))
            if block["memos"] != 1:
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "decision にはメモ欄（data-ask-memo）がちょうど1つ必要です"))
        elif kind == "request":
            if not block["roles"]:
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "request には data-ask-role 付きの手順が1件以上必要です"))
            if any(role not in _ASK_ROLES for role in block["roles"]):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "data-ask-role は user/agent/third-party のみ有効です"))
            if block["role_labels"] != len(block["roles"]):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "各手順に data-ask-role-label（表示ラベル）が必要です"))
            if any(not text.strip() for text in block["role_texts"]):
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "request の各手順には非空の動作テキストが必要です"))
        else:  # hypothesis
            if len(block["claim_texts"]) != 1 or not block["claim_texts"][0].strip():
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "hypothesis には非空の ask-claim がちょうど1つ必要です"))
            if block["claim_certainty"] != 1 or block["claim_certainty_valid"] != 1:
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "hypothesis の ask-claim には確度クラスがちょうど1つ必要です"))
            if len(block["verify_texts"]) != 1 or not block["verify_texts"][0].strip():
                diags.append(Diagnostic(ASK_CONTRACT_VIOLATION, "hypothesis には非空の ask-verify がちょうど1つ必要です"))
    return diags


class _StrictSlotParser(HTMLParser):
    """Consume a controlled slot completely.

    The only permitted content is a sequence of the target asset tag; any other
    tag, stray non-whitespace text, or comment is recorded as foreign content so
    the slot cannot smuggle raw JavaScript/CSS or arbitrary HTML past the gate.
    """

    def __init__(self, target: str) -> None:
        super().__init__(convert_charrefs=False)
        self.target = target  # "style" | "script"
        self.blocks: list[tuple[dict[str, str], str]] = []
        self.foreign: list[str] = []
        self._inside = False
        self._attrs: dict[str, str] = {}
        self._body: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == self.target and not self._inside:
            self._inside = True
            self._attrs = {k.lower(): (v or "") for k, v in attrs}
            self._body = []
        else:
            self.foreign.append(f"想定外のタグ <{tag}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.foreign.append(f"想定外のタグ <{tag}/>")

    def handle_data(self, data: str) -> None:
        if self._inside:
            self._body.append(data)
        elif data.strip():
            self.foreign.append("スロット直下に想定外のテキスト")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == self.target and self._inside:
            self.blocks.append((self._attrs, "".join(self._body)))
            self._inside = False
            self._attrs = {}
            self._body = []
        else:
            # A stray or mismatched end tag (e.g. </style> inside <script>, or a
            # close with no open) is fail-closed foreign content.
            self.foreign.append(f"想定外の終了タグ </{tag}>")

    def handle_comment(self, data: str) -> None:
        if not self._inside:
            self.foreign.append("スロット直下に想定外のコメント")

    def close(self) -> None:
        super().close()
        if self._inside:
            # An unclosed <style>/<script> must never leave the slot in a
            # successful empty state — reject at EOF.
            self.foreign.append("未閉じのアセットタグがあります")
            self._inside = False


def validate_controlled_assets(slots: dict[str, str], registry, components_dir: Path | None) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    diagnostics += _validate_asset_slot(slots.get("styles", ""), "style", "styles", registry, components_dir)
    diagnostics += _validate_asset_slot(slots.get("scripts", ""), "script", "scripts", registry, components_dir)
    return diagnostics


_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
_NETWORK_URL_RE = re.compile(r"^(?:(?:https?|wss?|ftp):)?//", re.IGNORECASE)
_NAMESPACE_ONLY_CALLS = frozenset({
    "createElementNS",
})
_FORBIDDEN_NETWORK_IDENTIFIERS = frozenset({
    "fetch",
    "XMLHttpRequest",
    "WebSocket",
    "EventSource",
    "sendBeacon",
    "importScripts",
})


@dataclass(frozen=True)
class _JsToken:
    kind: str
    value: str


def _decode_js_escape(source: str, index: int) -> tuple[str, int]:
    if index >= len(source):
        return "", index
    char = source[index]
    simple = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v"}
    if char in simple:
        return simple[char], index + 1
    if char == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", source[index + 1:index + 3]):
        return chr(int(source[index + 1:index + 3], 16)), index + 3
    if char == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", source[index + 1:index + 5]):
        return chr(int(source[index + 1:index + 5], 16)), index + 5
    if char == "u" and source[index + 1:index + 2] == "{":
        end = source.find("}", index + 2)
        digits = source[index + 2:end] if end != -1 else ""
        if end != -1 and re.fullmatch(r"[0-9a-fA-F]{1,6}", digits):
            value = int(digits, 16)
            if value <= 0x10FFFF:
                return chr(value), end + 1
    if char in "\r\n":
        if char == "\r" and index + 1 < len(source) and source[index + 1] == "\n":
            return "", index + 2
        return "", index + 1
    return char, index + 1


_JS_REGEX_PREFIX_PUNCTUATION = frozenset({
    "(", "[", "{", "=", ":", ",", ";", "!", "?", "&", "|", "+", "-", "*", "/", "%", "~", "<", ">",
})
_JS_REGEX_PREFIX_KEYWORDS = frozenset({
    "return", "throw", "case", "delete", "void", "typeof", "new", "in", "of", "yield", "await", "else", "do",
})


def _can_start_js_regex(tokens: list[_JsToken]) -> bool:
    if not tokens:
        return True
    previous = tokens[-1]
    if previous.kind == "punctuation":
        return previous.value in _JS_REGEX_PREFIX_PUNCTUATION
    return previous.kind == "identifier" and previous.value in _JS_REGEX_PREFIX_KEYWORDS


def _js_regex_end(source: str, start: int) -> int | None:
    """Return the end of a regex literal, keeping escapes and classes opaque."""
    index = start + 1
    inside_class = False
    while index < len(source):
        char = source[index]
        if char in "\r\n":
            return None
        if char == "\\":
            index += 2
            continue
        if char == "[":
            inside_class = True
        elif char == "]" and inside_class:
            inside_class = False
        elif char == "/" and not inside_class:
            index += 1
            while index < len(source) and source[index].isalpha():
                index += 1
            return index
        index += 1
    return None


_MAX_JS_TEMPLATE_DEPTH = 32


def _js_quoted_string_end(source: str, start: int) -> int | None:
    quote = source[start]
    index = start + 1
    while index < len(source):
        if source[index] == "\\":
            index += 2
            continue
        if source[index] == quote:
            return index + 1
        if source[index] in "\r\n":
            return None
        index += 1
    return None


def _js_template_expression_end(source: str, start: int, depth: int) -> int | None:
    if depth > _MAX_JS_TEMPLATE_DEPTH:
        return None
    tokens: list[_JsToken] = []
    braces = 1
    index = start
    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue
        if source.startswith("//", index):
            newline = min(
                (position for marker in ("\r", "\n")
                 if (position := source.find(marker, index + 2)) != -1),
                default=-1,
            )
            if newline == -1:
                return None
            index = newline + 1
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end == -1:
                return None
            index = end + 2
            continue
        if char in "'\"":
            end = _js_quoted_string_end(source, index)
            if end is None:
                return None
            tokens.append(_JsToken("string", source[index:end]))
            index = end
            continue
        if char == "`":
            nested = _js_template_tokens(source, index, depth + 1)
            if nested is None:
                return None
            _, index = nested
            tokens.append(_JsToken("string", ""))
            continue
        if char == "/" and _can_start_js_regex(tokens):
            end = _js_regex_end(source, index)
            if end is None:
                return None
            tokens.append(_JsToken("regex", source[index:end]))
            index = end
            continue
        if char.isalpha() or char in "_$":
            end = index + 1
            while end < len(source) and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            tokens.append(_JsToken("identifier", source[index:end]))
            index = end
            continue
        if char == "{":
            braces += 1
        elif char == "}":
            braces -= 1
            if braces == 0:
                return index
        tokens.append(_JsToken("punctuation", char))
        index += 1
    return None


def _js_template_tokens(
    source: str,
    start: int,
    depth: int,
) -> tuple[list[_JsToken], int] | None:
    if depth > _MAX_JS_TEMPLATE_DEPTH:
        return None
    tokens: list[_JsToken] = []
    chunk: list[str] = []
    index = start + 1
    while index < len(source):
        char = source[index]
        if char == "\\":
            decoded, index = _decode_js_escape(source, index + 1)
            chunk.append(decoded)
            continue
        if char == "`":
            tokens.append(_JsToken("string", "".join(chunk)))
            return tokens, index + 1
        if source.startswith("${", index):
            tokens.append(_JsToken("string", "".join(chunk)))
            expression_start = index + 2
            expression_end = _js_template_expression_end(source, expression_start, depth)
            if expression_end is None:
                return None
            tokens.append(_JsToken(
                "template-expression",
                source[expression_start:expression_end],
            ))
            chunk = []
            index = expression_end + 1
            continue
        chunk.append(char)
        index += 1
    return None


def _js_tokens(source: str, template_depth: int = 0) -> tuple[_JsToken, ...]:
    """Tokenize controlled JS while keeping comments, strings, and regex opaque."""
    tokens: list[_JsToken] = []
    index = 0
    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue
        if source.startswith("//", index):
            endings = [
                position for marker in ("\r", "\n")
                if (position := source.find(marker, index + 2)) != -1
            ]
            index = len(source) if not endings else min(endings) + 1
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            index = len(source) if end == -1 else end + 2
            continue
        if char == "/" and _can_start_js_regex(tokens):
            end = _js_regex_end(source, index)
            if end is not None:
                tokens.append(_JsToken("regex", source[index:end]))
                index = end
                continue
        if char == "`":
            template = _js_template_tokens(source, index, template_depth + 1)
            if template is None:
                tokens.append(_JsToken("invalid", "unterminated template"))
                break
            template_tokens, index = template
            tokens.extend(template_tokens)
            continue
        if char in "'\"":
            quote = char
            index += 1
            value: list[str] = []
            while index < len(source):
                char = source[index]
                if char == quote:
                    index += 1
                    break
                if char == "\\":
                    decoded, index = _decode_js_escape(source, index + 1)
                    value.append(decoded)
                    continue
                value.append(char)
                index += 1
            tokens.append(_JsToken("string", "".join(value)))
            continue
        if char.isalpha() or char in "_$":
            end = index + 1
            while end < len(source) and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            tokens.append(_JsToken("identifier", source[index:end]))
            index = end
            continue
        tokens.append(_JsToken("punctuation", char))
        index += 1
    return tuple(tokens)


def _known_global_computed_access(tokens: tuple[_JsToken, ...], index: int) -> bool:
    token = tokens[index]
    if token.kind != "identifier" or token.value not in {"window", "globalThis"}:
        return False

    left = index
    while left > 0 and tokens[left - 1].value == "(":
        left -= 1
    wrappers = index - left
    if left > 0:
        previous = tokens[left - 1]
        if (previous.value == "."
                or (wrappers > 0
                    and not (previous.kind == "punctuation"
                             and previous.value in _JS_REGEX_PREFIX_PUNCTUATION)
                    and not (previous.kind == "identifier"
                             and previous.value in _JS_REGEX_PREFIX_KEYWORDS))):
            return False

    access = index + 1
    for _ in range(wrappers):
        if access >= len(tokens) or tokens[access].value != ")":
            return False
        access += 1
    if access < len(tokens) and tokens[access].value == "[":
        return True
    return (
        access + 2 < len(tokens)
        and tokens[access].value == "?"
        and tokens[access + 1].value == "."
        and tokens[access + 2].value == "["
    )


def _namespace_expression_is_non_fetching(
    tokens: tuple[_JsToken, ...],
    expression_start: int,
) -> bool:
    def global_document_receiver(index: int) -> bool:
        if index > 0 and tokens[index - 1].value == ".":
            return False
        for candidate, token in enumerate(tokens):
            if token.kind != "identifier" or token.value != "document":
                continue
            if candidate + 1 >= len(tokens) or tokens[candidate + 1].value != ".":
                return False
            if candidate > 0 and tokens[candidate - 1].value == ".":
                return False
            if candidate > 0 and tokens[candidate - 1].value in {"const", "let", "var"}:
                return False
            if candidate + 1 < len(tokens) and tokens[candidate + 1].value == "=":
                return False
        return True

    if (expression_start >= 4
            and tokens[expression_start - 1].value == "("
            and tokens[expression_start - 2].kind == "identifier"
            and tokens[expression_start - 2].value in _NAMESPACE_ONLY_CALLS):
        return (
            tokens[expression_start - 3].value == "."
            and tokens[expression_start - 4].kind == "identifier"
            and tokens[expression_start - 4].value == "document"
            and global_document_receiver(expression_start - 4)
        )
    if (expression_start < 2
            or tokens[expression_start - 1].value != "="
            or tokens[expression_start - 2].kind != "identifier"):
        return False
    binding_index = expression_start - 2
    binding = tokens[binding_index].value
    for index, token in enumerate(tokens):
        if token.kind != "identifier" or token.value != binding or index == binding_index:
            continue
        if (index < 4
                or tokens[index - 1].value != "("
                or tokens[index - 2].kind != "identifier"
                or tokens[index - 2].value not in _NAMESPACE_ONLY_CALLS
                or tokens[index - 3].value != "."
                or tokens[index - 4].kind != "identifier"
                or tokens[index - 4].value != "document"
                or not global_document_receiver(index - 4)):
            return False
    return True


def _script_has_external_reference(source: str, template_depth: int = 0) -> bool:
    if template_depth > _MAX_JS_TEMPLATE_DEPTH:
        return True
    tokens = _js_tokens(source, template_depth)
    for index, token in enumerate(tokens):
        if token.kind == "invalid":
            return True
        if (token.kind == "template-expression"
                and _script_has_external_reference(token.value, template_depth + 1)):
            return True
        if token.kind == "identifier" and token.value in _FORBIDDEN_NETWORK_IDENTIFIERS:
            return True
        if token.kind == "punctuation" and token.value == "\\":
            return True
        if _known_global_computed_access(tokens, index):
            return True
    index = 0
    while index < len(tokens):
        if tokens[index].kind != "string":
            index += 1
            continue
        start = index
        value = tokens[index].value
        while (tokens[start].kind == "string"
                and index + 2 < len(tokens)
                and tokens[index + 1].value == "+"
                and tokens[index + 2].kind == "string"):
            value += tokens[index + 2].value
            index += 2
        stripped = value.strip()
        if _NETWORK_URL_RE.match(stripped):
            if stripped != _SVG_NAMESPACE or not _namespace_expression_is_non_fetching(tokens, start):
                return True
        index += 1
    return False


@dataclass(frozen=True)
class _CssToken:
    kind: str
    value: str


def _decode_css_escape(source: str, index: int) -> tuple[str, int]:
    if index >= len(source):
        return "", index
    if source[index] in "\r\n\f":
        return "", index + 1
    end = index
    while end < len(source) and end - index < 6 and source[end] in "0123456789abcdefABCDEF":
        end += 1
    if end > index:
        value = int(source[index:end], 16)
        if end < len(source) and source[end].isspace():
            end += 1
        return (chr(value) if 0 < value <= 0x10FFFF else "\ufffd"), end
    return source[index], index + 1


def _css_tokens(source: str) -> tuple[_CssToken, ...]:
    tokens: list[_CssToken] = []
    index = 0
    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            index = len(source) if end == -1 else end + 2
            continue
        if char in "'\"":
            quote = char
            index += 1
            value: list[str] = []
            while index < len(source):
                char = source[index]
                if char == quote:
                    index += 1
                    break
                if char == "\\":
                    decoded, index = _decode_css_escape(source, index + 1)
                    value.append(decoded)
                    continue
                value.append(char)
                index += 1
            tokens.append(_CssToken("string", "".join(value)))
            continue
        if char.isalnum() or char in "_-\\":
            value: list[str] = []
            while index < len(source):
                char = source[index]
                if char == "\\":
                    decoded, index = _decode_css_escape(source, index + 1)
                    value.append(decoded)
                    continue
                if not (char.isalnum() or char in "_-"):
                    break
                value.append(char)
                index += 1
            tokens.append(_CssToken("identifier", "".join(value)))
            continue
        tokens.append(_CssToken("punctuation", char))
        index += 1
    return tuple(tokens)


def _style_has_external_reference(source: str) -> bool:
    tokens = _css_tokens(source)
    for index, token in enumerate(tokens):
        if token.kind == "identifier" and token.value.lower() == "url":
            if index + 1 >= len(tokens) or tokens[index + 1].value != "(":
                continue
            end = index + 2
            parts: list[str] = []
            while end < len(tokens) and tokens[end].value != ")":
                parts.append(tokens[end].value)
                end += 1
            if end >= len(tokens):
                return True
            if _NETWORK_URL_RE.match("".join(parts).strip()):
                return True
        if (token.value == "@"
                and index + 2 < len(tokens)
                and tokens[index + 1].kind == "identifier"
                and tokens[index + 1].value.lower() == "import"
                and tokens[index + 2].kind == "string"
                and _NETWORK_URL_RE.match(tokens[index + 2].value.strip())):
            return True
    return False


def _has_external_asset_reference(body: str, slot_type: str) -> bool:
    """Reject statically recoverable network URLs, excluding comments."""
    if slot_type == "scripts":
        return _script_has_external_reference(body)
    return _style_has_external_reference(body)


def _validate_asset_slot(markup: str, tag: str, slot_type: str, registry, components_dir: Path | None) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    collector = _StrictSlotParser(tag)
    collector.feed(markup)
    collector.close()
    # The slot must be whitespace plus allowlisted asset blocks and nothing else.
    if collector.foreign:
        diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET,
                                      f"{slot_type} スロットに許可されない内容があります"))
    seen: set[str] = set()
    for attrs, body in collector.blocks:
        component_id = attrs.get("data-ve-component")
        version_raw = attrs.get("data-ve-contract-version")
        asset_id = attrs.get("data-ve-asset")
        digest = attrs.get("data-ve-digest")
        if not (component_id and version_raw and asset_id and digest):
            diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"{slot_type} 資産に provenance 属性が不足しています"))
            continue
        try:
            version = int(version_raw)
        except ValueError:
            diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"{slot_type} 資産の contract-version が不正です"))
            continue
        declared_digests = {
            candidate.digest
            for registered_component in registry.components
            for candidate in registered_component.assets
            if candidate.id == asset_id
        }
        if len(declared_digests) > 1:
            diagnostics.append(Diagnostic(
                INVALID_CONTROLLED_ASSET,
                f"資産 '{asset_id}' の registry 宣言ダイジェストが一致しません",
            ))
            continue
        if (component_id, version) == (FIGURE_ASSET_OWNER, FIGURE_VERSION):
            asset = next((style for style in registry.figure_styles if style.id == asset_id), None)
        else:
            component = registry.find(component_id, version)
            if component is None:
                diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"未登録のコンポーネント資産です: {component_id}@{version}"))
                continue
            asset = component.asset_by_id(asset_id)
        if asset is None or asset.slot != slot_type:
            diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"資産 '{asset_id}' が {slot_type} スロットに登録されていません"))
            continue
        if asset_id in seen:
            diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"資産 '{asset_id}' が重複しています"))
            continue
        seen.add(asset_id)
        body_digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if digest != asset.digest or body_digest != asset.digest:
            diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"資産 '{asset_id}' のダイジェストが一致しません"))
            continue
        if _has_external_asset_reference(body, slot_type):
            diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"資産 '{asset_id}' に外部参照があります"))
        if components_dir is not None:
            file_path = components_dir / asset.path
            try:
                file_digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
            except OSError:
                diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"資産ファイルを読めません: {asset.path}"))
                continue
            if file_digest != asset.digest:
                diagnostics.append(Diagnostic(INVALID_CONTROLLED_ASSET, f"資産ファイル '{asset.path}' が改竄されています"))
    return diagnostics


def validate_final_provenance(content: str) -> list[Diagnostic]:
    """Every section wrapper in the content slot must carry valid provenance."""
    diagnostics: list[Diagnostic] = []
    for match in _SECTION_TAG_RE.finditer(content):
        attrs = match.group(1)
        kind_match = _ATTR_RE("data-ve-section-kind").search(attrs)
        if kind_match is None:
            continue
        kind = kind_match.group(1)
        if kind == "canonical":
            if not _ATTR_RE("data-ve-component").search(attrs) or not _ATTR_RE("data-ve-instance").search(attrs):
                diagnostics.append(Diagnostic(MISSING_PROVENANCE, "canonical セクションに component/instance provenance がありません"))
        elif kind == "compatibility":
            src = _ATTR_RE("data-ve-compat-source").search(attrs)
            reason = _ATTR_RE("data-ve-compat-reason").search(attrs)
            if src is None or src.group(1) not in _COMPAT_SOURCES or reason is None or reason.group(1) not in _COMPAT_REASONS:
                diagnostics.append(Diagnostic(MISSING_PROVENANCE, "compatibility セクションに正しい provenance がありません"))
        elif kind == "narrative":
            if not _ATTR_RE("data-ve-instance").search(attrs):
                diagnostics.append(Diagnostic(MISSING_PROVENANCE, "narrative セクションに instance がありません"))
        elif kind == "figure":
            form, version = (_ATTR_RE(name).search(attrs) for name in ("data-ve-component", "data-ve-contract-version"))
            if (form is None or form.group(1) not in FIGURE_FORMS or version is None
                    or version.group(1) != str(FIGURE_VERSION) or not _ATTR_RE("data-ve-instance").search(attrs)):
                diagnostics.append(Diagnostic(MISSING_PROVENANCE, "figure セクションに正しい provenance がありません"))
        elif kind == "first-screen":
            # Attribute checks (id / data-ve-document-type / data-ve-profile) land in
            # Task 8 group-3 structure checks; provenance only allows the kind here.
            pass
        elif kind == "closing":
            # Attribute / required-heading checks land in Task 8 group-3 structure
            # checks; provenance only allows the kind here.
            pass
        elif kind == "ask":
            # Attribute checks (data-ve-ask-type / id) land in Task 8 group-3 structure
            # checks; provenance only allows the kind here.
            pass
        elif kind == "toc":
            # Build-time TOC: trusted renderer output; no author provenance fields.
            pass
        elif kind == "overview-nav":
            # Build-time overview marker list: trusted renderer output.
            pass
        elif kind == "decision-panel":
            # Build-time decision-recovery panel: trusted renderer output; no
            # author provenance fields.
            pass
        else:
            diagnostics.append(Diagnostic(MISSING_PROVENANCE, f"未知の section-kind '{kind}'"))
    return diagnostics


# The single ``<ol>`` (the spine+rails grid) under which the trusted flow
# renderer emits every station. A real node lives two levels down: a
# ``span.ve-flow-node`` inside a ``li.ve-flow-station`` inside this canvas.
_NODE_LIST_CLASSES = frozenset({"ve-flow-canvas"})
# The class on the ``<li>`` that directly wraps a node span.
_STATION_CLASS = "ve-flow-station"
# The class the trusted flow renderer stamps on every node element and nothing
# else. Recognized nodes are bound to this exact shape.
_NODE_CLASS = "ve-flow-node"
# HTML void elements never nest children, so they must not stay on the open
# element stack and pollute ancestor lookups.
_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})


def _class_tokens(attrs: list[tuple[str, str | None]]) -> frozenset[str]:
    for name, value in attrs:
        if name.lower() == "class" and value:
            return frozenset(value.split())
    return frozenset()


class _DomSemanticParser(HTMLParser):
    """Collect node IDs, edges, semantic IDs, and cell associations from a fragment.

    Node identity is bound to the renderer's exact node-element shape: a real
    node is a ``class="ve-flow-node"`` element that is a DIRECT child of a
    ``li.ve-flow-station`` which is itself a DIRECT child of the flow canvas
    (``ol.ve-flow-canvas``), and whose non-empty ``data-ve-node-id`` equals its
    own ``data-ve-semantic-id``. Arbitrary elements, node-shaped elements outside
    a station, and attribute-only elements injected into the canvas all fail this
    shape and so can never anchor an edge endpoint.
    """

    def __init__(self, *, panel_number: str | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.semantic_ids: set[str] = set()
        self.node_ids: set[str] = set()
        self.edges: list[tuple[str, str, str]] = []
        self.incomplete_edge = False
        self.row_refs: list[str] = []
        self.col_refs: list[str] = []
        self.cell_incomplete = False
        self._stack: list[tuple[str, frozenset[str], str | None, bool]] = []
        self._panel_context = panel_number

    def _panel_number(self) -> str | None:
        for _tag, _classes, panel_number, _is_stepper in reversed(self._stack):
            if panel_number is not None:
                return panel_number
        return self._panel_context

    def _normalize_panel_id(self, value: str) -> str:
        """Normalize only an exact suffix matching the enclosing data-step panel."""
        panel_number = self._panel_number()
        if panel_number is None:
            return value
        suffix = f"--p{panel_number}"
        if value.endswith(suffix) and len(value) > len(suffix):
            return value[:-len(suffix)]
        return value

    def _is_station_in_canvas(self) -> bool:
        # Parent must be li.ve-flow-station whose own parent is ol.ve-flow-canvas.
        if len(self._stack) < 2:
            return False
        ptag, pclasses, _ppanel, _pstepper = self._stack[-1]
        gtag, gclasses, _gpanel, _gstepper = self._stack[-2]
        return (ptag == "li" and _STATION_CLASS in pclasses
                and gtag == "ol" and bool(gclasses & _NODE_LIST_CLASSES))

    def _check(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k.lower(): (v or "") for k, v in attrs}
        if "data-ve-semantic-id" in d:
            self.semantic_ids.add(d["data-ve-semantic-id"])
        node_id = d.get("data-ve-node-id")
        normalized_node_id = self._normalize_panel_id(node_id) if node_id else None
        if (normalized_node_id and d.get("data-ve-semantic-id") == normalized_node_id
                and _NODE_CLASS in _class_tokens(attrs)
                and self._is_station_in_canvas()):
            self.node_ids.add(normalized_node_id)
        has = {k: (k in d) for k in ("data-ve-from", "data-ve-to", "data-ve-relation")}
        if all(has.values()):
            self.edges.append((
                self._normalize_panel_id(d["data-ve-from"]),
                self._normalize_panel_id(d["data-ve-to"]),
                d["data-ve-relation"],
            ))
        elif any(has.values()):
            self.incomplete_edge = True
        has_row = "data-ve-row-id" in d
        has_col = "data-ve-column-id" in d
        if has_row != has_col:
            self.cell_incomplete = True
        if has_row:
            self.row_refs.append(d.get("data-ve-row-id", ""))
        if has_col:
            self.col_refs.append(d.get("data-ve-column-id", ""))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        self._check(tag, attrs)
        if tag not in _VOID_TAGS:
            values = {key.lower(): (value or "") for key, value in attrs}
            inside_stepper = any(frame[3] for frame in self._stack)
            panel_number = (
                values.get("data-step")
                if inside_stepper and tag == "div" and "data-step" in values
                else None
            )
            self._stack.append((
                tag,
                _class_tokens(attrs),
                panel_number,
                "data-stepper" in values,
            ))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check(tag.lower(), attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                return


def _parse_dom(fragment: str, *, panel_number: str | None = None) -> _DomSemanticParser:
    parser = _DomSemanticParser(panel_number=panel_number)
    parser.feed(fragment)
    parser.close()
    return parser


@dataclass
class _ItemLayoutRecord:
    has_semantic_id: bool = False
    concept_count: int = 0
    concept_not_direct: bool = False
    description_count: int = 0
    description_nested_in_concept: bool = False


class _ItemLayoutParser(HTMLParser):
    """Collect direct concept/description ownership for one component item type."""

    def __init__(self, outer_class: str, concept_class: str, description_class: str) -> None:
        super().__init__(convert_charrefs=True)
        self.outer_class = outer_class
        self.concept_class = concept_class
        self.description_class = description_class
        self.records: list[_ItemLayoutRecord] = []
        self._stack: list[tuple[str, frozenset[str]]] = []
        self._active: list[tuple[int, _ItemLayoutRecord]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        classes = _class_tokens(attrs)
        values = {key.lower(): (value or "") for key, value in attrs}
        if tag == "li" and self.outer_class in classes:
            record = _ItemLayoutRecord(
                has_semantic_id=bool(values.get("data-ve-semantic-id")),
            )
            self.records.append(record)
            self._active.append((len(self._stack), record))
        elif self._active:
            outer_depth, record = self._active[-1]
            direct_child = len(self._stack) == outer_depth + 1
            if self.concept_class in classes:
                record.concept_count += 1
                record.concept_not_direct = record.concept_not_direct or not direct_child
            if self.description_class in classes:
                record.description_count += 1
                inside_concept = any(
                    self.concept_class in ancestor_classes
                    for _ancestor_tag, ancestor_classes in self._stack[outer_depth + 1:]
                )
                record.description_nested_in_concept = inside_concept or not direct_child
        if tag not in _VOID_TAGS:
            self._stack.append((tag, classes))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                break
        while self._active and len(self._stack) <= self._active[-1][0]:
            self._active.pop()


def _check_item_layout(
    body: str,
    *,
    component: str,
    outer: str,
    concept: str,
    description: str,
    max_description_blocks: int = 1,
) -> list[Diagnostic]:
    parser = _ItemLayoutParser(outer, concept, description)
    parser.feed(body)
    parser.close()
    diagnostics: list[Diagnostic] = []
    description_counts = [record.description_count for record in parser.records]
    for index, record in enumerate(parser.records, start=1):
        if not record.has_semantic_id:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"{component} 項目 {index} の外側に意味 ID がありません",
            ))
        if record.concept_count != 1 or record.concept_not_direct:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"{component} 項目 {index} の concept は直接の子として1個必要です",
            ))
        if record.description_count > max_description_blocks or record.description_nested_in_concept:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"{component} 項目 {index} の description は concept の兄弟である必要があります",
            ))
    if any(description_counts) and not all(count > 0 for count in description_counts):
        diagnostics.append(Diagnostic(
            ARTIFACT_SEMANTIC_MISMATCH,
            f"{component} の description は全有または全無である必要があります",
        ))
    return diagnostics


def extract_flow_dom(markup: str) -> tuple[set[str], set[tuple[str, str, str]], bool]:
    """Return (node ids, edge (from,to,relation) triples, any-incomplete-edge)."""
    parser = _parse_dom(markup)
    return parser.node_ids, set(parser.edges), parser.incomplete_edge


_COMPONENT_RE = re.compile(r'data-ve-component="([^"]+)"')
_CHEVRON_STEPS_OL_RE = re.compile(
    r'<ol[^>]*class="([^"]*\bve-chevron-steps\b[^"]*)"[^>]*>',
    re.IGNORECASE,
)


def _chevron_steps_orientation(body: str) -> str | None:
    """Return 'horizontal' or 'vertical' from chevron <ol> class tokens only."""
    match = _CHEVRON_STEPS_OL_RE.search(body)
    if match is None:
        return None
    classes = match.group(1).split()
    if "ve-chevron-horizontal" in classes:
        return "horizontal"
    if "ve-chevron-centered" in classes:
        return "vertical"
    return "vertical"


def _class_tokens_from_attr_string(attrs: str) -> frozenset[str]:
    match = re.search(r'\bclass="([^"]*)"', attrs)
    if not match:
        return frozenset()
    return frozenset(match.group(1).split())


def _visible_text(fragment: str) -> str:
    text = re.sub(r"<!--.*?-->", "", fragment, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def _exact_index_token(prefix: str, classes: frozenset[str]) -> frozenset[str]:
    return {c for c in classes if c.startswith(f"{prefix}-index-")}


def _exact_count_token(prefix: str, classes: frozenset[str]) -> frozenset[str]:
    return {c for c in classes if c.startswith(f"{prefix}-count-")}


def _check_count_index_container(
    body: str,
    *,
    container_pattern: str,
    item_count: int,
    prefix: str,
    label: str,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    container_match = re.search(container_pattern, body)
    if container_match is None:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"{label} のコンテナが見つかりません"))
        return diagnostics
    container_classes = _class_tokens_from_attr_string(container_match.group(1))
    expected_count = f"{prefix}-count-{item_count}"
    count_tokens = _exact_count_token(prefix, container_classes)
    if count_tokens != {expected_count}:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"{label} のコンテナは {expected_count} である必要があります"))
    return diagnostics


def _check_enumeration_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    block_attrs = re.findall(r'<li\s+([^>]*\bve-enum-block\b[^>]*)>', body)
    if len(block_attrs) < 2 or len(block_attrs) > 6:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"enumeration は2〜6項目である必要があります (found {len(block_attrs)})"))
    if len(block_attrs) != sum('data-ve-semantic-id="' in attrs for attrs in block_attrs):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "enumeration ブロックに data-ve-semantic-id がありません"))
    for attrs in block_attrs:
        match = re.search(r'data-ve-semantic-id="([^"]+)"', attrs)
        if match is None:
            continue
        bid = match.group(1)
        if bid not in parser.semantic_ids:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"enumeration 項目 '{bid}' に意味 ID がありません"))
    diagnostics.extend(_check_item_layout(
        body,
        component="enumeration",
        outer="ve-enum-block",
        concept="ve-enum-concept",
        description="ve-enum-description",
        max_description_blocks=3,
    ))
    return diagnostics


def _check_chevron_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    step_attrs = re.findall(r'<li\s+([^>]*\bve-chevron-step\b[^>]*)>', body)
    if len(step_attrs) < 2 or len(step_attrs) > 6:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"chevron は2〜6段である必要があります (found {len(step_attrs)})"))
    if len(step_attrs) != sum('data-ve-semantic-id="' in attrs for attrs in step_attrs):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "chevron ステップに data-ve-semantic-id がありません"))
    for attrs in step_attrs:
        match = re.search(r'data-ve-semantic-id="([^"]+)"', attrs)
        if match is None:
            continue
        sid = match.group(1)
        if sid not in parser.semantic_ids:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"chevron ステップ '{sid}' に意味 ID がありません"))
    loop_rails = re.findall(r'class="[^"]*\bve-chevron-loop-rail\b[^"]*"', body)
    loop_tails = re.findall(r'class="[^"]*\bve-chevron-loop-tail\b[^"]*"', body)
    has_loop = 'data-ve-loop="true"' in body
    orientation = _chevron_steps_orientation(body)
    is_horizontal = orientation == "horizontal"
    if is_horizontal and (loop_rails or loop_tails or has_loop):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "horizontal chevron に loop レールは許可されていません"))
    if not is_horizontal:
        if has_loop:
            if len(loop_rails) != 1:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                              "vertical chevron の loop レールは loop 時に1本必要です"))
            if len(loop_tails) != 1:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                              "vertical chevron の loop テールは loop 時に1本必要です"))
        elif loop_rails or loop_tails:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          "vertical chevron の loop 要素は loop 時のみ許可されます"))
    diagnostics.extend(_check_item_layout(
        body,
        component="chevron",
        outer="ve-chevron-step",
        concept="ve-chevron-concept",
        description="ve-chevron-description",
    ))
    return diagnostics


def _check_pyramid_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    tier_blocks = re.findall(
        r'<li\s+([^>]*\bve-pyramid-tier\b[^>]*)>(.*?)</li>',
        body,
        re.DOTALL,
    )
    tier_count = len(tier_blocks)
    if tier_count < 3 or tier_count > 4:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"pyramid は3〜4層である必要があります (found {tier_count})"))
    diagnostics.extend(_check_count_index_container(
        body,
        container_pattern=r'<ul\s+([^>]*\bve-pyramid-tiers\b[^>]*)>',
        item_count=tier_count,
        prefix="ve-pyramid",
        label="pyramid",
    ))
    if tier_count != sum('data-ve-semantic-id="' in attrs for attrs, _ in tier_blocks):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "pyramid 層に data-ve-semantic-id がありません"))
    for index, (attrs, _inner) in enumerate(tier_blocks):
        classes = _class_tokens_from_attr_string(attrs)
        position = index + 1
        expected_index = f"ve-pyramid-index-{position}"
        index_tokens = _exact_index_token("ve-pyramid", classes)
        if index_tokens != {expected_index}:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"pyramid の層 {position} は {expected_index} を1つだけ持つ必要があります"))
        match = re.search(r'data-ve-semantic-id="([^"]+)"', attrs)
        if match is None:
            continue
        tid = match.group(1)
        if tid not in parser.semantic_ids:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"pyramid 層 '{tid}' に意味 ID がありません"))
        level_tokens = {c for c in classes if c.startswith("ve-pyramid-level-")}
        expected_level = f"ve-pyramid-level-{position}"
        if level_tokens != {expected_level}:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"pyramid の層 {position} は {expected_level} を1つだけ持つ必要があります"))
    return diagnostics


def _check_stairs_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    stage_blocks = re.findall(
        r'<li\s+([^>]*\bve-stairs-stage\b[^>]*)>(.*?)</li>',
        body,
        re.DOTALL,
    )
    stage_count = len(stage_blocks)
    if stage_count < 3 or stage_count > 5:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"stairs は3〜5段である必要があります (found {stage_count})"))
    diagnostics.extend(_check_count_index_container(
        body,
        container_pattern=r'<ol\s+([^>]*\bve-stairs-stages\b[^>]*)>',
        item_count=stage_count,
        prefix="ve-stairs",
        label="stairs",
    ))
    if stage_count != sum('data-ve-semantic-id="' in attrs for attrs, _ in stage_blocks):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "stairs 段に data-ve-semantic-id がありません"))
    highlight_count = 0
    for index, (attrs, inner) in enumerate(stage_blocks):
        classes = _class_tokens_from_attr_string(attrs)
        position = index + 1
        expected_index = f"ve-stairs-index-{position}"
        index_tokens = _exact_index_token("ve-stairs", classes)
        if index_tokens != {expected_index}:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"stairs の段 {position} は {expected_index} を1つだけ持つ必要があります"))
        match = re.search(r'data-ve-semantic-id="([^"]+)"', attrs)
        if match is None:
            continue
        sid = match.group(1)
        if sid not in parser.semantic_ids:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"stairs 段 '{sid}' に意味 ID がありません"))
        tread_tokens = {c for c in classes if c.startswith("ve-stairs-tread-")}
        if tread_tokens:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          "stairs の tread クラスは廃止されました"))
        if "ve-stairs-note" in inner:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          "stairs の note クラスは廃止されました"))
        state_tokens = frozenset(classes) & {"ve-stairs-done", "ve-dg-highlight", "ve-stairs-todo"}
        if len(state_tokens) != 1:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          "stairs の段は done/highlight/todo のいずれか1つだけです"))
        if "ve-dg-highlight" in classes:
            highlight_count += 1
            here_spans = re.findall(
                r'<span\s+class="([^"]*)"[^>]*>(.*?)</span>',
                inner,
                re.DOTALL,
            )
            here_texts = [
                _visible_text(content)
                for cls, content in here_spans
                if "ve-stairs-here" in frozenset(cls.split())
            ]
            if not here_texts:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                              "highlight 段のブロック内に ve-stairs-here がありません"))
            elif not any("← 現在地" in text for text in here_texts):
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                              "highlight 段の ve-stairs-here に ← 現在地 がありません"))
    if highlight_count > 1:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "stairs の highlight 段は最大1つです"))
    return diagnostics


def _check_waterfall_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    if 'class="ve-fig-title"' not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall に ve-fig-title がありません"))
    if 'class="ve-fig-unit"' not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall に ve-fig-unit がありません"))

    svg_matches = list(_SVG_OPEN_RE.finditer(body))
    if len(svg_matches) != 1:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall には <svg> がちょうど1つ必要です"))

    bar_rects = re.findall(r'<rect\s+[^>]*\bve-wf-bar\b', body)
    if not bar_rects:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall に棒 rect がありません"))

    connectors = re.findall(r'<line\s+[^>]*\bve-wf-connector\b', body)
    bar_count = len(bar_rects)
    expected_connectors = max(0, bar_count - 1)
    if len(connectors) != expected_connectors:
        diagnostics.append(Diagnostic(
            ARTIFACT_SEMANTIC_MISMATCH,
            f"waterfall コネクタは {expected_connectors} 本である必要があります (found {len(connectors)})",
        ))

    if "ve-waterfall-notes" not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall に ve-waterfall-notes がありません"))

    if "ve-wf-bars" in body or "ve-wf-columns" in body or "ve-waterfall-bar" in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall v1 の DOM クラスが残っています"))

    g_blocks = re.findall(
        r'<g\s+([^>]*data-ve-semantic-id="([^"]+)"[^>]*)>(.*?)</g>',
        body,
        re.DOTALL,
    )
    g_ids = [sid for _, sid, _ in g_blocks]
    if len(g_ids) != len(set(g_ids)):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "waterfall の意味 ID が重複しています"))
    for sid in g_ids:
        if body.count(f'data-ve-semantic-id="{sid}"') != 1:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"waterfall の意味 ID '{sid}' は DOM に1回だけ現れる必要があります",
            ))

    for _attrs, sid, inner in g_blocks:
        if not re.search(r'<rect\s+[^>]*\bve-wf-bar\b', inner):
            continue
        value_texts = re.findall(
            r'<text\s+[^>]*\bve-wf-value-[^"\s]+[^>]*>([^<]*)</text>',
            inner,
        )
        if len(value_texts) != 1:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"waterfall 棒 '{sid}' は ve-wf-value-* テキストを1つだけ持つ必要があります",
            ))
        elif not value_texts[0].strip():
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"waterfall 棒 '{sid}' の値テキストが空です",
            ))

    for sid in parser.semantic_ids:
        if sid not in body:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                f"waterfall 意味 ID '{sid}' が DOM にありません",
            ))
    return diagnostics


def _find_tags_with_exact_class(body: str, tag: str, class_name: str) -> list[tuple[int, str]]:
    """Return (start_index, attrs) for tags whose class token set includes class_name exactly."""
    results: list[tuple[int, str]] = []
    for match in re.finditer(rf'<{tag}\s+([^>]*)>', body, flags=re.IGNORECASE):
        attrs = match.group(1)
        if class_name in _class_tokens_from_attr_string(attrs):
            results.append((match.start(), attrs))
    return results


def _semantic_id_from_attrs(attrs: str) -> str | None:
    match = re.search(r'data-ve-semantic-id="([^"]+)"', attrs)
    return match.group(1) if match else None


def _extract_logic_tree_ids(body: str) -> tuple[str | None, list[str], list[str]]:
    root_tags = _find_tags_with_exact_class(body, "div", "ve-lt-root")
    root_id = _semantic_id_from_attrs(root_tags[0][1]) if root_tags else None
    branch_ids = [
        bid for _, attrs in _find_tags_with_exact_class(body, "div", "ve-lt-branch")
        if (bid := _semantic_id_from_attrs(attrs)) is not None
    ]
    leaf_ids = [
        lid for _, attrs in _find_tags_with_exact_class(body, "div", "ve-lt-leaf")
        if (lid := _semantic_id_from_attrs(attrs)) is not None
    ]
    return root_id, branch_ids, leaf_ids


_LOGIC_TREE_FORBIDDEN_STUB_ATTRS = (
    "data-ve-semantic-id",
    "data-ve-from",
    "data-ve-to",
    "data-ve-relation",
    "data-connect",
)


def _check_logic_tree_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    root_tags = _find_tags_with_exact_class(body, "div", "ve-lt-root")
    branch_tags = _find_tags_with_exact_class(body, "div", "ve-lt-branch")
    leaf_tags = _find_tags_with_exact_class(body, "div", "ve-lt-leaf")
    child_tags = _find_tags_with_exact_class(body, "div", "ve-lt-child")
    stub_tags = _find_tags_with_exact_class(body, "div", "ve-lt-stub")
    lt_containers = _find_tags_with_exact_class(body, "div", "ve-lt")

    branch_count = len(branch_tags)
    leaf_count = len(leaf_tags)
    if branch_count < 2 or branch_count > 4:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"logic-tree は2〜4枝である必要があります (found {branch_count})"))

    if len(root_tags) != 1:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree の root がありません"))
    if len(lt_containers) != 1:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree に ve-lt がありません"))

    root_id, branch_ids, leaf_ids = _extract_logic_tree_ids(body)
    if root_tags and root_id is None:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree root に data-ve-semantic-id がありません"))

    if leaf_count != sum(_semantic_id_from_attrs(attrs) is not None for _, attrs in leaf_tags):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree leaf に data-ve-semantic-id がありません"))
    if branch_count != len(branch_ids):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree 枝に data-ve-semantic-id がありません"))

    tree_ids = ([root_id] if root_id else []) + branch_ids + leaf_ids
    if len(tree_ids) != len(set(tree_ids)):
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree の意味 ID が重複しています"))
    for tid in tree_ids:
        if body.count(f'data-ve-semantic-id="{tid}"') != 1:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"logic-tree の意味 ID '{tid}' は DOM に1回だけ現れる必要があります"))

    expected_child_count = branch_count + leaf_count
    if len(child_tags) != expected_child_count:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"logic-tree の ve-lt-child は枝と leaf の合計と一致する必要があります "
                                      f"(found {len(child_tags)}, expected {expected_child_count})"))

    branches_with_leaves = sum(
        1 for _ in re.finditer(
            r'<div class="ve-lt-child">\s*<div class="[^"]*\bve-lt-branch\b[^"]*"[^>]*>.*?</div>\s*<div class="ve-lt-stub">',
            body,
            re.S,
        )
    )
    nodes_with_children = (1 if branch_count else 0) + branches_with_leaves
    if len(stub_tags) != nodes_with_children:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      f"logic-tree の ve-lt-stub は子を持つノード数と一致する必要があります "
                                      f"(found {len(stub_tags)}, expected {nodes_with_children})"))

    for _, attrs in stub_tags:
        for forbidden in _LOGIC_TREE_FORBIDDEN_STUB_ATTRS:
            if forbidden in attrs:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                              f"logic-tree stub に {forbidden} は許可されていません"))
                break

    root_pos = root_tags[0][0] if root_tags else -1
    lt_pos = lt_containers[0][0] if lt_containers else -1
    if root_pos >= 0 and lt_pos >= 0 and root_pos <= lt_pos:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                      "logic-tree の root は ve-lt 内である必要があります"))
    return diagnostics


class _SvgSubtreeParser(HTMLParser):
    """Validate one SVG subtree against the closed element/attribute allowlist."""

    def __init__(self, component_key: str = "slope@2", expected_viewbox: str | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.diagnostics: list[Diagnostic] = []
        self._svg_depth = 0
        self._component_key = component_key
        self._expected_viewbox = expected_viewbox

    def _reject(self, message: str) -> None:
        self.diagnostics.append(Diagnostic(RENDERER_SVG_VIOLATION, message))

    def _check_value(self, tag: str, name: str, value: str) -> None:
        if name == "viewBox":
            if self._component_key.startswith("grid-diagram") and self._expected_viewbox is None:
                return  # the missing/invalid data-ve-grid diagnostic already fails the document
            expected = self._expected_viewbox or _RENDERER_SVG_VIEWBOX.get(
                self._component_key, _RENDERER_SVG_VIEWBOX["slope@2"])
            if value != expected:
                self._reject(f"viewBox は '{expected}' の完全一致である必要があります")
        elif name == "preserveAspectRatio":
            if value != _SVG_PRESERVE_EXACT:
                self._reject(f"preserveAspectRatio は '{_SVG_PRESERVE_EXACT}' のみ許可されます")
        elif name == "text-anchor":
            if value not in _SVG_TEXT_ANCHOR:
                self._reject(f"text-anchor '{value}' は許可されていません")
        elif name == "r":
            if not _SVG_R_RE.match(value):
                self._reject(f"属性 r の値 '{value}' が不正です")
        elif name in {"x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "width", "height"}:
            if not _SVG_INT_COORD_RE.match(value):
                self._reject(f"座標属性 {name} の値 '{value}' は整数である必要があります")

    def _check_element(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag not in _SVG_ALLOWED_TAGS:
            self._reject(f"許可されていない SVG 要素 <{tag}>")
            return
        allowed = _SVG_ATTR_ALLOWLIST[tag]
        allowed_lower = {name.lower(): name for name in allowed}
        for name, value in attrs:
            if ":" in name:
                self._reject(f"名前空間属性 '{name}' は許可されていません")
                continue
            lname = name.lower()
            if lname not in allowed_lower:
                self._reject(f"<{tag}> に許可されていない属性 '{name}'")
                continue
            if value is None:
                self._reject(f"<{tag}> の属性 '{name}' に値が必要です")
                continue
            self._check_value(tag, allowed_lower[lname], value)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l == "svg":
            self._svg_depth += 1
            if self._svg_depth > 1:
                self._reject("入れ子の <svg> は許可されていません")
        if self._svg_depth > 0:
            self._check_element(tag_l, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "svg" and self._svg_depth > 0:
            self._svg_depth -= 1


def _section_attr(attrs: str, name: str) -> str | None:
    match = _ATTR_RE(name).search(attrs)
    return match.group(1) if match else None


@dataclass(frozen=True)
class _SequencePanelFragment:
    number: str
    start: int
    end: int
    markup: str


@dataclass(frozen=True)
class _SvgElementFragment:
    start: int
    end: int
    markup: str


@dataclass(frozen=True)
class _OpenPanelElement:
    tag: str
    start: int
    panel_number: str | None
    is_stepper: bool


class _SequencePanelParser(HTMLParser):
    """Slice panel subtrees without repairing or reserializing trusted markup."""

    def __init__(self, fragment: str) -> None:
        super().__init__(convert_charrefs=False)
        self.fragment = fragment
        self.line_starts = [0]
        self.line_starts.extend(
            match.end() for match in re.finditer("\n", fragment)
        )
        self.stack: list[_OpenPanelElement] = []
        self.panels: list[_SequencePanelFragment] = []
        self.svg_starts: list[int] = []
        self.svg_elements: list[_SvgElementFragment] = []
        self.has_stepper = False

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.line_starts[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name.lower(): (value or "") for name, value in attrs}
        inside_stepper = any(frame.is_stepper for frame in self.stack)
        is_stepper = "data-stepper" in values
        self.has_stepper = self.has_stepper or is_stepper
        panel_number = values.get("data-step") if inside_stepper and "data-step" in values else None
        start = self._offset()
        if tag.lower() == "svg":
            self.svg_starts.append(start)
        self.stack.append(_OpenPanelElement(
            tag=tag.lower(),
            start=start,
            panel_number=panel_number,
            is_stepper=is_stepper,
        ))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        frame = self.stack.pop()
        end = self.fragment.find(">", self._offset()) + 1
        if frame.tag == "svg":
            self.svg_elements.append(_SvgElementFragment(
                start=frame.start,
                end=end,
                markup=self.fragment[frame.start:end],
            ))
        if frame.panel_number is not None:
            self.panels.append(_SequencePanelFragment(
                number=frame.panel_number,
                start=frame.start,
                end=end,
                markup=self.fragment[frame.start:end],
            ))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag != tag:
                continue
            end = self.fragment.find(">", self._offset())
            end = len(self.fragment) if end == -1 else end + 1
            closed = self.stack[index:]
            del self.stack[index:]
            for frame in closed:
                if frame.tag == "svg" and tag == "svg":
                    self.svg_elements.append(_SvgElementFragment(
                        start=frame.start,
                        end=end,
                        markup=self.fragment[frame.start:end],
                    ))
                if frame.panel_number is not None:
                    self.panels.append(_SequencePanelFragment(
                        number=frame.panel_number,
                        start=frame.start,
                        end=end,
                        markup=self.fragment[frame.start:end],
                    ))
            return


def _sequence_structure(fragment: str) -> _SequencePanelParser:
    parser = _SequencePanelParser(fragment)
    parser.feed(fragment)
    parser.close()
    parser.panels.sort(key=lambda panel: panel.start)
    parser.svg_starts.sort()
    parser.svg_elements.sort(key=lambda svg: svg.start)
    return parser


def _sequence_panels(fragment: str) -> tuple[bool, tuple[_SequencePanelFragment, ...]]:
    parser = _sequence_structure(fragment)
    return parser.has_stepper, tuple(sorted(parser.panels, key=lambda panel: panel.start))


def _panel_diagnostics(
    diagnostics: list[Diagnostic],
    panel_number: str | None,
) -> list[Diagnostic]:
    if panel_number is None:
        return diagnostics
    return [
        Diagnostic(item.code, f"panel {panel_number}: {item.message}", item.path)
        for item in diagnostics
    ]


def _validate_svg_subtree(fragment: str, component_key: str = "slope@2",
                          expected_viewbox: str | None = None) -> list[Diagnostic]:
    parser = _SvgSubtreeParser(component_key=component_key, expected_viewbox=expected_viewbox)
    parser.feed(fragment)
    parser.close()
    return parser.diagnostics


def _validate_closed_svg(
    fragment: str,
    *,
    component_key: str,
    expected_id: str | None,
    expected_viewbox: str | None = None,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    if component_key.startswith("grid-diagram") and expected_viewbox is None:
        return [Diagnostic(RENDERER_SVG_VIOLATION, "grid-diagram の図に期待される viewBox を計算できません")]
    svg_match = _SVG_OPEN_RE.match(fragment)
    if svg_match is None:
        return [Diagnostic(RENDERER_SVG_VIOLATION, "<svg> 開始タグを解析できません")]
    svg_attrs = svg_match.group(1)
    if "xmlns" in svg_attrs or "xmlns:" in svg_attrs:
        diagnostics.append(Diagnostic(RENDERER_SVG_VIOLATION, "xmlns 宣言は許可されていません"))
    if expected_id is not None:
        sid = _section_attr(svg_attrs, "id")
        if sid != expected_id:
            diagnostics.append(Diagnostic(
                RENDERER_SVG_VIOLATION,
                f"<svg> id は '{expected_id}' である必要があります",
            ))
    diagnostics.extend(_validate_svg_subtree(fragment, component_key, expected_viewbox))
    return diagnostics


def _grid_viewbox_from(markup: str, limit: int) -> str | None:
    """Expected viewBox from the first data-ve-grid in ``markup``; None if absent or too large."""
    match = _GRID_ATTR_RE.search(markup)
    if match is None:
        return None
    cols, rows = int(match.group(1)), int(match.group(2))
    if cols > limit or rows > limit:
        return None
    return grid_viewbox(cols, rows)


def _validate_ask_thumbnails(attrs: str, body: str) -> list[Diagnostic]:
    """Option pictures: one grid-diagram SVG per thumbnail figure, in decision asks only."""
    if _section_attr(attrs, "data-ve-ask-type") != "decision":
        return [Diagnostic(RENDERER_SVG_VIOLATION, "選択肢の図は decision ask にだけ置けます")]
    diagnostics: list[Diagnostic] = []
    section_id = _section_attr(attrs, "id") or ""
    figures = list(_THUMB_FIGURE_RE.finditer(body))
    inside = sum(len(_SVG_OPEN_RE.findall(match.group(2))) for match in figures)
    if inside != len(_SVG_OPEN_RE.findall(body)):
        diagnostics.append(Diagnostic(RENDERER_SVG_VIOLATION, "選択肢の図の外に <svg> があります"))
    id_re = re.compile(re.escape(section_id) + r"-opt-[1-9][0-9]*-svg")
    for match in figures:
        figure_attrs, figure_body = match.group(1), match.group(2)
        if _section_attr(figure_attrs, "data-ve-figure") is not None:
            diagnostics.extend(check_thumb(match.group(0), f"{unescape(section_id)}-opt-"))
            continue
        expected = _grid_viewbox_from(figure_attrs, MAX_THUMB_GRID)
        if _section_attr(figure_attrs, "data-ve-component") != "grid-diagram" or expected is None:
            diagnostics.append(Diagnostic(RENDERER_SVG_VIOLATION,
                                          "選択肢の図は3×3以内の grid-diagram である必要があります"))
            continue
        svgs = list(_SVG_OPEN_RE.finditer(figure_body))
        end = figure_body.find("</svg>", svgs[0].end()) if len(svgs) == 1 else -1
        if end == -1:
            diagnostics.append(Diagnostic(RENDERER_SVG_VIOLATION, "選択肢の図には閉じた <svg> がちょうど1つ必要です"))
            continue
        if not id_re.fullmatch(_section_attr(svgs[0].group(1), "id") or ""):
            diagnostics.append(Diagnostic(
                RENDERER_SVG_VIOLATION,
                f"選択肢の図の <svg> id は '{section_id}-opt-<番号>-svg' の形である必要があります"))
        diagnostics.extend(_validate_closed_svg(
            figure_body[svgs[0].start():end + len("</svg>")],
            component_key="grid-diagram@2", expected_id=None, expected_viewbox=expected,
        ))
    return diagnostics


def validate_renderer_svg(content: str) -> list[Diagnostic]:
    """Enforce allowlisted SVG placement and per-element attribute grammars."""
    diagnostics: list[Diagnostic] = []
    for match in _WRAPPER_SECTION_RE.finditer(content):
        attrs = match.group(1) + match.group(3)
        kind = match.group(2)
        body = match.group(4)
        component = _section_attr(attrs, "data-ve-component")
        version = _section_attr(attrs, "data-ve-contract-version")
        instance = _section_attr(attrs, "data-ve-instance")
        component_key = f"{component}@{version}" if component and version else ""
        if kind == "figure":
            continue  # check_figures reads every picture of these sections
        if kind == "ask" and _SVG_OPEN_RE.search(body):
            diagnostics.extend(_validate_ask_thumbnails(attrs, body))
            continue
        allowed = (
            kind == "canonical"
            and component_key in RENDERER_SVG_ALLOWLIST
        )
        if not allowed:
            if _SVG_OPEN_RE.search(body):
                diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    f"許可されていないセクションに <svg> があります ({kind}/{component_key or 'unknown'})",
                ))
            continue
        structure = _sequence_structure(body)
        if structure.has_stepper:
            panels = tuple(structure.panels)
            if not panels:
                diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    f"{component or 'canonical'} sequence に panel がありません",
                ))
                continue
            closed_by_start = {svg.start: svg for svg in structure.svg_elements}
            for svg_start in structure.svg_starts:
                if any(panel.start <= svg_start < panel.end for panel in panels):
                    continue
                diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    f"{component} sequence の SVG は panel 外に置けません",
                ))
                svg = closed_by_start.get(svg_start)
                if svg is None:
                    diagnostics.append(Diagnostic(
                        RENDERER_SVG_VIOLATION,
                        "panel 外の <svg> が閉じられていません",
                    ))
                    continue
                diagnostics.extend(_validate_closed_svg(
                    svg.markup,
                    component_key=component_key,
                    expected_id=None,
                ))
            for panel in panels:
                unit_diagnostics: list[Diagnostic] = []
                if not re.fullmatch(r"[1-9][0-9]*", panel.number):
                    unit_diagnostics.append(Diagnostic(
                        RENDERER_SVG_VIOLATION,
                        f"data-step '{panel.number}' は正の10進整数である必要があります",
                    ))
                panel_svg_starts = [
                    start for start in structure.svg_starts
                    if panel.start <= start < panel.end
                ]
                if len(panel_svg_starts) != 1:
                    unit_diagnostics.append(Diagnostic(
                        RENDERER_SVG_VIOLATION,
                        f"{component} セクションの <svg> は1個である必要があります",
                    ))
                expected_id = f"{instance}-svg--p{panel.number}" if instance else ""
                for svg_start in panel_svg_starts:
                    svg = closed_by_start.get(svg_start)
                    if svg is None:
                        unit_diagnostics.append(Diagnostic(
                            RENDERER_SVG_VIOLATION,
                            "<svg> が閉じられていません",
                        ))
                        continue
                    unit_diagnostics.extend(_validate_closed_svg(
                        svg.markup,
                        component_key=component_key,
                        expected_id=expected_id,
                    ))
                diagnostics.extend(_panel_diagnostics(unit_diagnostics, panel.number))
            continue

        unit_diagnostics: list[Diagnostic] = []
        expected_viewbox = None
        if component == "grid-diagram":
            expected_viewbox = _grid_viewbox_from(body, MAX_GRID)
            if expected_viewbox is None:
                unit_diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    "grid-diagram の figure に1〜6の data-ve-grid がありません",
                ))
        svg_matches = list(_SVG_OPEN_RE.finditer(body))
        if len(svg_matches) != 1:
            unit_diagnostics.append(Diagnostic(
                RENDERER_SVG_VIOLATION,
                f"{component} セクションの <svg> は1個である必要があります",
            ))
        for svg_match in svg_matches:
            svg_attrs = svg_match.group(1)
            if "xmlns" in svg_attrs or "xmlns:" in svg_attrs:
                unit_diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    "xmlns 宣言は許可されていません",
                ))
            expected_id = f"{instance}-svg" if instance else ""
            sid = _section_attr(svg_attrs, "id")
            if sid != expected_id:
                unit_diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    f"<svg> id は '{expected_id}' である必要があります",
                ))
            start = svg_match.start()
            end = body.find("</svg>", svg_match.end())
            if end == -1:
                unit_diagnostics.append(Diagnostic(
                    RENDERER_SVG_VIOLATION,
                    "<svg> が閉じられていません",
                ))
                continue
            subtree = body[start:end + len("</svg>")]
            unit_diagnostics.extend(_validate_svg_subtree(subtree, component_key, expected_viewbox))
        diagnostics.extend(unit_diagnostics)
    outside = content
    for match in _WRAPPER_SECTION_RE.finditer(content):
        outside = outside.replace(match.group(0), "")
    if _SVG_OPEN_RE.search(outside):
        diagnostics.append(Diagnostic(
            RENDERER_SVG_VIOLATION,
            "セクション外の <svg> は許可されていません",
        ))
    return diagnostics


def _check_slope_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    row_blocks = re.findall(
        r'<g\s+([^>]*\bve-slope-row\b[^>]*)>(.*?)</g>',
        body,
        re.DOTALL,
    )
    item_count = len(row_blocks)
    if item_count < 1 or item_count > 5:
        diagnostics.append(Diagnostic(
            SLOPE_STRUCTURE_VIOLATION,
            f"slope は1〜5項目である必要があります (found {item_count})",
        ))
    for attrs, inner in row_blocks:
        if 'data-ve-semantic-id="' not in attrs:
            diagnostics.append(Diagnostic(
                SLOPE_STRUCTURE_VIOLATION,
                "slope 項目に data-ve-semantic-id がありません",
            ))
        line_items = re.findall(r'<line\s+[^>]*\bve-slope-item\b', inner)
        if len(line_items) != 1:
            diagnostics.append(Diagnostic(
                SLOPE_STRUCTURE_VIOLATION,
                "slope 項目は line.ve-slope-item を1本だけ持つ必要があります",
            ))
    svg_matches = list(_SVG_OPEN_RE.finditer(body))
    if len(svg_matches) != 1:
        diagnostics.append(Diagnostic(
            SLOPE_STRUCTURE_VIOLATION,
            "slope には <svg> がちょうど1つ必要です",
        ))
    return diagnostics


def _check_grid_diagram_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []

    def fail(message: str) -> None:
        diagnostics.append(Diagnostic(GRID_DIAGRAM_STRUCTURE_VIOLATION, message))

    if len(_SVG_OPEN_RE.findall(body)) != 1:
        fail("grid-diagram には <svg> がちょうど1つ必要です")
    nodes = re.findall(r"<g\s+([^>]*\bve-gd-node\b[^>]*)>(.*?)</g>", body, re.DOTALL)
    if not 2 <= len(nodes) <= 12:
        fail(f"grid-diagram のノードは2〜12個である必要があります (found {len(nodes)})")
    for attrs, inner in nodes:
        if 'data-ve-semantic-id="' not in attrs:
            fail("grid-diagram ノードに data-ve-semantic-id がありません")
        if len(re.findall(r"<rect\s+[^>]*\bve-gd-node-box\b", inner)) != 1:
            fail("grid-diagram ノードは rect.ve-gd-node-box を1つだけ持つ必要があります")
    edges = re.findall(r"<g\s+[^>]*\bve-gd-edge\b", body)
    markers = re.findall(r"<g\s+[^>]*\bve-gd-marker\b[^>]*>(.*?)</g>", body, re.DOTALL)
    regions = re.findall(r'<g\s+class="ve-gd-region"', body)
    for kind, count in (("node", len(nodes)), ("region", len(regions)), ("edge", len(edges)),
                        ("marker", len(markers))):
        if len(re.findall(rf'<li class="ve-gd-rel-{kind}"', body)) != count:
            fail("grid-diagram の読み上げ一覧が図と一致しません")
            break
    numbers = [re.sub(r"<[^>]+>", "", inner).strip() for inner in markers]
    if any(re.fullmatch(r"[1-5]", n) is None for n in numbers) or len(set(numbers)) != len(numbers):
        fail("grid-diagram の番号は1〜5の重複しない数字である必要があります")
    return diagnostics


def _check_bars_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    if 'class="ve-fig-title"' not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "bars に ve-fig-title がありません"))
    if 'class="ve-fig-unit"' not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "bars に ve-fig-unit がありません"))

    row_blocks = re.findall(
        r'<div\s+([^>]*\bve-bars-row\b[^>]*)>(.*?)</div>',
        body,
        re.DOTALL,
    )
    item_count = len(row_blocks)
    if item_count < 1 or item_count > 10:
        diagnostics.append(Diagnostic(
            BARS_WIDTH_CLASSES,
            f"bars は1〜10項目である必要があります (found {item_count})",
        ))

    highlight_count = len(re.findall(
        r'\bve-bars-fill\b[^>]*\bve-dg-highlight\b|\bve-dg-highlight\b[^>]*\bve-bars-fill\b',
        body,
    ))
    if highlight_count > 1:
        diagnostics.append(Diagnostic(
            BARS_WIDTH_CLASSES,
            "bars の highlight は最大1つです",
        ))

    for attrs, inner in row_blocks:
        if 'data-ve-semantic-id="' not in attrs:
            diagnostics.append(Diagnostic(
                BARS_WIDTH_CLASSES,
                "bars 行に data-ve-semantic-id がありません",
            ))
        fill_match = re.search(r'\bve-bars-fill\b[^>]*\b(ve-bars-w-\d+)\b', inner)
        if fill_match is None:
            fill_match = re.search(r'\b(ve-bars-w-\d+)\b[^>]*\bve-bars-fill\b', inner)
        if fill_match is None:
            diagnostics.append(Diagnostic(
                BARS_WIDTH_CLASSES,
                "bars 行に ve-bars-fill と幅クラスがありません",
            ))
            continue
        width_token = fill_match.group(1)
        try:
            width_pct = int(width_token.removeprefix("ve-bars-w-"))
        except ValueError:
            diagnostics.append(Diagnostic(BARS_WIDTH_CLASSES, f"不正な幅クラス '{width_token}'"))
            continue
        if width_pct < 0 or width_pct > 100:
            diagnostics.append(Diagnostic(
                BARS_WIDTH_CLASSES,
                f"bars 幅クラスは 0..100 である必要があります (found {width_pct})",
            ))
    return diagnostics


def _notes_semantic_ids(body: str, notes_class: str) -> set[str]:
    notes_match = re.search(
        rf'<ul[^>]*class="[^"]*\b{re.escape(notes_class)}\b[^"]*"[^>]*>(.*?)</ul>',
        body,
        re.DOTALL,
    )
    if notes_match is None:
        return set()
    return set(re.findall(r'data-ve-semantic-id="([^"]+)"', notes_match.group(1)))


def _check_evidence_map_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    card_blocks = re.findall(
        r'<div\s+([^>]*\bve-em-item\b[^>]*)>(.*?)</div>',
        body,
        re.DOTALL,
    )
    card_count = len(card_blocks)
    if card_count < 2 or card_count > 4:
        diagnostics.append(Diagnostic(
            EVIDENCE_MAP_STRUCTURE_VIOLATION,
            f"evidence-map は根拠2〜4件である必要があります (found {card_count})",
        ))

    if "ve-em-evidence-card" in body or "ve-em-link" in body:
        diagnostics.append(Diagnostic(
            EVIDENCE_MAP_STRUCTURE_VIOLATION,
            "evidence-map に旧クラス ve-em-evidence-card / ve-em-link が残っています",
        ))

    body_blocks = re.findall(r'<div\s+([^>]*\bve-em-body\b[^>]*)>', body)
    if len(body_blocks) != 1:
        diagnostics.append(Diagnostic(
            EVIDENCE_MAP_STRUCTURE_VIOLATION,
            "evidence-map に ve-em-body がちょうど1つ必要です",
        ))

    conclusion_blocks = re.findall(r'<div\s+([^>]*\bve-em-conclusion\b[^>]*)>', body)
    if len(conclusion_blocks) != 1:
        diagnostics.append(Diagnostic(
            EVIDENCE_MAP_STRUCTURE_VIOLATION,
            "evidence-map には結論カードがちょうど1つ必要です",
        ))

    note_ids = _notes_semantic_ids(body, "ve-evidence-map-notes")
    branch_classes = ("ve-em-solid", "ve-em-dashed", "ve-em-dotted")
    for attrs, inner in card_blocks:
        if "data-ve-from" in attrs or "data-ve-to" in attrs:
            diagnostics.append(Diagnostic(
                EVIDENCE_MAP_STRUCTURE_VIOLATION,
                "evidence カードに data-ve-from/to は許可されていません",
            ))
        if not any(branch in attrs for branch in branch_classes):
            diagnostics.append(Diagnostic(
                EVIDENCE_MAP_STRUCTURE_VIOLATION,
                "evidence カードに枝線クラス ve-em-solid|dashed|dotted がありません",
            ))
        cert_ref_match = re.search(r'data-ve-certainty-ref="([^"]+)"', attrs)
        if cert_ref_match is None:
            diagnostics.append(Diagnostic(
                EVIDENCE_MAP_STRUCTURE_VIOLATION,
                "evidence カードに data-ve-certainty-ref がありません",
            ))
        elif cert_ref_match.group(1) not in note_ids:
            diagnostics.append(Diagnostic(
                EVIDENCE_MAP_STRUCTURE_VIOLATION,
                f"certaintyRef '{cert_ref_match.group(1)}' が注記に解決できません",
            ))
        source_ref_match = re.search(r'data-ve-source-ref="([^"]+)"', attrs)
        if source_ref_match is not None and source_ref_match.group(1) not in note_ids:
            diagnostics.append(Diagnostic(
                EVIDENCE_MAP_STRUCTURE_VIOLATION,
                f"sourceRef '{source_ref_match.group(1)}' が注記に解決できません",
            ))
        cert_spans = re.findall(
            r'<span\s+([^>]*\bve-cert\b[^>]*)>(.*?)</span>',
            inner,
            re.DOTALL,
        )
        if len(cert_spans) != 1:
            diagnostics.append(Diagnostic(
                EVIDENCE_MAP_STRUCTURE_VIOLATION,
                "evidence カードに ve-cert 要素がちょうど1つ必要です",
            ))
        else:
            _attrs, cert_inner = cert_spans[0]
            if not _visible_text(cert_inner):
                diagnostics.append(Diagnostic(
                    EVIDENCE_MAP_STRUCTURE_VIOLATION,
                    "evidence カードの ve-cert 要素に可視テキストがありません",
                ))
    return diagnostics


def _check_matrix_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    if "ve-mx-grid" in body:
        grid_match = re.search(r'class="[^"]*\bve-mx-grid\b[^"]*\bve-mx-cols-(\d+)\b', body)
        if grid_match is None:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "concept matrix に ve-mx-cols-N クラスが必要です"))
        else:
            ncol = int(grid_match.group(1))
            if ncol < 2 or ncol > 4:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, f"concept matrix の列数は2〜4である必要があります (found {ncol})"))
            colheads = re.findall(r'class="[^"]*\bve-mx-colhead\b', body)
            rowheads = re.findall(r'class="[^"]*\bve-mx-rowhead\b', body)
            cells = re.findall(r'class="[^"]*\bve-mx-cell\b', body)
            if len(colheads) != ncol:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "concept matrix の列見出し数が列数と一致しません"))
            if not rowheads:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "concept matrix に行見出しがありません"))
            if not cells:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "concept matrix にセルがありません"))
        if "ve-matrix-relations visually-hidden" not in body:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "concept matrix に visually-hidden 関係リストが必要です"))
    elif "ve-matrix-scroll" in body:
        if "<table>" not in body:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "dense matrix に table がありません"))
    return diagnostics


def _check_kpi_artifact(body: str, parser: _DomSemanticParser) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []

    item_count = len(re.findall(r'class="ve-kpi-item"', body))
    if item_count < 1 or item_count > 5:
        diagnostics.append(Diagnostic(
            KPI_ITEM_LIMIT,
            f"kpi は1〜5項目である必要があります (found {item_count})",
        ))

    if item_count >= 1:
        ring_count = len(re.findall(r'class="ve-kpi-ring"', body))
        num_count = len(re.findall(r'class="ve-kpi-num"', body))
        cap_count = len(re.findall(r'class="ve-kpi-cap"', body))
        num_blocks = re.findall(r'<span[^>]*\bve-kpi-num\b[^>]*>.*?</span>', body, re.DOTALL)
        small_in_num_count = sum(1 for block in num_blocks if "<small>" in block)
        semantic_count = len(re.findall(r'class="ve-kpi-item"[^>]*data-ve-semantic-id="', body))
        if ring_count != item_count:
            diagnostics.append(Diagnostic(KPI_STRUCTURE_VIOLATION, "kpi 項目に ve-kpi-ring がありません"))
        if num_count != item_count:
            diagnostics.append(Diagnostic(KPI_STRUCTURE_VIOLATION, "kpi 項目に ve-kpi-num がありません"))
        if small_in_num_count != item_count:
            diagnostics.append(Diagnostic(KPI_STRUCTURE_VIOLATION, "kpi 項目に単位 small がありません"))
        if cap_count != item_count:
            diagnostics.append(Diagnostic(KPI_STRUCTURE_VIOLATION, "kpi 項目に ve-kpi-cap がありません"))
        if semantic_count != item_count:
            diagnostics.append(Diagnostic(KPI_STRUCTURE_VIOLATION, "kpi 項目に data-ve-semantic-id がありません"))
    return diagnostics


COMPONENT_ARTIFACT_CHECKS = {
    "enumeration": _check_enumeration_artifact,
    "chevron": _check_chevron_artifact,
    "pyramid": _check_pyramid_artifact,
    "stairs": _check_stairs_artifact,
    "waterfall": _check_waterfall_artifact,
    "logic-tree": _check_logic_tree_artifact,
    "slope": _check_slope_artifact,
    "bars": _check_bars_artifact,
    "kpi": _check_kpi_artifact,
    "evidence-map": _check_evidence_map_artifact,
    "grid-diagram": _check_grid_diagram_artifact,
}

_CANONICAL_SECTION_RE = re.compile(
    r'<section\b[^>]*data-ve-section-kind="canonical"[^>]*>(.*?)</section>', re.DOTALL)


def _validate_artifact_unit(
    body: str,
    component: str,
    *,
    panel_number: str | None = None,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    component_ids = {cid for cid in _COMPONENTS}
    parser = _parse_dom(body, panel_number=panel_number)
    if component == "flow":
        if parser.incomplete_edge:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "flow 辺の from/to/relation が揃っていません"))
        for frm, to, _rel in parser.edges:
            if frm not in parser.node_ids:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, f"flow 辺の from '{frm}' が同一フロー内のノードを参照していません"))
            if to not in parser.node_ids:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, f"flow 辺の to '{to}' が同一フロー内のノードを参照していません"))
    elif component == "matrix":
        if parser.cell_incomplete:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "matrix セルの行/列の関連付けが欠けています"))
        for ref in parser.row_refs:
            if ref not in parser.semantic_ids:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, f"cell.row 参照 '{ref}' がヘッダに存在しません"))
        for ref in parser.col_refs:
            if ref not in parser.semantic_ids:
                diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, f"cell.column 参照 '{ref}' がヘッダに存在しません"))
        diagnostics.extend(_check_matrix_artifact(body, parser))
    elif component in component_ids:
        if parser.incomplete_edge or parser.edges:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"{component} セクションに flow 辺属性は許可されていません"))
        if parser.cell_incomplete or parser.row_refs or parser.col_refs:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"{component} セクションに matrix セル属性は許可されていません"))
        checker = COMPONENT_ARTIFACT_CHECKS.get(component)
        if checker is not None:
            diagnostics.extend(checker(body, parser))
    if "<figcaption" not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "canonical セクションに caption がありません"))
    if "data-ve-semantic-id=" not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "canonical セクションに意味 ID がありません"))
    if component in component_ids:
        if f"ve-{component}-notes" not in body:
            diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH,
                                          f"canonical セクションに確度/出典の注記がありません"))
    elif "ve-matrix-notes" not in body and "ve-flow-notes" not in body:
        diagnostics.append(Diagnostic(ARTIFACT_SEMANTIC_MISMATCH, "canonical セクションに確度/出典の注記がありません"))
    return diagnostics


def validate_artifact_semantics(content: str) -> list[Diagnostic]:
    """Artifact-only static/semantic integrity, usable without an in-memory manifest.

    Within each canonical section: flow edges must carry from/to/relation and both
    endpoints must be node semantic IDs of that same flow; matrix cells must carry
    both row and column IDs referencing real headers; non-flow/matrix components must
    not carry flow/matrix relationship attributes; and caption/certainty/source
    notes must survive.
    """
    diagnostics: list[Diagnostic] = []
    for body in _CANONICAL_SECTION_RE.findall(content):
        component_match = _COMPONENT_RE.search(body)
        component = component_match.group(1) if component_match else ""
        has_stepper, panels = _sequence_panels(body)
        if not has_stepper:
            diagnostics.extend(_validate_artifact_unit(body, component))
            continue
        if not panels:
            diagnostics.append(Diagnostic(
                ARTIFACT_SEMANTIC_MISMATCH,
                "canonical sequence に panel がありません",
            ))
            continue
        for panel in panels:
            unit_diagnostics: list[Diagnostic] = []
            panel_components = _COMPONENT_RE.findall(panel.markup)
            if panel_components != [component]:
                unit_diagnostics.append(Diagnostic(
                    ARTIFACT_SEMANTIC_MISMATCH,
                    f"{component} component instance が1個必要です",
                ))
            unit_diagnostics.extend(_validate_artifact_unit(
                panel.markup,
                component,
                panel_number=panel.number,
            ))
            diagnostics.extend(_panel_diagnostics(unit_diagnostics, panel.number))
    return diagnostics


def validate_notation_rules(content: str) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    for block in re.findall(r"<(?:p|li)\b[^>]*>.*?</(?:p|li)>", content, re.S):
        if block.count('class="dg-em"') > 1:
            diagnostics.append(Diagnostic(
                code="notation-emphasis-limit",
                message="文中強調 dg-em は1説明文に1つまでです。",
                path="content"))
    for figure in re.findall(r"<figure\b.*?</figure>", content, re.S):
        if figure.count("ve-dg-highlight") > 1:
            diagnostics.append(Diagnostic(
                code="notation-highlight-limit",
                message="teal ハイライトは1図1箇所までです。",
                path="content"))
    if re.search(r"<strong>(確定|推定)[:：]", content):
        diagnostics.append(Diagnostic(
            code="notation-certainty-vocabulary",
            message="確度語彙は 確認済み/推論/未確認 の3語に統一してください。",
            path="content"))
    return diagnostics


def _extract_title_text(document: str) -> str | None:
    """Return the text inside the TITLE:BEGIN/END slot, or None if markers absent."""
    begin, end = "<!-- TITLE:BEGIN -->", "<!-- TITLE:END -->"
    if document.count(begin) != 1 or document.count(end) != 1:
        return None
    body = document[document.index(begin) + len(begin):document.index(end)].strip()
    lower = body.lower()
    if lower.startswith("<title>") and lower.endswith("</title>"):
        return body[len("<title>"):-len("</title>")].strip()
    m = re.search(r"<title\b[^>]*>(.*?)</title>", body, re.IGNORECASE | re.S)
    return m.group(1).strip() if m else (body or None)


def check_final_document(raw: bytes | str, skeleton: bytes | str, registry, expected=None,
                         components_dir: Path | None = None) -> list[Diagnostic]:
    """Run the four-layer checker. Legacy documents pass unchanged.

    Layers: (1) safety/fixed regions, (2) IR/selection is enforced at build time,
    (3) component/manifest — manifest-to-DOM when ``expected`` is present, final
    provenance/semantic attributes otherwise, plus group-3 document structure,
    (4) flattened-document safety.
    """
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    skel = skeleton.decode("utf-8") if isinstance(skeleton, bytes) else skeleton
    if not is_component_document(text):
        return []
    from .skeletons import FIRST_MOTION_VERSION, declared_skeleton_version, resolve_skeleton
    resolved = resolve_skeleton(text, skel)
    diagnostics: list[Diagnostic] = []
    if resolved is None:
        diagnostics.append(Diagnostic(
            FIXED_REGION_MISMATCH,
            f"未知の skeleton 版です: {declared_skeleton_version(text)}",
        ))
        resolved = skel
    skel = resolved
    slots, marker_diags = extract_controlled_slots(text)
    diagnostics += marker_diags
    diagnostics += normalized_fixed_regions(text, skel)
    content = slots.get("content", "")
    if "content" in slots:
        diagnostics += validate_content_markup(content)
        diagnostics += validate_final_provenance(content)
        diagnostics += validate_artifact_semantics(content)
        diagnostics += validate_renderer_svg(content)
        diagnostics += check_figures(content, motion=declared_skeleton_version(skel) >= FIRST_MOTION_VERSION)
        diagnostics += validate_notation_rules(content)
        from .document_checks import (
            _MAX_VISUAL_STAGE_DIAGNOSTICS,
            check_document_structure,
            check_visual_stage_document_css,
        )
        expected_records = expected.expected_records if expected is not None else None
        structure_diagnostics = check_document_structure(
            content, title=_extract_title_text(text), expected=expected_records,
            skeleton_version=declared_skeleton_version(skel),
        )
        diagnostics += structure_diagnostics
        visual_stage_used = sum(
            item.message.startswith("visual-stage ")
            for item in structure_diagnostics
        )
        diagnostics += check_visual_stage_document_css(
            content,
            slots.get("styles", ""),
            skel,
            max_diagnostics=max(0, _MAX_VISUAL_STAGE_DIAGNOSTICS - visual_stage_used),
        )
    diagnostics += validate_controlled_assets(slots, registry, components_dir)
    if expected is not None:
        from .final_checks import check_manifest_to_dom
        diagnostics += check_manifest_to_dom(content, slots, expected)
    return diagnostics
