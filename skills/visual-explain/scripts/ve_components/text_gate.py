"""Ask new documents for a figure, or for a written reason to stay text.

Only sections the author is writing now are judged; documents that already
exist are never re-read by this gate. It names a form and how to choose, and
never turns text into a figure by itself.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Sequence

from .diagnostics import FIGURE_CONTRACT_VIOLATION, TEXT_REASON_REQUIRED, ContractError, Diagnostic
from .figures.model import FORMS, FigureSection, FlowFigure
from .figures.validation import MAX_CLAIM
from .metrics import VOID_TAGS
from .model import (
    AskSection, CanonicalSection, ClosingSection, CompatibilitySection, FirstScreenSection, GridDiagramPayload, NarrativeSection,
)

MIN_LIST_ITEMS = 3
_MAX_NAME_CHARS = 20
_CLAIM_HINT = "（言い切る一文を40字以内で）"
_NAME_HINT = "（名前を12字以内で）"
_CASE_NAME_HINT = "（ここに場合{}の名前を16字以内で書く）"
_OUTCOME_HINT = "（だから何が起きるかを60字以内の1文で）"
_CERTAINTY_HINT = "（confirmed / inferred / unverified から選ぶ）"
_OR_REASON = "文字のまま残すなら、理由を textReason（10〜80字）に書いてください"
_LISTS = frozenset({"ul", "ol"})
_HEADINGS = frozenset({"h2", "h3"})
_VISUAL_STAGE = "visual-stage"
# What follows the second number of a time or a ratio: "10：30に", "3：1で".
_AFTER_A_TIME = re.compile(r"\d+(?:$|\s|に|から|まで|の|で|〜|、|。)")


@dataclass(frozen=True)
class GateFinding:
    diagnostic: Diagnostic
    example: str = ""                           # one line of JSON, printed whole
    heading: str = "points の書き換え例"        # what the example is


class AuthoringError(ContractError):
    """The gate's refusal; ``examples`` stay outside the length-bounded diagnostics."""

    def __init__(self, findings: list[GateFinding], also: Sequence[Diagnostic] = ()):
        super().__init__([*(finding.diagnostic for finding in findings), *also])
        self.examples = tuple((finding.heading, finding.example) for finding in findings if finding.example)


@dataclass
class _Block:
    tag: str                                    # h2 / h3 / ul / ol / table
    text: str = ""
    items: list[str] = field(default_factory=list)


class _Outline(HTMLParser):
    """Headings, lists and tables of one narrative, in the order they start.

    A list item keeps only its own text: a nested list is a list of its own.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[_Block] = []
        self._stack: list[tuple[str, _Block | None]] = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        if tag == "li":
            # The browser closes an open item at the next one of the same list.
            for index in range(len(self._stack) - 1, -1, -1):
                if self._stack[index][0] in _LISTS:
                    break
                if self._stack[index][0] == "li":
                    del self._stack[index:]
                    break
        block = None
        if tag in _HEADINGS or tag in _LISTS or tag == "table":
            block = _Block(tag)
            self.blocks.append(block)
        elif tag == "li":
            block = next((b for t, b in reversed(self._stack) if t in _LISTS), None)
            if block is not None:
                block.items.append("")
        elif "certainty" in (dict(attrs).get("class") or "").split():
            tag = "certainty:" + tag
        self._stack.append((tag, block))

    def handle_endtag(self, tag):
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] in (tag, "certainty:" + tag):
                del self._stack[index:]
                return

    def handle_data(self, data):
        for tag, block in reversed(self._stack):
            if tag.startswith("certainty:") or tag in _LISTS or tag == "table":
                return
            if tag == "li" and block is not None:
                block.items[-1] += data
                return
            if tag in _HEADINGS:
                block.text += data
                return


def _outline(markup: str) -> list[_Block]:
    parser = _Outline()
    parser.feed(markup)
    parser.close()
    for block in parser.blocks:
        block.text = " ".join(block.text.split())
        block.items = [" ".join(item.split()) for item in block.items]
    return parser.blocks


def _between_numbers(text: str, index: int) -> bool:
    """True when the colon belongs to a time or a ratio; "手順2：3回確認する" has a name that ends in a number."""
    before, after = text[:index].strip(), text[index + 1:]
    if not (text[index - 1].isdigit() and after[:1].isdigit()):
        return False
    return text[index] == ":" or before.isdigit() or _AFTER_A_TIME.match(after) is not None


def _name_and_note(text: str) -> tuple[str, str] | None:
    """Split "name: note"; a clock time, a ratio or a URL is not one."""
    for index, char in enumerate(text[:_MAX_NAME_CHARS + 1]):
        if char not in "：:" or not index or text.startswith("//", index + 1):
            continue
        if not _between_numbers(text, index):
            name, note = text[:index].strip(), text[index + 1:].strip()
            return (name, note) if name and note else None
    return None


def _points_example(section_id: str, heading: str, items: list[str]) -> str:
    rows = []
    for item in items:
        name, note = _name_and_note(item) or (_NAME_HINT, item)
        rows.append({"name": name, "note": note})
    claim = heading if 0 < len(heading) <= MAX_CLAIM else _CLAIM_HINT
    return json.dumps({"kind": "points", "id": section_id, "claim": claim, "certainty": _CERTAINTY_HINT, "items": rows},
                      ensure_ascii=False)


def _forward(figure: FlowFigure, start: str, goal: str | None = None) -> list[str]:
    """The boxes from ``start`` along the first written lines to ``goal``, or to where the flow ends."""
    if start == goal:
        return [start]
    following = [edge.target for edge in figure.edges if edge.kind != "back" and edge.source == start]
    if goal is None:
        return [start, *(_forward(figure, following[0]) if following else [])]
    for target in following:
        rest = _forward(figure, target, goal)
        if rest:
            return [start, *rest]
    return []


def _two_ways(figure: FlowFigure) -> list[list[str]]:
    """The way straight through and the first one that parts from it; empty when there is only one."""
    entered = {edge.target for edge in figure.edges if edge.kind != "back"}
    start = next(node.id for node in figure.nodes if node.id not in entered)
    straight = _forward(figure, start)
    for edge in sorted(figure.edges, key=lambda edge: edge.kind != "back"):
        before = _forward(figure, start, edge.source) if edge.kind != "next" else []
        way = [*before, *_forward(figure, edge.target)]
        if before and way != straight:
            return [straight, way]
    return []


def _case_finding(section: FigureSection) -> GateFinding:
    example = [{"name": _CASE_NAME_HINT.format(number), "way": way, "outcome": _OUTCOME_HINT}
               for number, way in enumerate(_two_ways(section.body), start=1)]
    return GateFinding(
        Diagnostic(FIGURE_CONTRACT_VIOLATION,
                   f"流れ図 '{section.id}' には分かれ道があります。読み手が選べるように、場合を2〜4件 cases に書いてください（name・way・outcome）。"
                   "場合に分けても分かることが増えないなら、理由を casesReason（10〜80字）に書いてください", f"figure[{section.id}]"),
        '"cases": ' + json.dumps(example, ensure_ascii=False) if example else "",
        f"cases の書き換え例（図 '{section.id}' の flow に足す）")


def _block_findings(section: NarrativeSection, blocks: list[_Block], accepts_figures: bool) -> list[GateFinding]:
    findings, heading = [], ""

    def add(message: str, example: str = "") -> None:
        findings.append(GateFinding(
            Diagnostic(TEXT_REASON_REQUIRED, f"{message}。{_OR_REASON}", f"narrative[{section.id}]"), example))

    for block in blocks:
        if block.tag in _HEADINGS:
            heading = block.text
        elif block.tag == "table":
            add("表が HTML のまま書かれています。matrix で書いてください")
        elif len(block.items) < MIN_LIST_ITEMS:
            continue
        elif block.tag == "ol":
            add(f"番号付きリストが{len(block.items)}項目あります。順番だけなら chevron、分岐や担当の違いがあれば flow で書いてください")
        elif 2 * sum(_name_and_note(item) is not None for item in block.items) > len(block.items):
            if accepts_figures:
                add(f"「名前：説明」の箇条書きが{len(block.items)}項目あります。kind: \"points\" で書いてください（書き換え例を下に出します）",
                    _points_example(section.id, heading, block.items))
            else:
                add(f"「名前：説明」の箇条書きが{len(block.items)}項目あります。matrix などの図で書いてください")
    return findings


@dataclass
class _Part:
    """One heading and everything that belongs to it (spec 7)."""
    heading: str
    owner: NarrativeSection | None = None       # None: nothing here can be asked for a figure
    figure: bool = False


def _parts(sections: tuple[object, ...], outlines: dict[str, list[_Block]]) -> list[_Part]:
    parts: list[_Part] = []
    current: _Part | None = None

    def start(part: _Part) -> _Part:
        parts.append(part)
        return part

    for section in sections:
        if isinstance(section, FirstScreenSection):
            current = None
        elif isinstance(section, (AskSection, ClosingSection)):
            current = start(_Part(""))
        elif isinstance(section, FigureSection):
            if current is not None and current.owner is not None and not current.heading:
                current.figure = True           # a lead-in line belongs to the figure it introduces
            current = start(_Part(section.claim, figure=True))
        elif isinstance(section, CanonicalSection):
            current = current or start(_Part(""))
            current.figure = True
        elif isinstance(section, CompatibilitySection):
            if current is None or any(block.tag == "h2" for block in _outline(section.markup)):
                current = start(_Part(""))
            current.figure = True
        elif isinstance(section, NarrativeSection):
            headings = [block for block in outlines[section.id] if block.tag in _HEADINGS]
            if current is None and (not headings or headings[0].tag != "h2"):
                current = start(_Part(headings[0].text if headings else "", owner=section))
            for block in headings:
                if block.tag == "h2":
                    current = start(_Part(block.text, owner=section))
    return parts


def check_new_document(sections: tuple[object, ...], *, profile: str = "strict") -> list[GateFinding]:
    """Everything in a newly written document that should be a figure or needs a written reason."""
    accepts_figures = profile != _VISUAL_STAGE  # that profile still draws only the older figures
    findings: list[GateFinding] = []
    narratives = [section for section in sections if isinstance(section, NarrativeSection)]
    outlines = {section.id: _outline(section.markup) for section in narratives}
    for section in sections:
        if isinstance(section, CanonicalSection) and accepts_figures and section.ir.selection.component in FORMS:
            form = section.ir.selection.component
            findings.append(GateFinding(Diagnostic(
                FIGURE_CONTRACT_VIOLATION,
                f"{form} は新しい書き方に変わりました。kind: \"figure\"、form: \"{form}\" で書いてください"
                "（書き方は references/patterns.md）", f"canonical[{section.ir.id}]")))
        elif isinstance(section, AskSection) and accepts_figures:
            if any(isinstance(option.figure, GridDiagramPayload) for option in section.options):
                findings.append(GateFinding(Diagnostic(
                    FIGURE_CONTRACT_VIOLATION,
                    "選択肢の図は新しい書き方に変わりました。grid と id 付きの線をやめ、nodes の label を name にしてください",
                    f"ask[{section.id}]")))
        elif isinstance(section, FigureSection) and isinstance(section.body, FlowFigure) and accepts_figures:
            if section.body.parts_ways and not (section.body.cases or section.body.cases_reason):
                findings.append(_case_finding(section))
        elif isinstance(section, NarrativeSection) and section.text_reason is None:
            findings.extend(_block_findings(section, outlines[section.id], accepts_figures))
    for part in _parts(sections, outlines):
        if part.owner is not None and not part.figure and part.owner.text_reason is None:
            name = f"見出し「{part.heading}」の節" if part.heading else "見出しのない本文"
            findings.append(GateFinding(Diagnostic(
                TEXT_REASON_REQUIRED,
                f"{name}に図がありません。references/patterns.md の選び方を見て図を足すか、前の図の details へ移してください。{_OR_REASON}",
                f"narrative[{part.owner.id}]")))
    return findings
