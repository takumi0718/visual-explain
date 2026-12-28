"""Strict, standard-library validation of assembly requests and canonical IR.

Parsing turns raw JSON into typed model values only after rejecting
booleans-as-integers, unknown fields, blank IDs, duplicate IDs, bad references,
absent common slots, and renderer-shaped authoring fields. Relationship
direction and component choice are never inferred from prose.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from types import MappingProxyType

from .diagnostics import (
    CHEVRON_STRUCTURE_VIOLATION,
    DUPLICATE_SEMANTIC_ID,
    ENUMERATION_STRUCTURE_VIOLATION,
    ENUMERATION_EMPHASIS_NOT_FOUND,
    FORBIDDEN_AUTHORING_FIELD,
    INVALID_COMPATIBILITY_PROVENANCE,
    INVALID_COMPONENT_PAYLOAD,
    INVALID_FLOW_EDGE,
    INVALID_MATRIX_REFERENCE,
    INVALID_NARRATIVE_SECTION,
    INVALID_RELATIONSHIP_DECLARATION,
    LOGIC_TREE_STRUCTURE_VIOLATION,
    MATRIX_CONCEPT_LENGTH,
    MISSING_REQUIRED_SLOT,
    REDUNDANT_TEXT,
    PYRAMID_STRUCTURE_VIOLATION,
    QUANTITATIVE_UNIT_REQUIRED,
    SLOPE_STRUCTURE_VIOLATION,
    EVIDENCE_MAP_STRUCTURE_VIOLATION,
    STAIRS_STRUCTURE_VIOLATION,
    WATERFALL_ARITHMETIC_MISMATCH,
    WATERFALL_STRUCTURE_VIOLATION,
    BARS_ITEM_LIMIT,
    KPI_ITEM_LIMIT,
    GRID_DIAGRAM_STRUCTURE_VIOLATION,
    ContractError,
    DiagnosticCollector,
)
from .figures.model import FigureSection
from .figures.validation import validate_figure_section, validate_points_section
from .flow_layout import assign_rails, check_row_budget, check_topology, edge_spans, order_index
from .grid_layout import MAX_GRID, MAX_THUMB_GRID, check_layout
from .numeric import is_numeric, to_decimal, waterfall_axis_max, waterfall_scale_values
from .model import (
    AccessibilityInfo,
    AssemblyRequest,
    AxisEntry,
    CanonicalIR,
    CanonicalSection,
    CertaintyAssertion,
    ChevronPayload,
    ChevronStep,
    CompatibilityProvenance,
    CompatibilitySection,
    DocumentMetadata,
    EmphasisAnnotation,
    EnumerationItem,
    EnumerationPayload,
    ExplicitSelection,
    FlowEdge,
    FlowGroup,
    FlowNode,
    FlowPayload,
    LogicTreeBranch,
    LogicTreeLeaf,
    LogicTreePayload,
    LogicTreeRoot,
    EvidenceConclusion,
    EvidenceItem,
    EvidenceMapPayload,
    GridDiagramPayload,
    GridEdge,
    GridMarker,
    GridNode,
    GridRegion,
    FirstScreenSection,
    Overview,
    OverviewMarker,
    ClosingBlock,
    ClosingSection,
    AskClaim,
    AskOption,
    AskSection,
    AskStep,
    Assertion,
    NarrativeSection,
    SlopeAxes,
    SlopeItem,
    SlopePayload,
    BarsItem,
    BarsPayload,
    KpiItem,
    KpiPayload,
    MatrixCell,
    MatrixPayload,
    PyramidPayload,
    PyramidTier,
    RelationshipDeclaration,
    SequenceDeclaration,
    SequenceStep,
    Source,
    StairsPayload,
    StairsStage,
    WaterfallEndpoint,
    WaterfallPayload,
    WaterfallStep,
)

_VOCAB_PATH = Path(__file__).resolve().parents[1].parent / "references" / "component-vocabulary.json"


def load_vocabulary() -> dict:
    return json.loads(_VOCAB_PATH.read_text("utf-8"))


VOCABULARY = load_vocabulary()
_COMPONENTS = VOCABULARY["components"]
_PAYLOAD_KEYS = frozenset(_COMPONENTS.keys())
_KIND_TO_COMPONENT = {c["relationshipKind"]: name for name, c in _COMPONENTS.items()}
_ALL_CAPABILITIES = {cap for c in _COMPONENTS.values() for cap in c["capabilities"]}
_FLOW_RELATIONS = frozenset(_COMPONENTS["flow"]["capabilities"])
_COMPAT_SOURCES = set(VOCABULARY["compatibility"]["sources"])
_COMPAT_REASONS = set(VOCABULARY["compatibility"]["reasons"])

# Annotation limit constants (must stay in sync with component-ir.schema.json).
MAX_TAKEAWAY_TARGETS = 3
MAX_EMPHASIS_ITEMS = 3
MAX_EMPHASIS_LABEL_CHARS = 40
MAX_VISUAL_STAGE_NARRATIVE_SECTIONS = 2
MAX_VISUAL_STAGE_NARRATIVE_CHARS = 200

# Renderer / DOM / coordinate-shaped keys that must never appear in canonical IR.
FORBIDDEN_AUTHORING_KEYS = {
    "html", "markup", "innerhtml", "outerhtml", "template",
    "css", "style", "styles", "classname", "class",
    "script", "scripts", "js", "javascript", "onclick", "on",
    "x", "y", "z", "coord", "coords", "coordinate", "coordinates",
    "position", "top", "left", "right", "bottom", "width", "height",
    "dom", "svg", "path", "transform", "renderer",
}

_IR_KEYS = {
    "id", "relationship", "selection", "caption", "certainty", "sources", "accessibility",
    "matrix", "flow", "enumeration", "chevron", "pyramid", "stairs", "waterfall", "logic-tree",
    "slope", "bars", "kpi", "evidence-map", "grid-diagram",
    "takeawayTargetIds", "takeawayScope", "emphasis",
    "claim", "sequence", "assertions",
}
_SEQUENCE_KEYS = {"mode", "steps"}
_SEQUENCE_STEP_KEYS = {"id", "label", "targetIds"}
_ASSERTION_KEYS = {"id", "text", "coverIds"}
_STAGE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
SEQUENCE_MODES = frozenset(VOCABULARY["sequenceModes"])
# Single source of truth for panel DOM-ID rewriting and later normalization.
# Attributes absent from this map are opaque and must not be rewritten.
SEQUENCE_REFERENCE_ATTRIBUTES = MappingProxyType({
    "id": "dom-id",
    "href": "fragment",
    "xlink:href": "fragment",
    "for": "single-idref",
    "aria-labelledby": "idref-list",
    "aria-describedby": "idref-list",
    "aria-owns": "idref-list",
    "data-connect": "connector-declaration",
    "data-ve-node-id": "single-idref",
    "data-ve-from": "single-idref",
    "data-ve-to": "single-idref",
    "clip-path": "url-reference",
    "mask": "url-reference",
    "filter": "url-reference",
    "marker-start": "url-reference",
    "marker-mid": "url-reference",
    "marker-end": "url-reference",
    "fill": "url-reference",
    "stroke": "url-reference",
    "style": "inline-url-reference",
})
_SEQUENCE_COMPONENTS = {
    "path-spotlight": frozenset({"flow"}),
    "state-lens": frozenset({"flow", "matrix", "stairs"}),
    "delta-accumulate": frozenset({"waterfall", "bars"}),
}
_RELATIONSHIP_KEYS = {"kind", "capabilities"}
_SELECTION_KEYS = {"component", "version", "matchedCapabilities"}
_CERTAINTY_KEYS = {"id", "level", "statement"}
_SOURCE_KEYS = {"id", "label", "detail"}
_ACCESSIBILITY_KEYS = {"label", "summary"}
_AXIS_KEYS = {"id", "label"}
_CELL_KEYS = {"id", "rowId", "columnId", "content", "certaintyRef", "sourceRef"}
_MATRIX_KEYS = {"rows", "columns", "cells", "highlightId", "presentation", "showColumnHeaders"}
_FLOW_KEYS = {"nodes", "edges", "groups", "startId", "readingOrder"}
_NODE_KEYS = {"id", "label", "group"}
_EDGE_KEYS = {"id", "from", "to", "relation", "label"}
_GROUP_KEYS = {"id", "label"}
_ENUMERATION_KEYS = {"items", "presentation", "blockContent"}
_ENUMERATION_ITEM_KEYS = {"id", "label", "title", "description", "descriptionEmphasis"}
_CHEVRON_KEYS = {"steps", "orientation", "blockContent", "loop"}
_CHEVRON_STEP_KEYS = {"id", "label", "title", "description", "descriptionEmphasis"}
_PYRAMID_KEYS = {"tiers"}
_PYRAMID_TIER_KEYS = {"id", "label", "sub"}
_STAIRS_KEYS = {"stages", "highlightId"}
_STAIRS_STAGE_KEYS = {"id", "label"}
_WATERFALL_KEYS = {"displayPrecision", "start", "steps", "end", "title", "unitLabel", "axisTicks"}
_WATERFALL_ENDPOINT_KEYS = {"id", "label", "value", "valueText"}
_WATERFALL_STEP_KEYS = {"id", "label", "delta", "valueText", "tone"}
_WATERFALL_TONES = frozenset({"positive", "warning", "neutral"})
_LOGIC_TREE_KEYS = {"root", "branches"}
_LOGIC_TREE_ROOT_KEYS = {"id", "label"}
_LOGIC_TREE_BRANCH_KEYS = {"id", "label", "leaves"}
_LOGIC_TREE_LEAF_KEYS = {"id", "text"}
_SLOPE_KEYS = {"axes", "items", "title", "unitLabel", "highlightId"}
_SLOPE_AXES_KEYS = {"fromLabel", "toLabel"}
_SLOPE_ITEM_KEYS = {"id", "label", "fromValue", "toValue", "fromValueText", "toValueText", "tone"}
_BARS_KEYS = {"title", "unitLabel", "items", "highlightId"}
_BARS_ITEM_KEYS = {"id", "label", "value", "valueText"}
_KPI_KEYS = {"items"}
_KPI_ITEM_KEYS = {"id", "value", "unit", "caption"}
_EVIDENCE_MAP_KEYS = {"conclusion", "evidence"}
_EVIDENCE_CONCLUSION_KEYS = {"id", "label"}
_EVIDENCE_ITEM_KEYS = {"id", "label", "certaintyRef", "sourceRef"}
_SLOPE_TONES = frozenset({"positive", "warning", "neutral"})
_DOCUMENT_KEYS = {"id", "title", "summary", "type", "profile"}
_DOCUMENT_TYPES = frozenset({"proposal", "system", "research"})
_DOCUMENT_PROFILES = frozenset({"strict", "extended", "visual-stage"})
_ASSEMBLY_KEYS = {"schemaVersion", "document", "sections"}
_COMPAT_SECTION_KEYS = {"kind", "id", "markup", "provenance"}
_PROVENANCE_KEYS = {"source", "reason", "format"}
_CANONICAL_SECTION_KEYS = {"kind", "ir"}
_NARRATIVE_SECTION_KEYS = {"kind", "id", "markup", "textReason"}
_TEXT_REASON_CHARS = (10, 80)
_FIRST_SCREEN_SECTION_KEYS = {"kind", "id", "conclusion", "overview"}
_OVERVIEW_KEYS = {"section", "markers"}
_OVERVIEW_MARKER_KEYS = {"n", "label", "target"}
_ASSEMBLY_SCHEMA_VERSION = 2
_MAX_CONCLUSION_SENTENCES = 3
_MAX_CONCLUSION_SENTENCE_CHARS = 80
_MAX_OVERVIEW_MARKERS = 5
_MAX_OVERVIEW_LABEL_CHARS = 30
_SENTENCE_RE = re.compile(r"[^。！？!?]+[。！？!?]")
_CLOSING_SECTION_KEYS = {"kind", "id", "blocks"}
_CLOSING_BLOCK_KEYS = {"heading", "items"}
_ASK_SECTION_KEYS = {
    "kind", "id", "askType", "question", "options", "defaultId", "noDefaultReason", "evidence",
    "steps", "claim", "verify",
}
_ASK_OPTION_KEYS = {"id", "label", "benefit", "tradeoff", "withdrawn", "figure"}
_ASK_STEP_KEYS = {"role", "roleLabel", "text"}
_ASK_CLAIM_KEYS = {"text", "certainty"}
_ASK_TYPES = frozenset({"decision", "request", "hypothesis"})
_ASK_ROLES = frozenset({"user", "agent", "third-party"})
_ASK_CERTAINTY = frozenset({"confirmed", "inferred", "unverified"})
_DECISION_ONLY_KEYS = frozenset({"question", "options", "defaultId", "noDefaultReason", "evidence"})
_MAX_DECISION_ASKS = 4
_MAX_EVIDENCE_CHARS = 200
_EVIDENCE_RE = re.compile(r"[^\s:：「」]+:\d+|「[^」]+」")
_REQUEST_ONLY_KEYS = frozenset({"steps"})
_HYPOTHESIS_ONLY_KEYS = frozenset({"claim", "verify"})
_CLOSING_REQUIRED = {
    "proposal": ("リスクと弱い前提", "不確かな点"),
    "system": ("限界・確度",),
    "research": ("限界・反証・確度",),
}
_SENTENCE_TERMINATORS = frozenset("。！？!?")

# Reserved tokens for narrative / freeform author markup (Global Constraints).
_RESERVED_CLASSES = frozenset({"first-screen", "closing-section", "ask", "link-domain", "decision-panel",
                               "conclusion", "overview-markers", "ask-kind", "ask-badge",
                               "ask-withdrawn-note", "ask-memo", "ask-prefix",
                               # Text in these is not counted by metrics (screen-reader twins).
                               "visually-hidden", "ve-gd-relations"})
_RESERVED_DATA_EXACT = frozenset({
    "data-connect",
    "data-connect-scope",
    "data-stepper",
    "data-step",
    "data-step-action",
    "data-ask",
    "data-theme",
    "data-lane",
    "data-tone",
})
_RESERVED_DATA_PREFIXES = ("data-ve-", "data-ask-", "data-theme-", "data-step-")


def _is_reserved_data_attr(name: str) -> bool:
    n = name.lower()
    if n in _RESERVED_DATA_EXACT:
        return True
    return any(n.startswith(prefix) for prefix in _RESERVED_DATA_PREFIXES)


def _canonical_reserved_attr_name(name: str) -> str:
    """Pick a stable diagnostic label for a reserved data attribute."""
    n = name.lower()
    if n.startswith("data-ve-"):
        return "data-ve-*"
    if n.startswith("data-ask"):
        return "data-ask" if n == "data-ask" else "data-ask-*"
    if n.startswith("data-theme"):
        return "data-theme" if n == "data-theme" else "data-theme-*"
    if n.startswith("data-step") and n not in {"data-stepper"}:
        return n if n in {"data-step", "data-step-action"} else "data-step-*"
    return n


class _AuthorMarkupBanParser(HTMLParser):
    """Collect h1/title and optional reserved class/data-attribute bans."""

    def __init__(self, *, forbid_reserved: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.forbid_reserved = forbid_reserved
        self.has_h1 = False
        self.has_title = False
        self.reserved_classes: list[str] = []
        self.reserved_attrs: list[str] = []
        self._seen_classes: set[str] = set()
        self._seen_attrs: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check(tag, attrs)

    def _check(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "h1":
            self.has_h1 = True
        elif t == "title":
            self.has_title = True
        if not self.forbid_reserved:
            return
        # Collect every class= value (including duplicate attributes). Collapsing
        # to a dict would keep only the last value and let
        # class="first-screen" class="safe" bypass the reserved-class ban.
        classes: set[str] = set()
        for name, value in attrs:
            if (name or "").lower() == "class" and value:
                classes.update(value.split())
        for cls in classes & _RESERVED_CLASSES:
            if cls not in self._seen_classes:
                self._seen_classes.add(cls)
                self.reserved_classes.append(cls)
        for name, _value in attrs:
            attr_name = (name or "").lower()
            if attr_name == "class":
                continue
            if _is_reserved_data_attr(attr_name):
                label = _canonical_reserved_attr_name(attr_name)
                if label not in self._seen_attrs:
                    self._seen_attrs.add(label)
                    self.reserved_attrs.append(label)


class _BlockNumberAttrParser(HTMLParser):
    """Find a start tag carrying an attribute named exactly ``data-ve-blk``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if any((name or "").lower() == "data-ve-blk" for name, _value in attrs):
            self.found = True

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _has_block_number_attr(markup: str) -> bool:
    parser = _BlockNumberAttrParser()
    parser.feed(markup)
    parser.close()
    return parser.found


class _PlainTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain_text_character_count(parts) -> int:
    """Count decoded author text exactly, including boundary whitespace."""
    return len("".join(parts))


def _plain_text_length(markup: str) -> int:
    parser = _PlainTextParser()
    parser.feed(markup)
    parser.close()
    return _plain_text_character_count(parser.parts)


def scan_author_markup_bans(
    markup: str,
    *,
    section_label: str,
    forbid_reserved: bool,
    code: str,
) -> list[tuple[str, str]]:
    """Return (code, message) pairs for author-markup structure bans.

    Used by IR validation and by ``validate_content_markup`` (via flags) so
    narrative/compatibility author markup and final-document content can share
    the rule set without applying reserved-token bans to rendered wrappers.
    """
    parser = _AuthorMarkupBanParser(forbid_reserved=forbid_reserved)
    parser.feed(markup)
    parser.close()
    out: list[tuple[str, str]] = []
    if parser.has_h1:
        out.append((
            code,
            f"{section_label} に <h1> は置けません（h1 は first-screen 専有）",
        ))
    if parser.has_title:
        out.append((
            code,
            f"{section_label} に <title> は置けません",
        ))
    for cls in parser.reserved_classes:
        out.append((code, f"{section_label} に予約 class {cls} は置けません"))
    for attr in parser.reserved_attrs:
        out.append((code, f"{section_label} に予約属性 {attr} は置けません"))
    return out


def _validate_document_structure(sections_raw: list, col: DiagnosticCollector) -> None:
    """Enforce first-screen at [0] exactly once and closing at the end exactly once."""
    kinds = [
        item.get("kind") if isinstance(item, dict) else None
        for item in sections_raw
    ]
    first_indices = [i for i, k in enumerate(kinds) if k == "first-screen"]
    if len(first_indices) != 1 or first_indices[0] != 0:
        col.add(
            INVALID_COMPONENT_PAYLOAD,
            "first-screen は先頭にちょうど1個必要です",
            "assembly.sections",
        )
    closing_indices = [i for i, k in enumerate(kinds) if k == "closing"]
    if len(closing_indices) != 1 or closing_indices[0] != len(kinds) - 1:
        col.add(
            INVALID_COMPONENT_PAYLOAD,
            "closing は最後にちょうど1個必要です",
            "assembly.sections",
        )


def _validate_visual_stage_document(
    sections_raw: list[object],
    sections: list[object],
    col: DiagnosticCollector,
) -> None:
    if len(sections_raw) < 2 or not isinstance(sections_raw[1], dict) or sections_raw[1].get("kind") != "canonical":
        col.add(
            INVALID_COMPONENT_PAYLOAD,
            "visual-stage は first-screen の直後に canonical 主図が必要です",
            "assembly.sections",
        )

    narrative_count = 0
    for index, raw in enumerate(sections_raw):
        if not isinstance(raw, dict):
            continue
        kind = raw.get("kind")
        if kind == "compatibility":
            col.add(
                INVALID_COMPONENT_PAYLOAD,
                "visual-stage では compatibility section を使用できません",
                f"assembly.sections[{index}]",
            )
        elif kind == "narrative":
            narrative_count += 1
            markup = raw.get("markup")
            if isinstance(markup, str) and _plain_text_length(markup) > MAX_VISUAL_STAGE_NARRATIVE_CHARS:
                col.add(
                    INVALID_NARRATIVE_SECTION,
                    f"visual-stage の narrative plain text は{MAX_VISUAL_STAGE_NARRATIVE_CHARS}字以内です",
                    f"assembly.sections[{index}]",
                )
    if narrative_count > MAX_VISUAL_STAGE_NARRATIVE_SECTIONS:
        col.add(
            INVALID_NARRATIVE_SECTION,
            f"visual-stage の narrative section は最大{MAX_VISUAL_STAGE_NARRATIVE_SECTIONS}件です",
            "assembly.sections",
        )

    seen_step_ids: set[str] = set()
    seen_assertion_ids: set[str] = set()
    for section in sections:
        if not isinstance(section, CanonicalSection):
            continue
        sequence = section.ir.sequence
        if sequence is not None:
            for step in sequence.steps:
                if step.id in seen_step_ids:
                    col.add(
                        DUPLICATE_SEMANTIC_ID,
                        f"step.id '{step.id}' は文書内で重複しています",
                        "assembly.sections",
                    )
                seen_step_ids.add(step.id)
        if section.ir.assertions is not None:
            for assertion in section.ir.assertions:
                if assertion.id in seen_assertion_ids:
                    col.add(
                        DUPLICATE_SEMANTIC_ID,
                        f"assertion.id '{assertion.id}' は文書内で重複しています",
                        "assembly.sections",
                    )
                seen_assertion_ids.add(assertion.id)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _nonblank_str(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _is_single_sentence(value: str) -> bool:
    """True iff value ends with a sentence terminator and contains exactly one."""
    if not value or value[-1] not in _SENTENCE_TERMINATORS:
        return False
    return sum(1 for ch in value if ch in _SENTENCE_TERMINATORS) == 1


def split_sentences(text: str) -> tuple[str, ...] | None:
    """Split on 。！？!?; None when any text is left without a terminator or a sentence is empty."""
    parts = tuple(_SENTENCE_RE.findall(text))
    if not parts or "".join(parts) != text:
        return None
    return parts


def _check_keys(obj: dict, allowed: set[str], path: str, col: DiagnosticCollector,
                payload_code: str = INVALID_COMPONENT_PAYLOAD) -> None:
    for key in obj:
        if key in allowed:
            continue
        if str(key).lower() in FORBIDDEN_AUTHORING_KEYS:
            col.add(FORBIDDEN_AUTHORING_FIELD, f"認可されない生成系フィールド '{key}'", path)
        else:
            col.add(payload_code, f"未知のフィールド '{key}'", path)


# ---------------------------------------------------------------------------
# Canonical IR
# ---------------------------------------------------------------------------


def validate_canonical_section(raw: object) -> CanonicalIR:
    col = DiagnosticCollector()
    ir = _validate_canonical_ir(raw, "ir", col)
    col.raise_if_any()
    assert ir is not None
    return ir


_ANNOTATION_TARGET_LABELS = {
    "matrix": "セル",
    "flow": "ノード/エッジ",
    "enumeration": "項目",
    "chevron": "ステップ",
    "pyramid": "層",
    "stairs": "段",
    "waterfall": "開始/段/終了",
    "logic-tree": "枝/葉",
    "slope": "項目",
    "bars": "項目",
    "kpi": "項目",
    "evidence-map": "結論/根拠",
}


def _run_payload_validator(
    payload_kind: str,
    raw: dict,
    path: str,
    col: DiagnosticCollector,
    relationship: RelationshipDeclaration | None,
) -> object | None:
    validator = _PAYLOAD_VALIDATORS.get(payload_kind)
    if validator is None:
        col.add(INVALID_COMPONENT_PAYLOAD, f"未登録のペイロード種別 '{payload_kind}'", path)
        return None
    payload_path = f"{path}.{payload_kind}"
    payload_raw = raw.get(payload_kind)
    if payload_kind == "flow":
        acyclic = relationship is not None and "ordered-transition" in relationship.capabilities
        return validator(payload_raw, payload_path, col, acyclic=acyclic)
    if payload_kind == "chevron":
        return validator(payload_raw, payload_path, col, relationship=relationship)
    return validator(payload_raw, payload_path, col)


def _parse_sequence(raw: object, path: str, col: DiagnosticCollector) -> SequenceDeclaration | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "sequence はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _SEQUENCE_KEYS, path, col)
    mode = raw.get("mode")
    steps_raw = raw.get("steps")
    if "mode" not in raw:
        col.add(MISSING_REQUIRED_SLOT, "sequence.mode は必須です", path)
    elif not isinstance(mode, str) or mode not in SEQUENCE_MODES:
        col.add(INVALID_COMPONENT_PAYLOAD, f"未知の sequence.mode '{mode}'", path)
    if "steps" not in raw:
        col.add(MISSING_REQUIRED_SLOT, "sequence.steps は必須です", path)
    elif not isinstance(steps_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "sequence.steps は配列である必要があります", path)
    if not isinstance(steps_raw, list):
        return None
    if not 2 <= len(steps_raw) <= 8:
        col.add(INVALID_COMPONENT_PAYLOAD, "sequence.steps は2〜8件である必要があります", path)
    steps: list[SequenceStep] = []
    seen_step_ids: set[str] = set()
    for index, item in enumerate(steps_raw):
        step_path = f"{path}.steps[{index}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "sequence step はオブジェクトである必要があります", step_path)
            continue
        _check_keys(item, _SEQUENCE_STEP_KEYS, step_path, col)
        step_id = item.get("id")
        if "id" not in item:
            col.add(MISSING_REQUIRED_SLOT, "step.id は必須です", step_path)
        elif not isinstance(step_id, str) or _STAGE_ID_RE.fullmatch(step_id) is None:
            col.add(INVALID_COMPONENT_PAYLOAD, "step.id の形式が不正です", step_path)
        elif step_id in seen_step_ids:
            col.add(DUPLICATE_SEMANTIC_ID, f"step.id '{step_id}' が重複しています", step_path)
        if isinstance(step_id, str):
            seen_step_ids.add(step_id)
        label = item.get("label")
        if "label" not in item:
            col.add(MISSING_REQUIRED_SLOT, "step.label は必須です", step_path)
        elif not isinstance(label, str) or not 1 <= len(label) <= 40:
            col.add(INVALID_COMPONENT_PAYLOAD, "step.label は1〜40字である必要があります", step_path)
        target_ids = item.get("targetIds")
        if "targetIds" not in item:
            col.add(MISSING_REQUIRED_SLOT, "step.targetIds は必須です", step_path)
            target_ids = []
        elif not isinstance(target_ids, list):
            col.add(INVALID_COMPONENT_PAYLOAD, "step.targetIds は配列である必要があります", step_path)
            target_ids = []
        elif not target_ids:
            col.add(INVALID_COMPONENT_PAYLOAD, "step.targetIds は非空である必要があります", step_path)
        clean_target_ids: list[str] = []
        seen_targets: set[str] = set()
        for target_id in target_ids:
            if not isinstance(target_id, str) or not target_id:
                col.add(INVALID_COMPONENT_PAYLOAD, "step.targetIds の各要素は非空文字列である必要があります", step_path)
                continue
            if target_id in seen_targets:
                col.add(INVALID_COMPONENT_PAYLOAD, f"step.targetIds '{target_id}' が重複しています", step_path)
            seen_targets.add(target_id)
            clean_target_ids.append(target_id)
        steps.append(SequenceStep(
            id=step_id if isinstance(step_id, str) else "",
            label=label if isinstance(label, str) else "",
            target_ids=tuple(clean_target_ids),
        ))
    if not isinstance(mode, str) or mode not in SEQUENCE_MODES:
        return None
    return SequenceDeclaration(mode=mode, steps=tuple(steps))


def _parse_assertions(raw: object, path: str, col: DiagnosticCollector) -> tuple[Assertion, ...] | None:
    if not isinstance(raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "assertions は配列である必要があります", path)
        return None
    if not raw:
        col.add(INVALID_COMPONENT_PAYLOAD, "assertions は非空の配列である必要があります", path)
    assertions: list[Assertion] = []
    for index, item in enumerate(raw):
        assertion_path = f"{path}[{index}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "assertion はオブジェクトである必要があります", assertion_path)
            continue
        _check_keys(item, _ASSERTION_KEYS, assertion_path, col)
        assertion_id = item.get("id")
        if "id" not in item:
            col.add(MISSING_REQUIRED_SLOT, "assertion.id は必須です", assertion_path)
        elif not isinstance(assertion_id, str) or _STAGE_ID_RE.fullmatch(assertion_id) is None:
            col.add(INVALID_COMPONENT_PAYLOAD, "assertion.id の形式が不正です", assertion_path)
        assertion_text = item.get("text")
        if "text" not in item:
            col.add(MISSING_REQUIRED_SLOT, "assertion.text は必須です", assertion_path)
        elif not isinstance(assertion_text, str) or not 1 <= len(assertion_text) <= 80:
            col.add(INVALID_COMPONENT_PAYLOAD, "assertion.text は1〜80字である必要があります", assertion_path)
        cover_ids = item.get("coverIds")
        if "coverIds" not in item:
            col.add(MISSING_REQUIRED_SLOT, "assertion.coverIds は必須です", assertion_path)
            cover_ids = []
        elif not isinstance(cover_ids, list):
            col.add(INVALID_COMPONENT_PAYLOAD, "assertion.coverIds は配列である必要があります", assertion_path)
            cover_ids = []
        elif not cover_ids:
            col.add(INVALID_COMPONENT_PAYLOAD, "assertion.coverIds は非空である必要があります", assertion_path)
        clean_cover_ids: list[str] = []
        seen_cover_ids: set[str] = set()
        for cover_id in cover_ids:
            if not isinstance(cover_id, str) or not cover_id:
                col.add(INVALID_COMPONENT_PAYLOAD, "assertion.coverIds の各要素は非空文字列である必要があります", assertion_path)
                continue
            if cover_id in seen_cover_ids:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"assertion.coverIds '{cover_id}' が重複しています",
                    assertion_path,
                )
            seen_cover_ids.add(cover_id)
            clean_cover_ids.append(cover_id)
        assertions.append(Assertion(
            id=assertion_id if isinstance(assertion_id, str) else "",
            text=assertion_text if isinstance(assertion_text, str) else "",
            cover_ids=tuple(clean_cover_ids),
        ))
    return tuple(assertions)


def _validate_assertion_semantics(
    claim: str | None,
    assertions: tuple[Assertion, ...] | None,
    payload_kind: str,
    payload: object | None,
    path: str,
    col: DiagnosticCollector,
) -> None:
    if assertions is None:
        return
    payload_ids = _payload_semantic_ids(payload_kind, payload)
    for assertion in assertions:
        for cover_id in assertion.cover_ids:
            if cover_id not in payload_ids:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"coverId '{cover_id}' は payload semantic id ではありません",
                    path,
                )
    if claim is not None and claim not in {assertion.text for assertion in assertions}:
        col.add(
            INVALID_COMPONENT_PAYLOAD,
            "claim は assertions のいずれかの text と一致する必要があります",
            path,
        )


def _payload_semantic_ids(payload_kind: str, payload: object | None) -> set[str]:
    if payload is None:
        return set()
    if payload_kind == "matrix":
        return {
            *(item.id for item in payload.rows),
            *(item.id for item in payload.columns),
            *(item.id for item in payload.cells),
        }
    if payload_kind == "flow":
        return {
            *(item.id for item in payload.nodes),
            *(item.id for item in payload.edges),
            *(item.id for item in payload.groups),
        }
    if payload_kind == "enumeration":
        return {item.id for item in payload.items}
    if payload_kind == "chevron":
        return {item.id for item in payload.steps}
    if payload_kind == "pyramid":
        return {item.id for item in payload.tiers}
    if payload_kind == "stairs":
        return {item.id for item in payload.stages}
    if payload_kind == "waterfall":
        return {payload.start.id, payload.end.id, *(item.id for item in payload.steps)}
    if payload_kind == "logic-tree":
        ids = {payload.root.id, *(item.id for item in payload.branches)}
        for branch in payload.branches:
            ids.update(item.id for item in branch.leaves)
        return ids
    if payload_kind in {"slope", "bars", "kpi"}:
        return {item.id for item in payload.items}
    if payload_kind == "evidence-map":
        return {payload.conclusion.id, *(item.id for item in payload.evidence)}
    if payload_kind == "grid-diagram":
        return {*(n.id for n in payload.nodes), *(r.id for r in payload.regions), *(e.id for e in payload.edges)}
    return set()


def _sequence_target_ids(payload_kind: str, payload: object | None, mode: str) -> set[str]:
    if payload is None:
        return set()
    if mode == "path-spotlight" and payload_kind == "flow":
        return {item.id for item in payload.nodes}
    if mode == "state-lens":
        if payload_kind == "flow":
            return {item.id for item in payload.nodes}
        if payload_kind == "matrix":
            return {item.id for item in payload.cells}
        if payload_kind == "stairs":
            return {item.id for item in payload.stages}
    if mode == "delta-accumulate":
        if payload_kind == "waterfall":
            return {payload.start.id, payload.end.id, *(item.id for item in payload.steps)}
        if payload_kind == "bars":
            return {item.id for item in payload.items}
    return set()


def _validate_path_spotlight(
    sequence: SequenceDeclaration,
    payload: FlowPayload,
    path: str,
    col: DiagnosticCollector,
) -> None:
    edges = {(edge.source, edge.target) for edge in payload.edges}
    node_ids = {node.id for node in payload.nodes}
    seen: set[str] = set()
    previous_last: str | None = None
    for step in sequence.steps:
        targets = step.target_ids
        if len(targets) > 4:
            col.add(INVALID_COMPONENT_PAYLOAD, "path-spotlight の1 step は最大4ノードです", path)
        for target_id in targets:
            if target_id in seen:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"path-spotlight の targetId '{target_id}' は step 間で重複しています",
                    path,
                )
            seen.add(target_id)
        if not targets or any(target_id not in node_ids for target_id in targets):
            previous_last = None
            continue
        for source, target in zip(targets, targets[1:]):
            if (source, target) not in edges:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"path-spotlight step 内の node '{source}' から '{target}' へ辺接続がありません",
                    path,
                )
        if previous_last is not None and (previous_last, targets[0]) not in edges:
            col.add(
                INVALID_COMPONENT_PAYLOAD,
                f"path-spotlight step 間の node '{previous_last}' から '{targets[0]}' へ辺接続がありません",
                path,
            )
        previous_last = targets[-1]


def _validate_sequence_semantics(
    sequence: SequenceDeclaration | None,
    payload_kind: str,
    payload: object | None,
    relationship: RelationshipDeclaration | None,
    selection: ExplicitSelection | None,
    path: str,
    col: DiagnosticCollector,
) -> None:
    if sequence is None:
        return
    if relationship is not None and "typed-sequence" not in relationship.capabilities:
        col.add(INVALID_RELATIONSHIP_DECLARATION, "relationship に typed-sequence が必要です", path)
    if selection is not None and "typed-sequence" not in selection.matched_capabilities:
        col.add(INVALID_COMPONENT_PAYLOAD, "selection に typed-sequence が必要です", path)
    if payload_kind not in _SEQUENCE_COMPONENTS.get(sequence.mode, frozenset()):
        col.add(
            INVALID_COMPONENT_PAYLOAD,
            f"{sequence.mode} は component '{payload_kind}' では使用できません",
            path,
        )
        return

    payload_ids = _payload_semantic_ids(payload_kind, payload)
    allowed_targets = _sequence_target_ids(payload_kind, payload, sequence.mode)
    for step in sequence.steps:
        for target_id in step.target_ids:
            if target_id not in payload_ids:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"targetId '{target_id}' は payload semantic id ではありません",
                    path,
                )
            elif target_id not in allowed_targets:
                labels = {
                    "path-spotlight": "path-spotlight の対象は flow node id のみです",
                    "state-lens": "state-lens の対象は状態を持つ payload 要素 id のみです",
                    "delta-accumulate": "delta-accumulate の対象は定量 payload 要素 id のみです",
                }
                col.add(INVALID_COMPONENT_PAYLOAD, labels[sequence.mode], path)

    if sequence.mode == "delta-accumulate":
        seen: set[str] = set()
        for step in sequence.steps:
            for target_id in step.target_ids:
                if target_id in seen:
                    col.add(
                        INVALID_COMPONENT_PAYLOAD,
                        f"delta-accumulate の targetId '{target_id}' は先行 step と重複しています",
                        path,
                    )
                seen.add(target_id)
    elif sequence.mode == "path-spotlight" and isinstance(payload, FlowPayload):
        _validate_path_spotlight(sequence, payload, path, col)


def _validate_canonical_ir(
    raw: object,
    path: str,
    col: DiagnosticCollector,
    document_profile: str = "",
) -> CanonicalIR | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "canonical IR はオブジェクトである必要があります", path)
        return None

    _check_keys(raw, _IR_KEYS, path, col)

    # Required common slots.
    for slot in ("id", "caption", "certainty", "sources", "accessibility", "relationship", "selection"):
        if slot not in raw:
            col.add(MISSING_REQUIRED_SLOT, f"必須スロット '{slot}' がありません", path)

    section_id = raw.get("id")
    if "id" in raw and not _nonblank_str(section_id):
        col.add(INVALID_COMPONENT_PAYLOAD, "id は空にできません", path)

    caption = raw.get("caption")
    if "caption" in raw and not _nonblank_str(caption):
        col.add(MISSING_REQUIRED_SLOT, "caption は空にできません", path)

    relationship = _validate_relationship(raw.get("relationship"), f"{path}.relationship", col) if "relationship" in raw else None
    selection = _validate_selection(raw.get("selection"), f"{path}.selection", col) if "selection" in raw else None
    certainty = _validate_certainty(raw.get("certainty"), f"{path}.certainty", col) if "certainty" in raw else ()
    sources = _validate_sources(raw.get("sources"), f"{path}.sources", col) if "sources" in raw else ()
    accessibility = _validate_accessibility(raw.get("accessibility"), f"{path}.accessibility", col) if "accessibility" in raw else None

    stage_fields = ("claim", "sequence", "assertions")
    if document_profile != "visual-stage":
        for field in stage_fields:
            if field in raw:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"{field} は visual-stage profile でのみ使用できます",
                    path,
                )
    else:
        for field in ("takeawayTargetIds", "emphasis"):
            if field in raw:
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    f"visual-stage では {field} を使用できません",
                    path,
                )

        if "claim" not in raw:
            col.add(MISSING_REQUIRED_SLOT, "visual-stage canonical には claim が必須です", path)
        elif not isinstance(raw.get("claim"), str) or not 1 <= len(raw["claim"]) <= 80:
            col.add(INVALID_COMPONENT_PAYLOAD, "claim は1〜80字である必要があります", path)
        if "assertions" not in raw:
            col.add(MISSING_REQUIRED_SLOT, "visual-stage canonical には assertions が必須です", path)

    if document_profile == "visual-stage":
        claim = raw.get("claim") if isinstance(raw.get("claim"), str) else None
        sequence = _parse_sequence(raw.get("sequence"), f"{path}.sequence", col) if "sequence" in raw else None
        assertions = _parse_assertions(raw.get("assertions"), f"{path}.assertions", col) if "assertions" in raw else None
    else:
        claim = None
        sequence = None
        assertions = None

    matrix = None
    flow = None
    enumeration = None
    chevron = None
    pyramid = None
    stairs = None
    waterfall = None
    logic_tree = None
    slope = None
    bars = None
    kpi = None
    evidence_map = None
    grid_diagram = None
    validated_payload = None
    present = [key for key in _PAYLOAD_KEYS if key in raw]
    if len(present) == 0:
        col.add(INVALID_COMPONENT_PAYLOAD, "コンポーネント ペイロードが必要です", path)
        payload_kind = "matrix"
    elif len(present) > 1:
        col.add(INVALID_COMPONENT_PAYLOAD,
                f"ペイロードは1つだけ指定できます ({', '.join(present)})", path)
        payload_kind = present[0]
    else:
        payload_kind = present[0]
        if payload_kind == "evidence-map":
            validated_payload = _validate_evidence_map(
                raw.get("evidence-map"),
                f"{path}.evidence-map",
                col,
                certainty_ids={c.id for c in certainty},
                source_ids={s.id for s in sources},
            )
            evidence_map = validated_payload
        else:
            validated_payload = _run_payload_validator(payload_kind, raw, path, col, relationship)
            if payload_kind == "matrix":
                matrix = validated_payload
            elif payload_kind == "flow":
                flow = validated_payload
            elif payload_kind == "enumeration":
                enumeration = validated_payload
            elif payload_kind == "chevron":
                chevron = validated_payload
            elif payload_kind == "pyramid":
                pyramid = validated_payload
            elif payload_kind == "stairs":
                stairs = validated_payload
            elif payload_kind == "waterfall":
                waterfall = validated_payload
            elif payload_kind == "logic-tree":
                logic_tree = validated_payload
            elif payload_kind == "slope":
                slope = validated_payload
            elif payload_kind == "bars":
                bars = validated_payload
            elif payload_kind == "kpi":
                kpi = validated_payload
            elif payload_kind == "grid-diagram":
                grid_diagram = validated_payload

    if document_profile == "visual-stage":
        takeaway_target_ids, takeaway_scope, emphasis = (), "targets", ()
    else:
        takeaway_target_ids, takeaway_scope, emphasis = _validate_annotations(
            raw, path, col, caption, payload_kind, validated_payload
        )

    # Cross-consistency: component choice must match the present payload and kind.
    if selection is not None and len(present) == 1:
        if selection.component != present[0]:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"selection.component '{selection.component}' がペイロード '{present[0]}' と一致しません", path)
        if relationship is not None and relationship.kind in _KIND_TO_COMPONENT:
            kind_component = _KIND_TO_COMPONENT[relationship.kind]
            if kind_component != selection.component:
                col.add(INVALID_RELATIONSHIP_DECLARATION,
                        f"relationship.kind '{relationship.kind}' が selection.component '{selection.component}' と矛盾します", path)

    _check_capability_scope(relationship, selection, col, path)
    _validate_sequence_semantics(
        sequence,
        payload_kind,
        validated_payload,
        relationship,
        selection,
        path,
        col,
    )
    _validate_assertion_semantics(
        claim,
        assertions,
        payload_kind,
        validated_payload,
        path,
        col,
    )
    _check_duplicate_ids(raw, path, col)

    if col:
        return None
    assert relationship and selection and accessibility is not None
    return CanonicalIR(
        id=section_id,
        relationship=relationship,
        selection=selection,
        caption=caption,
        certainty=certainty,
        sources=sources,
        accessibility=accessibility,
        matrix=matrix,
        flow=flow,
        enumeration=enumeration,
        chevron=chevron,
        pyramid=pyramid,
        stairs=stairs,
        waterfall=waterfall,
        logic_tree=logic_tree,
        slope=slope,
        bars=bars,
        kpi=kpi,
        evidence_map=evidence_map,
        grid_diagram=grid_diagram,
        takeaway_target_ids=takeaway_target_ids,
        takeaway_scope=takeaway_scope,
        emphasis=emphasis,
        claim=claim,
        sequence=sequence,
        assertions=assertions,
    )


def _validate_annotations(raw, path, col, caption, payload_kind, payload):
    # 注釈は opt-in: 3フィールドのいずれも無い既存 IR は無検査で通す（後方互換）。
    # いずれか1つでも指定されたら契約全体を検査する。
    if not ({"takeawayTargetIds", "takeawayScope", "emphasis"} & set(raw)):
        return (), "targets", ()
    scope = raw.get("takeawayScope", "targets")
    if scope not in ("targets", "whole"):
        col.add(INVALID_COMPONENT_PAYLOAD, f"takeawayScope '{scope}' は targets か whole のみ有効です", path)
    targets = raw.get("takeawayTargetIds", None)
    target_list = targets if isinstance(targets, list) else []
    if targets is not None and not isinstance(targets, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "takeawayTargetIds は配列が必要です", path)
    target_extractor = ANNOTATION_TARGETS.get(payload_kind)
    if target_extractor is None:
        col.add(INVALID_COMPONENT_PAYLOAD, f"注釈対象が未登録のペイロード '{payload_kind}'", path)
        allowed: set[str] = set()
        kind_label = "項目"
    else:
        allowed = target_extractor(payload)
        kind_label = _ANNOTATION_TARGET_LABELS.get(payload_kind, "項目")
    if scope == "targets" and len(target_list) == 0:
        col.add(INVALID_COMPONENT_PAYLOAD,
                "takeawayTargetIds が0件です (図全体が対象なら takeawayScope: \"whole\" を明示してください)", path)
    if scope == "whole" and target_list:
        col.add(INVALID_COMPONENT_PAYLOAD, "takeawayScope: whole と takeawayTargetIds は併用できません", path)
    if len(target_list) > MAX_TAKEAWAY_TARGETS:
        col.add(INVALID_COMPONENT_PAYLOAD, f"takeawayTargetIds は最大{MAX_TAKEAWAY_TARGETS}件です", path)
    seen: set[str] = set()
    for tid in target_list:
        if tid in seen:
            col.add(INVALID_COMPONENT_PAYLOAD, f"takeawayTargetIds '{tid}' が重複しています", path)
        seen.add(tid)
        if tid not in allowed:
            col.add(INVALID_COMPONENT_PAYLOAD, f"takeaway 対象 '{tid}' は {kind_label} ID ではありません", path)
    emphasis_raw = raw.get("emphasis", [])
    if not isinstance(emphasis_raw, list) or len(emphasis_raw) > MAX_EMPHASIS_ITEMS:
        col.add(INVALID_COMPONENT_PAYLOAD, f"emphasis は最大{MAX_EMPHASIS_ITEMS}件の配列が必要です", path)
        emphasis_raw = []
    result = []
    seen_emphasis: set[str] = set()
    for i, item in enumerate(emphasis_raw):
        if not isinstance(item, dict) or set(item) != {"targetId", "label"}:
            col.add(INVALID_COMPONENT_PAYLOAD, f"emphasis[{i}] は targetId と label のみを持つ必要があります", path)
            continue
        tid, label = item["targetId"], item["label"]
        if tid in seen_emphasis:
            col.add(INVALID_COMPONENT_PAYLOAD, f"emphasis 対象 '{tid}' が重複しています", path)
        seen_emphasis.add(tid)
        if tid not in allowed:
            col.add(INVALID_COMPONENT_PAYLOAD, f"emphasis 対象 '{tid}' は {kind_label} ID ではありません", path)
        if not isinstance(label, str) or not label.strip() or len(label) > MAX_EMPHASIS_LABEL_CHARS:
            col.add(INVALID_COMPONENT_PAYLOAD, f"emphasis[{i}].label は1〜{MAX_EMPHASIS_LABEL_CHARS}字が必要です", path)
        elif label == caption:
            col.add(INVALID_COMPONENT_PAYLOAD, "emphasis.label と caption の同文重複は禁止です", path)
        else:
            result.append(EmphasisAnnotation(target_id=str(tid), label=label))
    return tuple(str(t) for t in target_list), scope, tuple(result)


def _validate_relationship(raw: object, path: str, col: DiagnosticCollector) -> RelationshipDeclaration | None:
    if not isinstance(raw, dict):
        col.add(INVALID_RELATIONSHIP_DECLARATION, "relationship はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _RELATIONSHIP_KEYS, path, col, payload_code=INVALID_RELATIONSHIP_DECLARATION)
    kind = raw.get("kind")
    caps = raw.get("capabilities")
    if kind not in _KIND_TO_COMPONENT:
        col.add(INVALID_RELATIONSHIP_DECLARATION, f"未知の relationship.kind '{kind}'", path)
    if not isinstance(caps, list) or not caps:
        col.add(INVALID_RELATIONSHIP_DECLARATION, "capabilities は非空の配列である必要があります", path)
        caps = []
    clean: list[str] = []
    for cap in caps:
        if not isinstance(cap, str) or cap not in _ALL_CAPABILITIES:
            col.add(INVALID_RELATIONSHIP_DECLARATION, f"未知の capability '{cap}'", path)
        else:
            clean.append(cap)
    if kind not in _KIND_TO_COMPONENT:
        return None
    return RelationshipDeclaration(kind=kind, capabilities=tuple(clean))


def _validate_selection(raw: object, path: str, col: DiagnosticCollector) -> ExplicitSelection | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "selection はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _SELECTION_KEYS, path, col)
    component = raw.get("component")
    version = raw.get("version")
    matched = raw.get("matchedCapabilities")
    ok = True
    if component not in _COMPONENTS:
        col.add(INVALID_COMPONENT_PAYLOAD, f"未知のコンポーネント '{component}'", path)
        ok = False
    if not _is_int(version):
        col.add(INVALID_COMPONENT_PAYLOAD, "version は真偽値ではなく整数である必要があります", path)
        ok = False
    elif component in _COMPONENTS and version != _COMPONENTS[component]["contractVersion"]:
        col.add(INVALID_COMPONENT_PAYLOAD, f"未知のバージョン '{version}'", path)
        ok = False
    if not isinstance(matched, list) or not matched:
        col.add(INVALID_COMPONENT_PAYLOAD, "matchedCapabilities は非空の配列である必要があります", path)
        ok = False
        matched = []
    clean: list[str] = []
    for cap in matched:
        if not isinstance(cap, str) or cap not in _ALL_CAPABILITIES:
            col.add(INVALID_COMPONENT_PAYLOAD, f"未知の matchedCapability '{cap}'", path)
            ok = False
        else:
            clean.append(cap)
    if not ok or component not in _COMPONENTS or not _is_int(version):
        return None
    return ExplicitSelection(component=component, version=version, matched_capabilities=tuple(clean))


def _check_capability_scope(relationship: RelationshipDeclaration | None,
                            selection: ExplicitSelection | None,
                            col: DiagnosticCollector, path: str) -> None:
    if selection is None or selection.component not in _COMPONENTS:
        return
    allowed = set(_COMPONENTS[selection.component]["capabilities"])
    if relationship is not None:
        for cap in relationship.capabilities:
            if cap not in allowed:
                col.add(INVALID_RELATIONSHIP_DECLARATION,
                        f"capability '{cap}' は '{selection.component}' では宣言できません", path)
    declared = set(relationship.capabilities) if relationship else set()
    for cap in selection.matched_capabilities:
        if cap not in allowed:
            col.add(INVALID_COMPONENT_PAYLOAD, f"matchedCapability '{cap}' は '{selection.component}' では無効です", path)
        elif declared and cap not in declared:
            col.add(INVALID_COMPONENT_PAYLOAD, f"matchedCapability '{cap}' が relationship に宣言されていません", path)


def _validate_certainty(raw: object, path: str, col: DiagnosticCollector) -> tuple[CertaintyAssertion, ...]:
    if not isinstance(raw, list) or not raw:
        col.add(MISSING_REQUIRED_SLOT, "certainty は非空の配列である必要があります", path)
        return ()
    out: list[CertaintyAssertion] = []
    for i, item in enumerate(raw):
        p = f"{path}[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "certainty 要素はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _CERTAINTY_KEYS, p, col)
        if not _nonblank_str(item.get("id")):
            col.add(INVALID_COMPONENT_PAYLOAD, "certainty.id は空にできません", p)
        if item.get("level") not in {"confirmed", "inferred", "unverified"}:
            col.add(INVALID_COMPONENT_PAYLOAD, f"未知の certainty.level '{item.get('level')}'", p)
        if not _nonblank_str(item.get("statement")):
            col.add(MISSING_REQUIRED_SLOT, "certainty.statement は空にできません", p)
        out.append(CertaintyAssertion(id=item.get("id"), level=item.get("level"), statement=item.get("statement")))
    return tuple(out)


def _validate_sources(raw: object, path: str, col: DiagnosticCollector) -> tuple[Source, ...]:
    if not isinstance(raw, list) or not raw:
        col.add(MISSING_REQUIRED_SLOT, "sources は非空の配列である必要があります", path)
        return ()
    out: list[Source] = []
    for i, item in enumerate(raw):
        p = f"{path}[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "source 要素はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _SOURCE_KEYS, p, col)
        if not _nonblank_str(item.get("id")):
            col.add(INVALID_COMPONENT_PAYLOAD, "source.id は空にできません", p)
        if not _nonblank_str(item.get("label")):
            col.add(MISSING_REQUIRED_SLOT, "source.label は空にできません", p)
        detail = item.get("detail", "")
        if not isinstance(detail, str):
            col.add(INVALID_COMPONENT_PAYLOAD, "source.detail は文字列である必要があります", p)
            detail = ""
        out.append(Source(id=item.get("id"), label=item.get("label"), detail=detail))
    return tuple(out)


def _validate_accessibility(raw: object, path: str, col: DiagnosticCollector) -> AccessibilityInfo | None:
    if not isinstance(raw, dict):
        col.add(MISSING_REQUIRED_SLOT, "accessibility はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _ACCESSIBILITY_KEYS, path, col)
    if not _nonblank_str(raw.get("label")):
        col.add(MISSING_REQUIRED_SLOT, "accessibility.label は空にできません", path)
    if not _nonblank_str(raw.get("summary")):
        col.add(MISSING_REQUIRED_SLOT, "accessibility.summary は空にできません", path)
    return AccessibilityInfo(label=raw.get("label", ""), summary=raw.get("summary", ""))


def _validate_matrix(raw: object, path: str, col: DiagnosticCollector) -> MatrixPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "matrix はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _MATRIX_KEYS, path, col)
    rows = _validate_axis(raw.get("rows"), f"{path}.rows", col)
    columns = _validate_axis(raw.get("columns"), f"{path}.columns", col)
    cells_raw = raw.get("cells")
    if not isinstance(cells_raw, list) or not cells_raw:
        col.add(INVALID_COMPONENT_PAYLOAD, "cells は非空の配列である必要があります", path)
        return None
    row_ids = {r.id for r in rows}
    col_ids = {c.id for c in columns}
    seen_intersections: set[tuple[str, str]] = set()
    cells: list[MatrixCell] = []
    for i, item in enumerate(cells_raw):
        p = f"{path}.cells[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "cell はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _CELL_KEYS, p, col)
        cid, rid, colid = item.get("id"), item.get("rowId"), item.get("columnId")
        content_raw = item.get("content")
        if isinstance(content_raw, list):
            if not content_raw or not all(_nonblank_str(x) for x in content_raw):
                col.add(INVALID_COMPONENT_PAYLOAD, "cell.content の配列要素は空にできません", p)
            content_val: object = tuple(x for x in content_raw if isinstance(x, str))
        elif _nonblank_str(content_raw):
            content_val = content_raw
        else:
            col.add(INVALID_COMPONENT_PAYLOAD, "cell.content は空にできません", p)
            content_val = content_raw
        if rid not in row_ids:
            col.add(INVALID_MATRIX_REFERENCE, f"cell.rowId '{rid}' が存在しません", p)
        if colid not in col_ids:
            col.add(INVALID_MATRIX_REFERENCE, f"cell.columnId '{colid}' が存在しません", p)
        if rid in row_ids and colid in col_ids:
            key = (rid, colid)
            if key in seen_intersections:
                col.add(INVALID_MATRIX_REFERENCE, f"交差 ({rid},{colid}) が重複しています", p)
            seen_intersections.add(key)
        cells.append(MatrixCell(
            id=cid, row_id=rid, column_id=colid, content=content_val,
            certainty_ref=item.get("certaintyRef"), source_ref=item.get("sourceRef"),
        ))
    highlight_id = raw.get("highlightId")
    if highlight_id is not None and not _nonblank_str(highlight_id):
        col.add(INVALID_COMPONENT_PAYLOAD, "highlightId は空にできません", path)
        highlight_id = None
    elif highlight_id is not None and highlight_id not in {c.id for c in cells}:
        col.add(INVALID_COMPONENT_PAYLOAD, f"highlightId '{highlight_id}' が cells に存在しません", path)
    presentation = raw.get("presentation", "dense")
    if presentation not in ("concept", "dense"):
        col.add(INVALID_COMPONENT_PAYLOAD, f"presentation '{presentation}' は concept か dense のみ有効です", path)
        presentation = "dense"
    if presentation == "concept":
        ncol = len(columns)
        if ncol < 2 or ncol > 4:
            col.add(INVALID_COMPONENT_PAYLOAD, f"concept では columns は2〜4件である必要があります (found {ncol})", path)
        for i, cell in enumerate(cells):
            if not isinstance(cell.content, str):
                col.add(
                    INVALID_COMPONENT_PAYLOAD,
                    "concept セルの content は文字列である必要があります",
                    f"{path}.cells[{i}].content",
                )
                continue
            if len(cell.content) >= 7:
                col.add(
                    MATRIX_CONCEPT_LENGTH,
                    f"concept セルの content は6文字以下である必要があります (found {len(cell.content)})",
                    f"{path}.cells[{i}].content",
                )
    show_column_headers = raw.get("showColumnHeaders", True)
    if not isinstance(show_column_headers, bool):
        col.add(INVALID_COMPONENT_PAYLOAD, "showColumnHeaders は真偽値である必要があります", path)
        show_column_headers = True
    if presentation == "concept" and show_column_headers is False:
        col.add(INVALID_COMPONENT_PAYLOAD, "showColumnHeaders=false は dense モードでのみ有効です", path)
        show_column_headers = True
    return MatrixPayload(
        rows=rows, columns=columns, cells=tuple(cells),
        highlight_id=highlight_id if isinstance(highlight_id, str) else None,
        presentation=presentation,
        show_column_headers=show_column_headers,
    )


def _validate_axis(raw: object, path: str, col: DiagnosticCollector) -> tuple[AxisEntry, ...]:
    if not isinstance(raw, list) or not raw:
        col.add(INVALID_COMPONENT_PAYLOAD, "軸は非空の配列である必要があります", path)
        return ()
    out: list[AxisEntry] = []
    for i, item in enumerate(raw):
        p = f"{path}[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "軸要素はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _AXIS_KEYS, p, col)
        if not _nonblank_str(item.get("id")):
            col.add(INVALID_COMPONENT_PAYLOAD, "軸.id は空にできません", p)
        if not _nonblank_str(item.get("label")):
            col.add(INVALID_COMPONENT_PAYLOAD, "軸.label は空にできません", p)
        out.append(AxisEntry(id=item.get("id"), label=item.get("label")))
    return tuple(out)


def _validate_enumeration(raw: object, path: str, col: DiagnosticCollector) -> EnumerationPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "enumeration はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _ENUMERATION_KEYS, path, col)
    presentation = raw.get("presentation", "list")
    block_content = raw.get("blockContent", "number")
    if presentation not in ("list", "columns"):
        col.add(INVALID_COMPONENT_PAYLOAD, f"presentation '{presentation}' は list か columns のみ有効です", path)
        presentation = "list"
    if block_content not in ("number", "label"):
        col.add(INVALID_COMPONENT_PAYLOAD, f"blockContent '{block_content}' は number か label のみ有効です", path)
        block_content = "number"

    items_raw = raw.get("items")
    if not isinstance(items_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "items は配列である必要があります", path)
        return None
    count = len(items_raw)
    max_items = 4 if presentation == "columns" else 6
    if count < 2 or count > max_items:
        col.add(ENUMERATION_STRUCTURE_VIOLATION,
                f"items は2〜{max_items}件である必要があります (presentation={presentation})", path)

    desc_max_lines = 4 if presentation == "columns" else 3
    desc_max_chars = 40 if presentation == "columns" else 60

    items: list[EnumerationItem] = []
    has_description: list[bool] = []
    for i, item in enumerate(items_raw):
        p = f"{path}.items[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "item はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _ENUMERATION_ITEM_KEYS, p, col)
        iid = item.get("id")
        if not _nonblank_str(iid):
            col.add(INVALID_COMPONENT_PAYLOAD, "item.id は空にできません", p)
        label = item.get("label")
        title = item.get("title")
        desc_raw = item.get("description")
        desc_emphasis = item.get("descriptionEmphasis")
        desc_lines: list[str] = []
        if desc_raw is not None:
            if not isinstance(desc_raw, list) or not desc_raw:
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "description は非空の配列である必要があります", p)
            else:
                if len(desc_raw) > desc_max_lines:
                    col.add(ENUMERATION_STRUCTURE_VIOLATION,
                            f"description は最大{desc_max_lines}行です", p)
                for j, line in enumerate(desc_raw):
                    if not isinstance(line, str) or not line.strip():
                        col.add(ENUMERATION_STRUCTURE_VIOLATION, f"description[{j}] は空にできません", p)
                    elif len(line) > desc_max_chars:
                        col.add(ENUMERATION_STRUCTURE_VIOLATION,
                                f"description[{j}] は{desc_max_chars}字以内です", p)
                    else:
                        desc_lines.append(line)
        has_description.append(bool(desc_lines))

        if block_content == "label":
            if not _nonblank_str(label):
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "blockContent:label では label が必須です", p)
            elif len(str(label)) > 16:
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "label は16字以内です", p)
            if title is not None:
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "blockContent:label では title は禁止です", p)
        else:
            if label is not None:
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "blockContent:number では label は禁止です", p)
            if not _nonblank_str(title):
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "blockContent:number では title が必須です", p)
            elif len(str(title)) > 30:
                col.add(ENUMERATION_STRUCTURE_VIOLATION, "title は30字以内です", p)
        if desc_emphasis is not None and not _nonblank_str(desc_emphasis):
            col.add(ENUMERATION_STRUCTURE_VIOLATION, "descriptionEmphasis は空にできません", p)
        elif isinstance(desc_emphasis, str) and desc_lines:
            if not any(desc_emphasis in line for line in desc_lines):
                col.add(
                    ENUMERATION_EMPHASIS_NOT_FOUND,
                    "descriptionEmphasis は description の部分文字列である必要があります",
                    p,
                )

        items.append(EnumerationItem(
            id=iid, label=label if isinstance(label, str) else None,
            title=title if isinstance(title, str) else None,
            description=tuple(desc_lines),
            description_emphasis=desc_emphasis if isinstance(desc_emphasis, str) else None,
        ))

    if has_description and not all(has_description) and any(has_description):
        col.add(ENUMERATION_STRUCTURE_VIOLATION,
                "description は全 item で省略するか全 item で指定する必要があります", path)

    if col:
        return None
    return EnumerationPayload(items=tuple(items), presentation=presentation, block_content=block_content)


def _validate_chevron(raw: object, path: str, col: DiagnosticCollector,
                      relationship: RelationshipDeclaration | None = None) -> ChevronPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "chevron はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _CHEVRON_KEYS, path, col)
    orientation = raw.get("orientation", "vertical")
    block_content = raw.get("blockContent", "number")
    loop = raw.get("loop", False)
    if orientation not in ("vertical", "horizontal"):
        col.add(INVALID_COMPONENT_PAYLOAD, f"orientation '{orientation}' は vertical か horizontal のみ有効です", path)
        orientation = "vertical"
    if block_content not in ("number", "label"):
        col.add(INVALID_COMPONENT_PAYLOAD, f"blockContent '{block_content}' は number か label のみ有効です", path)
        block_content = "number"
    if not isinstance(loop, bool):
        col.add(INVALID_COMPONENT_PAYLOAD, "loop は真偽値である必要があります", path)
        loop = False

    caps = set(relationship.capabilities) if relationship is not None else set()
    if "linear-sequence" not in caps:
        col.add(CHEVRON_STRUCTURE_VIOLATION, "linear-sequence capability は常に必須です", path)
    has_closed_loop = "closed-loop" in caps
    if loop and not has_closed_loop:
        col.add(CHEVRON_STRUCTURE_VIOLATION, "loop:true には closed-loop capability が必要です", path)
    if not loop and has_closed_loop:
        col.add(CHEVRON_STRUCTURE_VIOLATION, "closed-loop capability は loop:true と併用する必要があります", path)
    if loop and orientation == "horizontal":
        col.add(CHEVRON_STRUCTURE_VIOLATION, "loop:true は orientation:vertical のみ有効です", path)

    steps_raw = raw.get("steps")
    if not isinstance(steps_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "steps は配列である必要があります", path)
        return None
    count = len(steps_raw)
    min_steps = 3 if orientation == "horizontal" else 2
    max_steps = 6
    if count < min_steps or count > max_steps:
        col.add(CHEVRON_STRUCTURE_VIOLATION,
                f"steps は{min_steps}〜{max_steps}件である必要があります (orientation={orientation})", path)

    desc_max_lines = 2 if orientation == "horizontal" else 3
    desc_max_chars = 30 if orientation == "horizontal" else 40

    steps: list[ChevronStep] = []
    has_description: list[bool] = []
    for i, item in enumerate(steps_raw):
        p = f"{path}.steps[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "step はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _CHEVRON_STEP_KEYS, p, col)
        sid = item.get("id")
        if not _nonblank_str(sid):
            col.add(INVALID_COMPONENT_PAYLOAD, "step.id は空にできません", p)
        label = item.get("label")
        title = item.get("title")
        desc_raw = item.get("description")
        desc_emphasis = item.get("descriptionEmphasis")
        desc_lines: list[str] = []
        if desc_raw is not None:
            if not isinstance(desc_raw, list) or not desc_raw:
                col.add(CHEVRON_STRUCTURE_VIOLATION, "description は非空の配列である必要があります", p)
            else:
                if len(desc_raw) > desc_max_lines:
                    col.add(CHEVRON_STRUCTURE_VIOLATION,
                            f"description は最大{desc_max_lines}行です", p)
                for j, line in enumerate(desc_raw):
                    if not isinstance(line, str) or not line.strip():
                        col.add(CHEVRON_STRUCTURE_VIOLATION, f"description[{j}] は空にできません", p)
                    elif len(line) > desc_max_chars:
                        col.add(CHEVRON_STRUCTURE_VIOLATION,
                                f"description[{j}] は{desc_max_chars}字以内です", p)
                    else:
                        desc_lines.append(line)
        has_description.append(bool(desc_lines))

        if block_content == "label":
            if not _nonblank_str(label):
                col.add(CHEVRON_STRUCTURE_VIOLATION, "blockContent:label では label が必須です", p)
            elif len(str(label)) > 16:
                col.add(CHEVRON_STRUCTURE_VIOLATION, "label は16字以内です", p)
            if title is not None:
                col.add(CHEVRON_STRUCTURE_VIOLATION, "blockContent:label では title は禁止です", p)
        else:
            if label is not None:
                col.add(CHEVRON_STRUCTURE_VIOLATION, "blockContent:number では label は禁止です", p)
            if not _nonblank_str(title):
                col.add(CHEVRON_STRUCTURE_VIOLATION, "blockContent:number では title が必須です", p)
            elif len(str(title)) > 30:
                col.add(CHEVRON_STRUCTURE_VIOLATION, "title は30字以内です", p)
        if desc_emphasis is not None and not _nonblank_str(desc_emphasis):
            col.add(CHEVRON_STRUCTURE_VIOLATION, "descriptionEmphasis は空にできません", p)

        steps.append(ChevronStep(
            id=sid, label=label if isinstance(label, str) else None,
            title=title if isinstance(title, str) else None,
            description=tuple(desc_lines),
            description_emphasis=desc_emphasis if isinstance(desc_emphasis, str) else None,
        ))

    if has_description and not all(has_description) and any(has_description):
        col.add(CHEVRON_STRUCTURE_VIOLATION,
                "description は全 step で省略するか全 step で指定する必要があります", path)

    if col:
        return None
    return ChevronPayload(steps=tuple(steps), orientation=orientation, block_content=block_content, loop=loop)


def _validate_pyramid(raw: object, path: str, col: DiagnosticCollector) -> PyramidPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "pyramid はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _PYRAMID_KEYS, path, col)
    tiers_raw = raw.get("tiers")
    if not isinstance(tiers_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "tiers は配列である必要があります", path)
        return None
    count = len(tiers_raw)
    if count < 3 or count > 4:
        col.add(PYRAMID_STRUCTURE_VIOLATION,
                f"tiers は3〜4件である必要があります (found {count})", path)

    tiers: list[PyramidTier] = []
    for i, item in enumerate(tiers_raw):
        p = f"{path}.tiers[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "tier はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _PYRAMID_TIER_KEYS, p, col)
        tid = item.get("id")
        if not _nonblank_str(tid):
            col.add(INVALID_COMPONENT_PAYLOAD, "tier.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(PYRAMID_STRUCTURE_VIOLATION, "tier.label は空にできません", p)
        elif len(str(label)) > 12:
            col.add(PYRAMID_STRUCTURE_VIOLATION, "label は12字以内です", p)
        sub = item.get("sub", "")
        if sub is not None and sub != "":
            if not isinstance(sub, str) or not sub.strip():
                col.add(PYRAMID_STRUCTURE_VIOLATION, "sub は空にできません", p)
            elif len(sub) > 30:
                col.add(PYRAMID_STRUCTURE_VIOLATION, "sub は30字以内です", p)
        tiers.append(PyramidTier(
            id=tid, label=label if isinstance(label, str) else "",
            sub=sub if isinstance(sub, str) else "",
        ))

    if col:
        return None
    return PyramidPayload(tiers=tuple(tiers))


def _validate_stairs(raw: object, path: str, col: DiagnosticCollector) -> StairsPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "stairs はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _STAIRS_KEYS, path, col)
    stages_raw = raw.get("stages")
    if not isinstance(stages_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "stages は配列である必要があります", path)
        return None
    count = len(stages_raw)
    if count < 3 or count > 5:
        col.add(STAIRS_STRUCTURE_VIOLATION,
                f"stages は3〜5件である必要があります (found {count})", path)

    stages: list[StairsStage] = []
    for i, item in enumerate(stages_raw):
        p = f"{path}.stages[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "stage はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _STAIRS_STAGE_KEYS, p, col)
        sid = item.get("id")
        if not _nonblank_str(sid):
            col.add(INVALID_COMPONENT_PAYLOAD, "stage.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(STAIRS_STRUCTURE_VIOLATION, "stage.label は空にできません", p)
        elif len(str(label)) > 14:
            col.add(STAIRS_STRUCTURE_VIOLATION, "label は14字以内です", p)
        stages.append(StairsStage(
            id=sid, label=label if isinstance(label, str) else "",
        ))

    highlight_id = raw.get("highlightId")
    if highlight_id is not None and not _nonblank_str(highlight_id):
        col.add(STAIRS_STRUCTURE_VIOLATION, "highlightId は空にできません", path)
        highlight_id = None
    elif highlight_id is not None and highlight_id not in {s.id for s in stages}:
        col.add(STAIRS_STRUCTURE_VIOLATION, f"highlightId '{highlight_id}' が stages に存在しません", path)

    if col:
        return None
    return StairsPayload(
        stages=tuple(stages),
        highlight_id=highlight_id if isinstance(highlight_id, str) else None,
    )


def _parse_numeric_field(raw: object, path: str, col: DiagnosticCollector) -> int | Decimal | None:
    if isinstance(raw, bool):
        col.add(WATERFALL_STRUCTURE_VIOLATION, "数値フィールドに bool は許可されません", path)
        return None
    if isinstance(raw, float):
        col.add(WATERFALL_STRUCTURE_VIOLATION, "数値フィールドに float は許可されません", path)
        return None
    if not is_numeric(raw):
        col.add(WATERFALL_STRUCTURE_VIOLATION, "数値フィールドは int または Decimal である必要があります", path)
        return None
    return raw


def _validate_waterfall_endpoint(
    raw: object, path: str, col: DiagnosticCollector,
) -> WaterfallEndpoint | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "endpoint はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _WATERFALL_ENDPOINT_KEYS, path, col, payload_code=WATERFALL_STRUCTURE_VIOLATION)
    eid = raw.get("id")
    if not _nonblank_str(eid):
        col.add(INVALID_COMPONENT_PAYLOAD, "id は空にできません", path)
    label = raw.get("label")
    if not _nonblank_str(label):
        col.add(WATERFALL_STRUCTURE_VIOLATION, "label は空にできません", path)
    elif len(str(label)) > 12:
        col.add(WATERFALL_STRUCTURE_VIOLATION, "label は12字以内です", path)
    value = _parse_numeric_field(raw.get("value"), f"{path}.value", col)
    value_text = raw.get("valueText")
    if not _nonblank_str(value_text):
        col.add(WATERFALL_STRUCTURE_VIOLATION, "valueText は空にできません", path)
    elif len(str(value_text)) > 16:
        col.add(WATERFALL_STRUCTURE_VIOLATION, "valueText は16字以内です", path)
    if value is None or not _nonblank_str(eid) or not _nonblank_str(label) or not _nonblank_str(value_text):
        return None
    return WaterfallEndpoint(
        id=eid, label=label, value=value, value_text=value_text,
    )


def _validate_waterfall(raw: object, path: str, col: DiagnosticCollector) -> WaterfallPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "waterfall はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _WATERFALL_KEYS, path, col, payload_code=WATERFALL_STRUCTURE_VIOLATION)

    display_precision = _parse_numeric_field(raw.get("displayPrecision"), f"{path}.displayPrecision", col)
    if display_precision is not None:
        if to_decimal(display_precision) <= Decimal(0):
            col.add(WATERFALL_STRUCTURE_VIOLATION, "displayPrecision は正である必要があります", path)

    title = raw.get("title")
    if not _nonblank_str(title):
        col.add(WATERFALL_STRUCTURE_VIOLATION, "title は必須です", path)

    unit_label = raw.get("unitLabel")
    if not _nonblank_str(unit_label):
        col.add(QUANTITATIVE_UNIT_REQUIRED, "unitLabel は必須です", path)
    elif len(str(unit_label)) > 8:
        col.add(WATERFALL_STRUCTURE_VIOLATION, "unitLabel は8字以内です", path)

    axis_ticks_raw = raw.get("axisTicks")
    axis_ticks: list[str] = []
    if not isinstance(axis_ticks_raw, list) or not axis_ticks_raw:
        col.add(WATERFALL_STRUCTURE_VIOLATION, "axisTicks は非空の配列である必要があります", path)
    else:
        for i, tick in enumerate(axis_ticks_raw):
            tp = f"{path}.axisTicks[{i}]"
            if not isinstance(tick, str) or not tick.strip():
                col.add(WATERFALL_STRUCTURE_VIOLATION, "axisTicks の各要素は非空文字列である必要があります", tp)
                continue
            try:
                tick_val = to_decimal(tick.strip())
            except Exception:
                col.add(WATERFALL_STRUCTURE_VIOLATION, f"axisTicks '{tick}' は数値である必要があります", tp)
                continue
            if tick_val < Decimal(0):
                col.add(WATERFALL_STRUCTURE_VIOLATION, f"axisTicks '{tick}' は 0 以上である必要があります", tp)
            axis_ticks.append(tick.strip())

    start = _validate_waterfall_endpoint(raw.get("start"), f"{path}.start", col)
    end = _validate_waterfall_endpoint(raw.get("end"), f"{path}.end", col)

    steps_raw = raw.get("steps")
    if not isinstance(steps_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "steps は配列である必要があります", path)
        return None

    step_count = len(steps_raw)
    if step_count < 1 or step_count > 5:
        col.add(WATERFALL_STRUCTURE_VIOLATION,
                f"steps は1〜5件である必要があります (found {step_count})", path)

    steps: list[WaterfallStep] = []
    for i, item in enumerate(steps_raw):
        p = f"{path}.steps[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "step はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _WATERFALL_STEP_KEYS, p, col, payload_code=WATERFALL_STRUCTURE_VIOLATION)
        sid = item.get("id")
        if not _nonblank_str(sid):
            col.add(INVALID_COMPONENT_PAYLOAD, "step.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(WATERFALL_STRUCTURE_VIOLATION, "step.label は空にできません", p)
        elif len(str(label)) > 12:
            col.add(WATERFALL_STRUCTURE_VIOLATION, "label は12字以内です", p)
        delta = _parse_numeric_field(item.get("delta"), f"{p}.delta", col)
        tone = item.get("tone")
        if tone not in _WATERFALL_TONES:
            col.add(WATERFALL_STRUCTURE_VIOLATION, "tone は positive/warning/neutral である必要があります", p)
        value_text = item.get("valueText")
        if not _nonblank_str(value_text):
            col.add(WATERFALL_STRUCTURE_VIOLATION, "valueText は空にできません", p)
        elif len(str(value_text)) > 16:
            col.add(WATERFALL_STRUCTURE_VIOLATION, "valueText は16字以内です", p)
        if delta is None or not _nonblank_str(sid) or not _nonblank_str(label) or not _nonblank_str(value_text):
            continue
        steps.append(WaterfallStep(
            id=sid, label=label, delta=delta, value_text=value_text,
            tone=tone if isinstance(tone, str) else "",
        ))

    if display_precision is None or start is None or end is None:
        if col:
            return None
        col.add(WATERFALL_STRUCTURE_VIOLATION, "displayPrecision は必須です", path)
        return None

    if not _nonblank_str(title) or not _nonblank_str(unit_label) or not axis_ticks:
        if col:
            return None
        return None

    if col:
        return None

    payload = WaterfallPayload(
        display_precision=display_precision,
        start=start,
        steps=tuple(steps),
        end=end,
        title=str(title),
        unit_label=str(unit_label),
        axis_ticks=tuple(axis_ticks),
    )
    scale_values, lo, hi = waterfall_scale_values(payload)
    if lo == hi:
        col.add(WATERFALL_STRUCTURE_VIOLATION, "range が 0 のため描画できません", path)
        return None

    chart_v_max = waterfall_axis_max(scale_values)
    for i, tick in enumerate(axis_ticks):
        tick_val = to_decimal(tick)
        if tick_val < Decimal(0) or tick_val > chart_v_max:
            col.add(WATERFALL_STRUCTURE_VIOLATION,
                    f"axisTicks[{i}] '{tick}' は 0..{chart_v_max} の範囲である必要があります",
                    f"{path}.axisTicks[{i}]")

    total = to_decimal(start.value)
    for step in steps:
        total += to_decimal(step.delta)
    tolerance = to_decimal(display_precision) / Decimal(2)
    if abs(total - to_decimal(end.value)) > tolerance:
        col.add(WATERFALL_ARITHMETIC_MISMATCH,
                "start + Σdelta と end.value が displayPrecision/2 を超えて不一致です", path)
        return None

    return payload


def _validate_logic_tree(raw: object, path: str, col: DiagnosticCollector) -> LogicTreePayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "logic-tree はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _LOGIC_TREE_KEYS, path, col)

    root_raw = raw.get("root")
    if not isinstance(root_raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "root はオブジェクトである必要があります", path)
        root_raw = {}
    root_path = f"{path}.root"
    _check_keys(root_raw, _LOGIC_TREE_ROOT_KEYS, root_path, col)
    root_id = root_raw.get("id")
    if not _nonblank_str(root_id):
        col.add(INVALID_COMPONENT_PAYLOAD, "root.id は空にできません", root_path)
    root_label = root_raw.get("label")
    if not _nonblank_str(root_label):
        col.add(LOGIC_TREE_STRUCTURE_VIOLATION, "root.label は空にできません", root_path)
    elif len(str(root_label)) > 20:
        col.add(LOGIC_TREE_STRUCTURE_VIOLATION, "root.label は20字以内です", root_path)

    branches_raw = raw.get("branches")
    if not isinstance(branches_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "branches は配列である必要があります", path)
        return None
    branch_count = len(branches_raw)
    if branch_count < 2 or branch_count > 4:
        col.add(LOGIC_TREE_STRUCTURE_VIOLATION,
                f"branches は2〜4件である必要があります (found {branch_count})", path)

    branches: list[LogicTreeBranch] = []
    for i, item in enumerate(branches_raw):
        p = f"{path}.branches[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "branch はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _LOGIC_TREE_BRANCH_KEYS, p, col)
        bid = item.get("id")
        if not _nonblank_str(bid):
            col.add(INVALID_COMPONENT_PAYLOAD, "branch.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(LOGIC_TREE_STRUCTURE_VIOLATION, "branch.label は空にできません", p)
        elif len(str(label)) > 16:
            col.add(LOGIC_TREE_STRUCTURE_VIOLATION, "branch.label は16字以内です", p)

        leaves_raw = item.get("leaves", [])
        if leaves_raw is None:
            leaves_raw = []
        if not isinstance(leaves_raw, list):
            col.add(INVALID_COMPONENT_PAYLOAD, "leaves は配列である必要があります", p)
            leaves_raw = []
        leaf_count = len(leaves_raw)
        if leaf_count > 2:
            col.add(LOGIC_TREE_STRUCTURE_VIOLATION,
                    f"leaves は各 branch で0〜2件である必要があります (found {leaf_count})", p)

        leaves: list[LogicTreeLeaf] = []
        for j, leaf_item in enumerate(leaves_raw):
            lp = f"{p}.leaves[{j}]"
            if not isinstance(leaf_item, dict):
                col.add(INVALID_COMPONENT_PAYLOAD, "leaf はオブジェクトである必要があります", lp)
                continue
            _check_keys(leaf_item, _LOGIC_TREE_LEAF_KEYS, lp, col)
            lid = leaf_item.get("id")
            if not _nonblank_str(lid):
                col.add(INVALID_COMPONENT_PAYLOAD, "leaf.id は空にできません", lp)
            text = leaf_item.get("text")
            if not _nonblank_str(text):
                col.add(LOGIC_TREE_STRUCTURE_VIOLATION, "leaf.text は空にできません", lp)
            elif len(str(text)) > 40:
                col.add(LOGIC_TREE_STRUCTURE_VIOLATION, "leaf.text は40字以内です", lp)
            leaves.append(LogicTreeLeaf(
                id=lid, text=text if isinstance(text, str) else "",
            ))

        branches.append(LogicTreeBranch(
            id=bid, label=label if isinstance(label, str) else "",
            leaves=tuple(leaves),
        ))

    if col:
        return None
    return LogicTreePayload(
        root=LogicTreeRoot(
            id=root_id, label=root_label if isinstance(root_label, str) else "",
        ),
        branches=tuple(branches),
    )


def _parse_slope_numeric(raw: object, path: str, col: DiagnosticCollector) -> int | Decimal | None:
    if isinstance(raw, bool):
        col.add(SLOPE_STRUCTURE_VIOLATION, "数値フィールドに bool は許可されません", path)
        return None
    if isinstance(raw, float):
        col.add(SLOPE_STRUCTURE_VIOLATION, "数値フィールドに float は許可されません", path)
        return None
    if not is_numeric(raw):
        col.add(SLOPE_STRUCTURE_VIOLATION, "数値フィールドは int または Decimal である必要があります", path)
        return None
    return raw


def _validate_slope(raw: object, path: str, col: DiagnosticCollector) -> SlopePayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "slope はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _SLOPE_KEYS, path, col)

    axes_raw = raw.get("axes")
    if not isinstance(axes_raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "axes はオブジェクトである必要があります", path)
        axes_raw = {}
    axes_path = f"{path}.axes"
    _check_keys(axes_raw, _SLOPE_AXES_KEYS, axes_path, col)
    from_label = axes_raw.get("fromLabel")
    to_label = axes_raw.get("toLabel")
    if not _nonblank_str(from_label):
        col.add(SLOPE_STRUCTURE_VIOLATION, "axes.fromLabel は空にできません", axes_path)
    elif len(str(from_label)) > 8:
        col.add(SLOPE_STRUCTURE_VIOLATION, "axes.fromLabel は8字以内です", axes_path)
    if not _nonblank_str(to_label):
        col.add(SLOPE_STRUCTURE_VIOLATION, "axes.toLabel は空にできません", axes_path)
    elif len(str(to_label)) > 8:
        col.add(SLOPE_STRUCTURE_VIOLATION, "axes.toLabel は8字以内です", axes_path)

    title = raw.get("title")
    if not _nonblank_str(title):
        col.add(SLOPE_STRUCTURE_VIOLATION, "title は必須です", path)

    unit_label = raw.get("unitLabel")
    if not _nonblank_str(unit_label):
        col.add(QUANTITATIVE_UNIT_REQUIRED, "unitLabel は必須です", path)
    elif len(str(unit_label)) > 8:
        col.add(SLOPE_STRUCTURE_VIOLATION, "unitLabel は8字以内です", path)

    items_raw = raw.get("items")
    if not isinstance(items_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "items は配列である必要があります", path)
        return None
    item_count = len(items_raw)
    if item_count < 1 or item_count > 5:
        col.add(SLOPE_STRUCTURE_VIOLATION,
                f"items は1〜5件である必要があります (found {item_count})", path)

    items: list[SlopeItem] = []
    for i, item in enumerate(items_raw):
        p = f"{path}.items[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "item はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _SLOPE_ITEM_KEYS, p, col)
        iid = item.get("id")
        if not _nonblank_str(iid):
            col.add(INVALID_COMPONENT_PAYLOAD, "item.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(SLOPE_STRUCTURE_VIOLATION, "item.label は空にできません", p)
        elif len(str(label)) > 12:
            col.add(SLOPE_STRUCTURE_VIOLATION, "item.label は12字以内です", p)
        from_value = _parse_slope_numeric(item.get("fromValue"), f"{p}.fromValue", col)
        to_value = _parse_slope_numeric(item.get("toValue"), f"{p}.toValue", col)
        from_text = item.get("fromValueText")
        to_text = item.get("toValueText")
        if not _nonblank_str(from_text):
            col.add(SLOPE_STRUCTURE_VIOLATION, "fromValueText は空にできません", p)
        elif len(str(from_text)) > 12:
            col.add(SLOPE_STRUCTURE_VIOLATION, "fromValueText は12字以内です", p)
        if not _nonblank_str(to_text):
            col.add(SLOPE_STRUCTURE_VIOLATION, "toValueText は空にできません", p)
        elif len(str(to_text)) > 12:
            col.add(SLOPE_STRUCTURE_VIOLATION, "toValueText は12字以内です", p)
        tone = item.get("tone")
        if tone not in _SLOPE_TONES:
            col.add(SLOPE_STRUCTURE_VIOLATION, f"未知の tone '{tone}'", p)
        if from_value is None or to_value is None or not _nonblank_str(iid):
            continue
        items.append(SlopeItem(
            id=iid,
            label=label if isinstance(label, str) else "",
            from_value=from_value,
            to_value=to_value,
            from_value_text=from_text if isinstance(from_text, str) else "",
            to_value_text=to_text if isinstance(to_text, str) else "",
            tone=tone if isinstance(tone, str) else "neutral",
        ))

    if col or not _nonblank_str(from_label) or not _nonblank_str(to_label):
        return None
    if not _nonblank_str(title) or not _nonblank_str(unit_label):
        return None
    highlight_id = raw.get("highlightId")
    if highlight_id is not None and not _nonblank_str(highlight_id):
        col.add(SLOPE_STRUCTURE_VIOLATION, "highlightId は空にできません", path)
        highlight_id = None
    elif highlight_id is not None and highlight_id not in {item.id for item in items}:
        col.add(SLOPE_STRUCTURE_VIOLATION, f"highlightId '{highlight_id}' が items に存在しません", path)
    if col:
        return None
    return SlopePayload(
        axes=SlopeAxes(
            from_label=str(from_label),
            to_label=str(to_label),
        ),
        items=tuple(items),
        title=str(title),
        unit_label=str(unit_label),
        highlight_id=highlight_id if isinstance(highlight_id, str) else None,
    )


def _parse_bars_numeric(raw: object, path: str, col: DiagnosticCollector) -> int | Decimal | None:
    if isinstance(raw, bool):
        col.add(INVALID_COMPONENT_PAYLOAD, "数値フィールドに bool は許可されません", path)
        return None
    if isinstance(raw, float):
        col.add(INVALID_COMPONENT_PAYLOAD, "数値フィールドに float は許可されません", path)
        return None
    if is_numeric(raw):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return Decimal(raw.strip())
        except Exception:
            col.add(INVALID_COMPONENT_PAYLOAD, "数値フィールドは int、Decimal、または数値文字列である必要があります", path)
            return None
    col.add(INVALID_COMPONENT_PAYLOAD, "数値フィールドは int、Decimal、または数値文字列である必要があります", path)
    return None


def _validate_bars(raw: object, path: str, col: DiagnosticCollector) -> BarsPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "bars はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _BARS_KEYS, path, col, payload_code=INVALID_COMPONENT_PAYLOAD)

    title = raw.get("title")
    if not _nonblank_str(title):
        col.add(INVALID_COMPONENT_PAYLOAD, "title は必須です", path)

    unit_label = raw.get("unitLabel")
    if not _nonblank_str(unit_label):
        col.add(QUANTITATIVE_UNIT_REQUIRED, "unitLabel は必須です", path)
    elif len(str(unit_label)) > 8:
        col.add(INVALID_COMPONENT_PAYLOAD, "unitLabel は8字以内です", path)

    items_raw = raw.get("items")
    if not isinstance(items_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "items は配列である必要があります", path)
        return None
    item_count = len(items_raw)
    if item_count < 1 or item_count > 10:
        col.add(BARS_ITEM_LIMIT, f"items は1〜10件である必要があります (found {item_count})", path)

    items: list[BarsItem] = []
    for i, item in enumerate(items_raw):
        p = f"{path}.items[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "item はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _BARS_ITEM_KEYS, p, col, payload_code=INVALID_COMPONENT_PAYLOAD)
        iid = item.get("id")
        if not _nonblank_str(iid):
            col.add(INVALID_COMPONENT_PAYLOAD, "item.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(INVALID_COMPONENT_PAYLOAD, "item.label は空にできません", p)
        value = _parse_bars_numeric(item.get("value"), f"{p}.value", col)
        value_text = item.get("valueText")
        if not _nonblank_str(value_text):
            col.add(INVALID_COMPONENT_PAYLOAD, "valueText は空にできません", p)
        if value is None or not _nonblank_str(iid):
            continue
        items.append(BarsItem(
            id=iid,
            label=label if isinstance(label, str) else "",
            value=value,
            value_text=value_text if isinstance(value_text, str) else "",
        ))

    if col:
        return None
    if not _nonblank_str(title) or not _nonblank_str(unit_label):
        return None

    highlight_id = raw.get("highlightId")
    if highlight_id is not None and not _nonblank_str(highlight_id):
        col.add(INVALID_COMPONENT_PAYLOAD, "highlightId は空にできません", path)
        highlight_id = None
    elif highlight_id is not None and highlight_id not in {item.id for item in items}:
        col.add(INVALID_COMPONENT_PAYLOAD, f"highlightId '{highlight_id}' が items に存在しません", path)
    if col:
        return None
    return BarsPayload(
        title=str(title),
        unit_label=str(unit_label),
        items=tuple(items),
        highlight_id=highlight_id if isinstance(highlight_id, str) else None,
    )


def _validate_kpi(raw: object, path: str, col: DiagnosticCollector) -> KpiPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "kpi はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _KPI_KEYS, path, col, payload_code=INVALID_COMPONENT_PAYLOAD)

    items_raw = raw.get("items")
    if not isinstance(items_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "items は配列である必要があります", path)
        return None
    item_count = len(items_raw)
    if item_count < 1 or item_count > 5:
        col.add(KPI_ITEM_LIMIT, f"items は1〜5件である必要があります (found {item_count})", path)

    items: list[KpiItem] = []
    for i, item in enumerate(items_raw):
        p = f"{path}.items[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "item はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _KPI_ITEM_KEYS, p, col, payload_code=INVALID_COMPONENT_PAYLOAD)
        iid = item.get("id")
        if not _nonblank_str(iid):
            col.add(INVALID_COMPONENT_PAYLOAD, "item.id は空にできません", p)
        value = item.get("value")
        if not _nonblank_str(value):
            col.add(INVALID_COMPONENT_PAYLOAD, "value は空にできません", p)
        unit = item.get("unit")
        if not _nonblank_str(unit):
            col.add(INVALID_COMPONENT_PAYLOAD, "unit は空にできません", p)
        elif len(str(unit)) > 8:
            col.add(INVALID_COMPONENT_PAYLOAD, "unit は8字以内です", p)
        caption = item.get("caption")
        if not _nonblank_str(caption):
            col.add(INVALID_COMPONENT_PAYLOAD, "caption は空にできません", p)
        if not _nonblank_str(iid):
            continue
        items.append(KpiItem(
            id=iid,
            value=value if isinstance(value, str) else "",
            unit=unit if isinstance(unit, str) else "",
            caption=caption if isinstance(caption, str) else "",
        ))

    if col:
        return None
    return KpiPayload(items=tuple(items))


def _validate_evidence_map(
    raw: object,
    path: str,
    col: DiagnosticCollector,
    *,
    certainty_ids: set[str] | None = None,
    source_ids: set[str] | None = None,
) -> EvidenceMapPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "evidence-map はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _EVIDENCE_MAP_KEYS, path, col)

    conclusion_raw = raw.get("conclusion")
    if not isinstance(conclusion_raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "conclusion はオブジェクトである必要があります", path)
        conclusion_raw = {}
    conclusion_path = f"{path}.conclusion"
    _check_keys(conclusion_raw, _EVIDENCE_CONCLUSION_KEYS, conclusion_path, col)
    cid = conclusion_raw.get("id")
    if not _nonblank_str(cid):
        col.add(INVALID_COMPONENT_PAYLOAD, "conclusion.id は空にできません", conclusion_path)
    clabel = conclusion_raw.get("label")
    if not _nonblank_str(clabel):
        col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION, "conclusion.label は空にできません", conclusion_path)
    elif len(str(clabel)) > 30:
        col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION, "conclusion.label は30字以内です", conclusion_path)

    evidence_raw = raw.get("evidence")
    if not isinstance(evidence_raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "evidence は配列である必要があります", path)
        return None
    evidence_count = len(evidence_raw)
    if evidence_count < 2 or evidence_count > 4:
        col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION,
                f"evidence は2〜4件である必要があります (found {evidence_count})", path)

    evidence: list[EvidenceItem] = []
    for i, item in enumerate(evidence_raw):
        p = f"{path}.evidence[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "evidence 要素はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _EVIDENCE_ITEM_KEYS, p, col)
        eid = item.get("id")
        if not _nonblank_str(eid):
            col.add(INVALID_COMPONENT_PAYLOAD, "evidence.id は空にできません", p)
        label = item.get("label")
        if not _nonblank_str(label):
            col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION, "evidence.label は空にできません", p)
        elif len(str(label)) > 40:
            col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION, "evidence.label は40字以内です", p)
        certainty_ref = item.get("certaintyRef")
        if not _nonblank_str(certainty_ref):
            col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION, "certaintyRef は必須です", p)
        elif certainty_ids is not None and certainty_ref not in certainty_ids:
            col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION,
                    f"certaintyRef '{certainty_ref}' が certainty[] に存在しません", p)
        source_ref = item.get("sourceRef")
        if source_ref is not None:
            if not isinstance(source_ref, str) or not source_ref.strip():
                col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION, "sourceRef は空にできません", p)
            elif source_ids is not None and source_ref not in source_ids:
                col.add(EVIDENCE_MAP_STRUCTURE_VIOLATION,
                        f"sourceRef '{source_ref}' が sources[] に存在しません", p)
        evidence.append(EvidenceItem(
            id=eid if isinstance(eid, str) else "",
            label=label if isinstance(label, str) else "",
            certainty_ref=certainty_ref if isinstance(certainty_ref, str) else "",
            source_ref=source_ref if isinstance(source_ref, str) and source_ref.strip() else None,
        ))

    if col or not _nonblank_str(cid):
        return None
    return EvidenceMapPayload(
        conclusion=EvidenceConclusion(
            id=cid, label=clabel if isinstance(clabel, str) else "",
        ),
        evidence=tuple(evidence),
    )


def _validate_flow(raw: object, path: str, col: DiagnosticCollector, acyclic: bool = False) -> FlowPayload | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "flow はオブジェクトである必要があります", path)
        return None
    start_len = len(col.diagnostics)
    _check_keys(raw, _FLOW_KEYS, path, col)
    nodes_raw = raw.get("nodes")
    edges_raw = raw.get("edges")
    if not isinstance(nodes_raw, list) or not nodes_raw:
        col.add(INVALID_COMPONENT_PAYLOAD, "nodes は非空の配列である必要があります", path)
        nodes_raw = []
    nodes: list[FlowNode] = []
    node_ids: set[str] = set()
    for i, item in enumerate(nodes_raw):
        p = f"{path}.nodes[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "node はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _NODE_KEYS, p, col)
        if not _nonblank_str(item.get("id")):
            col.add(INVALID_COMPONENT_PAYLOAD, "node.id は空にできません", p)
        if not _nonblank_str(item.get("label")):
            col.add(INVALID_COMPONENT_PAYLOAD, "node.label は空にできません", p)
        node_ids.add(item.get("id"))
        nodes.append(FlowNode(id=item.get("id"), label=item.get("label"), group=item.get("group")))

    groups = _validate_groups(raw.get("groups"), f"{path}.groups", col) if "groups" in raw else ()
    group_ids = {g.id for g in groups}
    for node in nodes:
        if node.group is not None and node.group not in group_ids:
            col.add(INVALID_COMPONENT_PAYLOAD, f"node.group '{node.group}' が存在しません", path)

    if not isinstance(edges_raw, list) or not edges_raw:
        col.add(INVALID_COMPONENT_PAYLOAD, "edges は非空の配列である必要があります", path)
        edges_raw = []
    edges: list[FlowEdge] = []
    for i, item in enumerate(edges_raw):
        p = f"{path}.edges[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_FLOW_EDGE, "edge はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _EDGE_KEYS, p, col)
        eid, frm, to, rel = item.get("id"), item.get("from"), item.get("to"), item.get("relation")
        if not _nonblank_str(eid):
            col.add(INVALID_FLOW_EDGE, "edge.id は空にできません", p)
        if not _nonblank_str(frm):
            col.add(INVALID_FLOW_EDGE, "edge.from が必要です", p)
        elif frm not in node_ids:
            col.add(INVALID_FLOW_EDGE, f"edge.from '{frm}' が存在しません", p)
        if not _nonblank_str(to):
            col.add(INVALID_FLOW_EDGE, "edge.to が必要です", p)
        elif to not in node_ids:
            col.add(INVALID_FLOW_EDGE, f"edge.to '{to}' が存在しません", p)
        if _nonblank_str(frm) and frm == to:
            col.add(INVALID_FLOW_EDGE, "自己ループは許可されていません", p)
        if rel not in _FLOW_RELATIONS:
            col.add(INVALID_FLOW_EDGE, f"未知の relation '{rel}'", p)
        edges.append(FlowEdge(id=eid, source=frm, target=to, relation=rel, label=item.get("label", "")))

    start_id = raw.get("startId")
    if start_id is not None and start_id not in node_ids:
        col.add(INVALID_COMPONENT_PAYLOAD, f"startId '{start_id}' が存在しません", path)
    # Absent readingOrder means "use the renderer's node-order fallback". An
    # explicitly present readingOrder (including []) is a claim about the order
    # and must be a unique permutation of exactly the declared node IDs — no
    # unknown, duplicate, or missing IDs — so the rendered order can never
    # silently drop, repeat, or reorder-away a node.
    has_reading_order = "readingOrder" in raw
    reading_order = raw.get("readingOrder", [])
    if has_reading_order and not isinstance(reading_order, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "readingOrder は配列である必要があります", path)
        reading_order = []
    elif has_reading_order:
        seen_order: set[str] = set()
        for rid in reading_order:
            if rid not in node_ids:
                col.add(INVALID_COMPONENT_PAYLOAD, f"readingOrder '{rid}' が存在しません", path)
            elif rid in seen_order:
                col.add(INVALID_COMPONENT_PAYLOAD, f"readingOrder '{rid}' が重複しています", path)
            seen_order.add(rid)
        missing = node_ids - seen_order
        if missing:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"readingOrder に欠けているノードがあります: {sorted(missing)}", path)

    # Graph-integrity checks only when the structure is otherwise sound, so a
    # single dangling edge does not cascade into confusing reachability noise.
    if len(col.diagnostics) == start_len:
        _check_flow_integrity(node_ids, edges, start_id, list(reading_order), acyclic, path, col)
        if groups:
            order = list(reading_order) if reading_order else [n.id for n in nodes]
            _check_group_reading_order(nodes, order, path, col)

    # v1 drawable topology: forward-only edges, no self-loops/parallel edges,
    # bounded fan-out/fan-in, and skip edges must fit in the rail cap. Checked
    # unconditionally (independent of the block above) because check_topology
    # and edge_spans tolerate edges whose endpoints are unknown IDs (already
    # reported separately as invalid_flow_edge) by skipping them.
    topo = check_topology(nodes, edges, list(reading_order))
    for diag in topo:
        col.add(diag.code, diag.message, path)
    if not topo:
        index = order_index(nodes, list(reading_order))
        _, rail_diags = assign_rails(edge_spans(edges, index))
        for diag in rail_diags:
            col.add(diag.code, diag.message, path)
        budget_diags = check_row_budget(nodes, edges, list(reading_order))
        for diag in budget_diags:
            col.add(diag.code, diag.message, path)

    return FlowPayload(
        nodes=tuple(nodes), edges=tuple(edges), groups=groups,
        start_id=start_id, reading_order=tuple(reading_order),
    )


def _check_group_reading_order(nodes: list[FlowNode], order: list[str], path: str, col: DiagnosticCollector) -> None:
    """Each group's nodes must be contiguous in the reading order.

    The promoted flow contract renders groups as contiguous blocks. If the global
    reading order interleaves two groups, the grouped rendering cannot honor it
    without reordering, so such a combination is rejected rather than silently
    reordered. Ungrouped runs may repeat freely.
    """
    group_of = {n.id: n.group for n in nodes}
    unset = object()
    prev: object = unset
    closed: set[str] = set()
    for nid in order:
        group = group_of.get(nid)
        if group == prev:
            continue
        if isinstance(group, str) and group in closed:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"group '{group}' のノードが readingOrder 上で不連続です (group と readingOrder が両立しません)", path)
            return
        if isinstance(prev, str):
            closed.add(prev)
        prev = group


def _check_flow_integrity(node_ids: set[str], edges: list[FlowEdge], start_id, reading_order: list[str],
                          acyclic: bool, path: str, col: DiagnosticCollector) -> None:
    adjacency: dict[str, list[str]] = {n: [] for n in node_ids}
    indegree: dict[str, int] = {n: 0 for n in node_ids}
    for edge in edges:
        adjacency[edge.source].append(edge.target)
        indegree[edge.target] += 1

    roots = [n for n in node_ids if indegree[n] == 0]
    origin = start_id or (roots[0] if len(roots) == 1 else (reading_order[0] if reading_order else None))
    if origin is None:
        col.add(INVALID_COMPONENT_PAYLOAD, "開始ノードが曖昧です (startId か readingOrder を指定してください)", path)
    else:
        seen: set[str] = set()
        stack = [origin]
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            stack.extend(adjacency.get(node, []))
        unreachable = node_ids - seen
        if unreachable:
            col.add(INVALID_COMPONENT_PAYLOAD, f"到達不能なノードがあります: {sorted(unreachable)}", path)

    if acyclic and _has_cycle(node_ids, adjacency):
        col.add(INVALID_FLOW_EDGE, "順序関係 (ordered-transition) に循環があります", path)


def _has_cycle(node_ids: set[str], adjacency: dict[str, list[str]]) -> bool:
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in node_ids}

    def visit(node: str) -> bool:
        color[node] = GRAY
        for nxt in adjacency.get(node, []):
            if color.get(nxt) == GRAY:
                return True
            if color.get(nxt) == WHITE and visit(nxt):
                return True
        color[node] = BLACK
        return False

    return any(color[n] == WHITE and visit(n) for n in node_ids)


def _validate_groups(raw: object, path: str, col: DiagnosticCollector) -> tuple[FlowGroup, ...]:
    if not isinstance(raw, list):
        col.add(INVALID_COMPONENT_PAYLOAD, "groups は配列である必要があります", path)
        return ()
    out: list[FlowGroup] = []
    for i, item in enumerate(raw):
        p = f"{path}[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "group はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _GROUP_KEYS, p, col)
        if not _nonblank_str(item.get("id")):
            col.add(INVALID_COMPONENT_PAYLOAD, "group.id は空にできません", p)
        out.append(FlowGroup(id=item.get("id"), label=item.get("label", "")))
    return tuple(out)


def _check_duplicate_ids(raw: dict, path: str, col: DiagnosticCollector) -> None:
    ids: list[str] = []

    def collect(container: object, key: str = "id") -> None:
        if isinstance(container, list):
            for item in container:
                if isinstance(item, dict) and isinstance(item.get(key), str):
                    ids.append(item[key])

    if isinstance(raw.get("id"), str):
        ids.append(raw["id"])
    collect(raw.get("certainty"))
    collect(raw.get("sources"))
    matrix = raw.get("matrix")
    if isinstance(matrix, dict):
        collect(matrix.get("rows"))
        collect(matrix.get("columns"))
        collect(matrix.get("cells"))
    flow = raw.get("flow")
    if isinstance(flow, dict):
        collect(flow.get("nodes"))
        collect(flow.get("edges"))
        collect(flow.get("groups"))
    enumeration = raw.get("enumeration")
    if isinstance(enumeration, dict):
        collect(enumeration.get("items"))
    chevron = raw.get("chevron")
    if isinstance(chevron, dict):
        collect(chevron.get("steps"))
    pyramid = raw.get("pyramid")
    if isinstance(pyramid, dict):
        collect(pyramid.get("tiers"))
    stairs = raw.get("stairs")
    if isinstance(stairs, dict):
        collect(stairs.get("stages"))
    waterfall = raw.get("waterfall")
    if isinstance(waterfall, dict):
        start = waterfall.get("start")
        if isinstance(start, dict) and isinstance(start.get("id"), str):
            ids.append(start["id"])
        collect(waterfall.get("steps"))
        end = waterfall.get("end")
        if isinstance(end, dict) and isinstance(end.get("id"), str):
            ids.append(end["id"])
    logic_tree = raw.get("logic-tree")
    if isinstance(logic_tree, dict):
        root = logic_tree.get("root")
        if isinstance(root, dict) and isinstance(root.get("id"), str):
            ids.append(root["id"])
        branches = logic_tree.get("branches")
        if isinstance(branches, list):
            for branch in branches:
                if isinstance(branch, dict):
                    if isinstance(branch.get("id"), str):
                        ids.append(branch["id"])
                    for leaf in branch.get("leaves") or []:
                        if isinstance(leaf, dict) and isinstance(leaf.get("id"), str):
                            ids.append(leaf["id"])
    slope = raw.get("slope")
    if isinstance(slope, dict):
        collect(slope.get("items"))
    bars = raw.get("bars")
    if isinstance(bars, dict):
        collect(bars.get("items"))
    kpi = raw.get("kpi")
    if isinstance(kpi, dict):
        collect(kpi.get("items"))
    evidence_map = raw.get("evidence-map")
    if isinstance(evidence_map, dict):
        conclusion = evidence_map.get("conclusion")
        if isinstance(conclusion, dict) and isinstance(conclusion.get("id"), str):
            ids.append(conclusion["id"])
        collect(evidence_map.get("evidence"))
    grid_diagram = raw.get("grid-diagram")
    if isinstance(grid_diagram, dict):
        # The grid validator already reports ids repeated inside the picture;
        # keep one of each here so only clashes with other ids are reported.
        start = len(ids)
        collect(grid_diagram.get("nodes"))
        collect(grid_diagram.get("regions"))
        collect(grid_diagram.get("edges"))
        ids[start:] = list(dict.fromkeys(ids[start:]))
    seen: set[str] = set()
    for value in ids:
        if value in seen:
            col.add(DUPLICATE_SEMANTIC_ID, f"意味 ID '{value}' が重複しています", path)
        seen.add(value)


# ---------------------------------------------------------------------------
# grid-diagram (Phase 4)
# ---------------------------------------------------------------------------

_GRID_DIAGRAM_KEYS = {"grid", "nodes", "regions", "edges", "markers"}
_GRID_THUMB_KEYS = {"grid", "nodes", "regions", "edges"}
_GRID_SIZE_KEYS = {"cols", "rows"}
_GRID_NODE_KEYS = {"id", "label", "cell", "span", "tone"}
_GRID_REGION_KEYS = {"id", "label", "from", "to"}
_GRID_EDGE_KEYS = {"id", "from", "to", "label"}
_GRID_MARKER_KEYS = {"n", "target", "ask"}
_GRID_TONES = frozenset({"base", "primary", "warning"})
_MAX_GRID_NODE_LABEL = 14
_MAX_GRID_EDGE_LABEL = 10
_MAX_GRID_REGION_LABEL = 8
_MAX_GRID_EDGES = 16
_MAX_GRID_REGIONS = 4
_MAX_GRID_MARKERS = 5


def _grid_pair(value: object) -> tuple[int, int] | None:
    if isinstance(value, list) and len(value) == 2 and all(_is_int(v) and v >= 1 for v in value):
        return value[0], value[1]
    return None


def _validate_grid_diagram(raw: object, path: str, col: DiagnosticCollector, *,
                           thumbnail: bool = False) -> GridDiagramPayload | None:
    """Parse a grid-diagram payload, then run the shared layout checks (fail-closed)."""
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "grid-diagram はオブジェクトである必要があります", path)
        return None
    before = len(col.diagnostics)
    _check_keys(raw, _GRID_THUMB_KEYS if thumbnail else _GRID_DIAGRAM_KEYS, path, col)
    max_grid = MAX_THUMB_GRID if thumbnail else MAX_GRID
    grid = raw.get("grid")
    cols = rows = 0
    if not isinstance(grid, dict):
        col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "grid は cols と rows を持つオブジェクトである必要があります", path)
    else:
        _check_keys(grid, _GRID_SIZE_KEYS, f"{path}.grid", col)
        cols, rows = grid.get("cols"), grid.get("rows")
        if not (_is_int(cols) and _is_int(rows) and 1 <= cols <= max_grid and 1 <= rows <= max_grid):
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION,
                    f"grid.cols と grid.rows は1〜{max_grid}の整数です", f"{path}.grid")
    low, high = (1, max_grid * max_grid) if thumbnail else (2, 12)
    nodes_raw = raw.get("nodes")
    if not isinstance(nodes_raw, list) or not low <= len(nodes_raw) <= high:
        col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"nodes は{low}〜{high}件の配列である必要があります", path)
    nodes_raw = nodes_raw if isinstance(nodes_raw, list) else []
    known_ids = {item.get("id") for item in nodes_raw
                 if isinstance(item, dict) and _nonblank_str(item.get("id"))}
    nodes: list[GridNode] = []
    for i, item in enumerate(nodes_raw):
        p = f"{path}.nodes[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "node はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _GRID_NODE_KEYS, p, col)
        node_id, label, tone = item.get("id"), item.get("label"), item.get("tone", "base")
        cell, span = _grid_pair(item.get("cell")), _grid_pair(item.get("span", [1, 1]))
        if not _nonblank_str(node_id):
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "node.id は空にできません", p)
        if not _nonblank_str(label) or len(label) > _MAX_GRID_NODE_LABEL:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "node.label は1〜14字です", p)
        if cell is None:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "node.cell は [列, 行] の1以上の整数2個です", p)
        if span is None:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "node.span は [幅, 高さ] の1以上の整数2個です", p)
        tone_ok = isinstance(tone, str) and tone in _GRID_TONES
        if not tone_ok:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"未知の tone '{tone}'", p)
        if _nonblank_str(node_id) and _nonblank_str(label) and cell and span and tone_ok:
            nodes.append(GridNode(id=node_id, label=label, col=cell[0], row=cell[1],
                                  span_cols=span[0], span_rows=span[1], tone=tone))
    regions_raw = raw.get("regions", [])
    if not isinstance(regions_raw, list) or len(regions_raw) > _MAX_GRID_REGIONS:
        col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "regions は0〜4件の配列である必要があります", path)
        regions_raw = regions_raw if isinstance(regions_raw, list) else []
    regions: list[GridRegion] = []
    for i, item in enumerate(regions_raw):
        p = f"{path}.regions[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "region はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _GRID_REGION_KEYS, p, col)
        region_id, label = item.get("id"), item.get("label")
        start, end = _grid_pair(item.get("from")), _grid_pair(item.get("to"))
        if not _nonblank_str(region_id):
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "region.id は空にできません", p)
        if not _nonblank_str(label) or len(label) > _MAX_GRID_REGION_LABEL:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "region.label は1〜8字です", p)
        if start is None or end is None:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "region.from と region.to は [列, 行] の1以上の整数2個です", p)
        elif start[0] > end[0] or start[1] > end[1]:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "region.from は region.to の左上にある必要があります", p)
        elif _nonblank_str(region_id) and _nonblank_str(label):
            regions.append(GridRegion(id=region_id, label=label, from_col=start[0], from_row=start[1],
                                      to_col=end[0], to_row=end[1]))
    edges_raw = raw.get("edges", [])
    if not isinstance(edges_raw, list) or len(edges_raw) > _MAX_GRID_EDGES:
        col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "edges は0〜16件の配列である必要があります", path)
        edges_raw = edges_raw if isinstance(edges_raw, list) else []
    edges: list[GridEdge] = []
    pairs: set[tuple[str, str]] = set()
    for i, item in enumerate(edges_raw):
        p = f"{path}.edges[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "edge はオブジェクトである必要があります", p)
            continue
        _check_keys(item, _GRID_EDGE_KEYS, p, col)
        edge_id, source, target, label = item.get("id"), item.get("from"), item.get("to"), item.get("label", "")
        if not _nonblank_str(edge_id):
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "edge.id は空にできません", p)
        if not isinstance(source, str) or source not in known_ids:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"edge.from '{source}' がノードにありません", p)
        if not isinstance(target, str) or target not in known_ids:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"edge.to '{target}' がノードにありません", p)
        if source == target:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "edge.from と edge.to は別のノードである必要があります", p)
        elif not (isinstance(source, str) and isinstance(target, str)):
            pass
        elif (source, target) in pairs:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"辺 '{source}' → '{target}' が重複しています", p)
        elif (target, source) in pairs:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"辺 '{source}' → '{target}' は逆向きの辺と重なります", p)
        if not isinstance(label, str) or len(label) > _MAX_GRID_EDGE_LABEL:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "edge.label は10字以内です", p)
        if isinstance(source, str) and isinstance(target, str):
            pairs.add((source, target))
            if _nonblank_str(edge_id) and isinstance(label, str):
                edges.append(GridEdge(id=edge_id, source=source, target=target, label=label))
    markers: list[GridMarker] = []
    if "markers" in raw and not thumbnail:
        markers_raw = raw.get("markers")
        if not isinstance(markers_raw, list) or not 1 <= len(markers_raw) <= _MAX_GRID_MARKERS:
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "markers は1〜5件の配列である必要があります", path)
            markers_raw = []
        seen_n: set[int] = set()
        marked: set[str] = set()
        for i, item in enumerate(markers_raw):
            p = f"{path}.markers[{i}]"
            if not isinstance(item, dict):
                col.add(INVALID_COMPONENT_PAYLOAD, "marker はオブジェクトである必要があります", p)
                continue
            _check_keys(item, _GRID_MARKER_KEYS, p, col)
            n, target, ask = item.get("n"), item.get("target"), item.get("ask")
            if not _is_int(n) or not 1 <= n <= _MAX_GRID_MARKERS:
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "marker.n は1〜5の整数です", p)
            elif n in seen_n:
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"marker.n {n} が重複しています", p)
            if not isinstance(target, str) or target not in known_ids:
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"marker.target '{target}' がノードにありません", p)
            elif target in marked:
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, f"ノード '{target}' に番号が2つあります", p)
            if ask is not None and not _nonblank_str(ask):
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, "marker.ask は空にできません", p)
            if _is_int(n):
                seen_n.add(n)
            if isinstance(target, str):
                marked.add(target)
                if _is_int(n) and (ask is None or _nonblank_str(ask)):
                    markers.append(GridMarker(n=n, target=target, ask=ask))
    # Ids are semantic ids in the final DOM, so they must be unique across the whole picture;
    # check_layout also assumes unique node ids (it keys nodes by id).
    seen_ids: set[str] = set()
    for item_id in [n.id for n in nodes] + [r.id for r in regions] + [e.id for e in edges]:
        if item_id in seen_ids:
            col.add(DUPLICATE_SEMANTIC_ID, f"図の id '{item_id}' が重複しています", path)
        seen_ids.add(item_id)
    if len(col.diagnostics) > before:
        return None
    payload = GridDiagramPayload(cols=cols, rows=rows, nodes=tuple(nodes), regions=tuple(regions),
                                 edges=tuple(edges), markers=tuple(markers))
    for message in check_layout(payload):
        col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION, message, path)
    return None if len(col.diagnostics) > before else payload


def validate_grid_diagram(raw: object, *, thumbnail: bool = False) -> GridDiagramPayload:
    """Validate one grid-diagram payload on its own (tests, option thumbnails)."""
    col = DiagnosticCollector()
    payload = _validate_grid_diagram(raw, "grid-diagram", col, thumbnail=thumbnail)
    col.raise_if_any()
    assert payload is not None
    return payload


# ---------------------------------------------------------------------------
# Payload dispatch (S1 generalization)
# ---------------------------------------------------------------------------

_PAYLOAD_VALIDATORS = {
    "matrix": _validate_matrix,
    "flow": _validate_flow,
    "enumeration": _validate_enumeration,
    "chevron": _validate_chevron,
    "pyramid": _validate_pyramid,
    "stairs": _validate_stairs,
    "waterfall": _validate_waterfall,
    "logic-tree": _validate_logic_tree,
    "slope": _validate_slope,
    "bars": _validate_bars,
    "kpi": _validate_kpi,
    "grid-diagram": _validate_grid_diagram,
}


def _annotation_targets_matrix(payload: MatrixPayload | None) -> set[str]:
    return {c.id for c in payload.cells} if payload is not None else set()


def _annotation_targets_flow(payload: FlowPayload | None) -> set[str]:
    if payload is None:
        return set()
    return {n.id for n in payload.nodes} | {e.id for e in payload.edges}


def _annotation_targets_enumeration(payload: EnumerationPayload | None) -> set[str]:
    return {item.id for item in payload.items} if payload is not None else set()


def _annotation_targets_chevron(payload: ChevronPayload | None) -> set[str]:
    return {step.id for step in payload.steps} if payload is not None else set()


def _annotation_targets_pyramid(payload: PyramidPayload | None) -> set[str]:
    return {tier.id for tier in payload.tiers} if payload is not None else set()


def _annotation_targets_stairs(payload: StairsPayload | None) -> set[str]:
    return {stage.id for stage in payload.stages} if payload is not None else set()


def _annotation_targets_waterfall(payload: WaterfallPayload | None) -> set[str]:
    if payload is None:
        return set()
    return {payload.start.id, payload.end.id, *(step.id for step in payload.steps)}


def _annotation_targets_logic_tree(payload: LogicTreePayload | None) -> set[str]:
    if payload is None:
        return set()
    targets = {payload.root.id}
    targets.update(branch.id for branch in payload.branches)
    for branch in payload.branches:
        targets.update(leaf.id for leaf in branch.leaves)
    return targets


def _annotation_targets_slope(payload: SlopePayload | None) -> set[str]:
    return {item.id for item in payload.items} if payload is not None else set()


def _annotation_targets_bars(payload: BarsPayload | None) -> set[str]:
    return {item.id for item in payload.items} if payload is not None else set()


def _annotation_targets_kpi(payload: KpiPayload | None) -> set[str]:
    return {item.id for item in payload.items} if payload is not None else set()


def _annotation_targets_evidence_map(payload: EvidenceMapPayload | None) -> set[str]:
    if payload is None:
        return set()
    return {payload.conclusion.id, *(item.id for item in payload.evidence)}


ANNOTATION_TARGETS = {
    "matrix": _annotation_targets_matrix,
    "flow": _annotation_targets_flow,
    "enumeration": _annotation_targets_enumeration,
    "chevron": _annotation_targets_chevron,
    "pyramid": _annotation_targets_pyramid,
    "stairs": _annotation_targets_stairs,
    "waterfall": _annotation_targets_waterfall,
    "logic-tree": _annotation_targets_logic_tree,
    "slope": _annotation_targets_slope,
    "bars": _annotation_targets_bars,
    "kpi": _annotation_targets_kpi,
    "evidence-map": _annotation_targets_evidence_map,
}


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------


def validate_assembly(raw: object) -> AssemblyRequest:
    col = DiagnosticCollector()
    if not isinstance(raw, dict):
        raise ContractError.single(INVALID_COMPONENT_PAYLOAD, "assembly はオブジェクトである必要があります", "assembly")
    _check_keys(raw, _ASSEMBLY_KEYS, "assembly", col)
    version = raw.get("schemaVersion")
    if version == 1:
        col.add(INVALID_COMPONENT_PAYLOAD,
                "schemaVersion 1 は廃止されました（first-screen を conclusion / overview で書き直してください）",
                "assembly")
    elif version != _ASSEMBLY_SCHEMA_VERSION:
        col.add(INVALID_COMPONENT_PAYLOAD, f"未知の schemaVersion '{version}'", "assembly")
    document = _validate_document(raw.get("document"), "assembly.document", col)
    sections_raw = raw.get("sections")
    sections: list[object] = []
    if not isinstance(sections_raw, list):
        col.add(MISSING_REQUIRED_SLOT, "sections は非空の配列である必要があります", "assembly")
        sections_raw = []
    seen_section_ids: set[str] = set()
    doc_type = document.type if document is not None else ""
    doc_profile = document.profile if document is not None else ""
    for i, item in enumerate(sections_raw):
        p = f"assembly.sections[{i}]"
        section = _validate_section(item, p, col, seen_section_ids, doc_type, doc_profile)
        if section is not None:
            sections.append(section)
    decision_count = sum(1 for s in sections if isinstance(s, AskSection) and s.ask_type == "decision")
    if decision_count > _MAX_DECISION_ASKS:
        col.add(INVALID_COMPONENT_PAYLOAD, f"decision ask は1資料4問までです（{decision_count}問）",
                "assembly.sections")
    _validate_document_structure(sections_raw, col)
    _validate_overview_links(sections_raw, sections, col)
    _validate_grid_markers(sections, col)
    if doc_profile == "visual-stage":
        _validate_visual_stage_document(sections_raw, sections, col)
    if not col.diagnostics:
        from .repetition import check_repetition
        for message, where in check_repetition(tuple(sections)):
            col.add(REDUNDANT_TEXT, message, where)
    else:
        # The author fixes the figures in the same round instead of meeting them after the next build.
        from .figures.render import layout_findings
        for found in layout_findings(sections):
            col.add(found.code, found.message, found.path)
    col.raise_if_any()
    assert document is not None
    return AssemblyRequest(schema_version=_ASSEMBLY_SCHEMA_VERSION, document=document, sections=tuple(sections))


def _validate_document(raw: object, path: str, col: DiagnosticCollector) -> DocumentMetadata | None:
    if not isinstance(raw, dict):
        col.add(MISSING_REQUIRED_SLOT, "document はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _DOCUMENT_KEYS, path, col)
    for slot in ("id", "title", "summary"):
        if not _nonblank_str(raw.get(slot)):
            col.add(MISSING_REQUIRED_SLOT, f"document.{slot} は空にできません", path)
    type_val = raw.get("type")
    if not isinstance(type_val, str) or type_val not in _DOCUMENT_TYPES:
        col.add(MISSING_REQUIRED_SLOT, "document.type は proposal / system / research のいずれかが必要です", path)
    profile_val = raw.get("profile")
    if not isinstance(profile_val, str) or profile_val not in _DOCUMENT_PROFILES:
        col.add(MISSING_REQUIRED_SLOT, "document.profile は strict / extended / visual-stage のいずれかが必要です", path)
    return DocumentMetadata(id=raw.get("id", ""), title=raw.get("title", ""), summary=raw.get("summary", ""),
                            type=raw.get("type", ""), profile=raw.get("profile", ""))


def _validate_section(raw: object, path: str, col: DiagnosticCollector, seen_ids: set[str],
                      document_type: str = "", document_profile: str = "") -> object | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "section はオブジェクトである必要があります", path)
        return None
    kind = raw.get("kind")
    if kind == "canonical":
        _check_keys(raw, _CANONICAL_SECTION_KEYS, path, col)
        ir = _validate_canonical_ir(raw.get("ir"), f"{path}.ir", col, document_profile)
        if ir is None:
            return None
        if ir.id in seen_ids:
            col.add(DUPLICATE_SEMANTIC_ID, f"section id '{ir.id}' が重複しています", path)
        seen_ids.add(ir.id)
        return CanonicalSection(ir=ir)
    if kind == "narrative":
        return _validate_narrative_section(raw, path, col, seen_ids)
    if kind in ("figure", "points"):
        if document_profile == "visual-stage":
            col.add(INVALID_COMPONENT_PAYLOAD,
                    "visual-stage では figure / points を使えません（canonical の図だけです）", path)
        validate = validate_figure_section if kind == "figure" else validate_points_section
        return validate(raw, path, col, seen_ids)
    if kind == "first-screen":
        return _validate_first_screen_section(raw, path, col, seen_ids)
    if kind == "closing":
        return _validate_closing_section(raw, path, col, seen_ids, document_type)
    if kind == "ask":
        return _validate_ask_section(raw, path, col, seen_ids)
    if kind == "compatibility":
        return _validate_compatibility_section(raw, path, col, seen_ids)
    col.add(INVALID_COMPONENT_PAYLOAD, f"未知の section.kind '{kind}'", path)
    return None


def _validate_closing_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str],
                              document_type: str):
    before = len(col.diagnostics)
    _check_keys(raw, _CLOSING_SECTION_KEYS, path, col)
    sid = raw.get("id")
    if not _nonblank_str(sid):
        col.add(INVALID_COMPONENT_PAYLOAD, "closing.id は空にできません", path)
    blocks_raw = raw.get("blocks")
    blocks: list[ClosingBlock] = []
    if not isinstance(blocks_raw, list) or len(blocks_raw) == 0:
        col.add(INVALID_COMPONENT_PAYLOAD, "closing.blocks は非空の配列である必要があります", path)
    else:
        for i, block in enumerate(blocks_raw):
            bp = f"{path}.blocks[{i}]"
            if not isinstance(block, dict):
                col.add(INVALID_COMPONENT_PAYLOAD, "closing.blocks の各要素はオブジェクトである必要があります", bp)
                continue
            _check_keys(block, _CLOSING_BLOCK_KEYS, bp, col)
            heading = block.get("heading")
            if not _nonblank_str(heading):
                col.add(INVALID_COMPONENT_PAYLOAD, "closing.blocks[].heading は空にできません", bp)
            items_raw = block.get("items")
            if not isinstance(items_raw, list):
                col.add(INVALID_COMPONENT_PAYLOAD, "closing.blocks[].items は文字列配列である必要があります", bp)
            elif len(items_raw) == 0:
                col.add(INVALID_COMPONENT_PAYLOAD, "closing.blocks[].items は空にできません", bp)
            elif not all(isinstance(item, str) and item.strip() != "" for item in items_raw):
                col.add(INVALID_COMPONENT_PAYLOAD,
                        "closing.blocks[].items の各要素は非空文字列である必要があります", bp)
            elif _nonblank_str(heading):
                blocks.append(ClosingBlock(heading=heading, items=tuple(items_raw)))
    required = _CLOSING_REQUIRED.get(document_type, ()) if isinstance(document_type, str) else ()
    present = {b.heading for b in blocks}
    for heading in required:
        if heading not in present:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"closing に必須見出し '{heading}' がありません（document.type={document_type}）", path)
    if len(col.diagnostics) > before:
        return None
    if sid in seen_ids:
        col.add(DUPLICATE_SEMANTIC_ID, f"section id '{sid}' が重複しています", path)
        return None
    seen_ids.add(sid)
    return ClosingSection(id=sid, blocks=tuple(blocks))


def _validate_first_screen_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]):
    before = len(col.diagnostics)
    _check_keys(raw, _FIRST_SCREEN_SECTION_KEYS, path, col)
    sid = raw.get("id")
    if not _nonblank_str(sid):
        col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.id は空にできません", path)
    conclusion = raw.get("conclusion")
    if not _nonblank_str(conclusion):
        col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.conclusion は空にできません", path)
    else:
        sentences = split_sentences(conclusion)
        if sentences is None or len(sentences) > _MAX_CONCLUSION_SENTENCES:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    "first-screen.conclusion は文末（。！？!?）で終わる1〜3文である必要があります", path)
        else:
            for sentence in sentences:
                if len(sentence) > _MAX_CONCLUSION_SENTENCE_CHARS:
                    col.add(INVALID_COMPONENT_PAYLOAD,
                            f"first-screen.conclusion の各文は80字以内です（{len(sentence)}字）", path)
    overview = _validate_overview(raw.get("overview"), f"{path}.overview", col) if "overview" in raw else None
    if len(col.diagnostics) > before:
        return None
    if sid in seen_ids:
        col.add(DUPLICATE_SEMANTIC_ID, f"section id '{sid}' が重複しています", path)
        return None
    seen_ids.add(sid)
    return FirstScreenSection(id=sid, conclusion=conclusion, overview=overview)


def _validate_overview(raw: object, path: str, col: DiagnosticCollector) -> Overview | None:
    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview はオブジェクトである必要があります", path)
        return None
    _check_keys(raw, _OVERVIEW_KEYS, path, col)
    section = raw.get("section")
    if not _nonblank_str(section):
        col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.section は空にできません", path)
    markers_raw = raw.get("markers")
    if not isinstance(markers_raw, list) or not 1 <= len(markers_raw) <= _MAX_OVERVIEW_MARKERS:
        col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.markers は1〜5件の配列である必要があります", path)
        return None
    markers: list[OverviewMarker] = []
    bad_n = False
    for i, item in enumerate(markers_raw):
        mp = f"{path}.markers[{i}]"
        if not isinstance(item, dict):
            col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.markers の各要素はオブジェクトである必要があります", mp)
            continue
        _check_keys(item, _OVERVIEW_MARKER_KEYS, mp, col)
        label, target = item.get("label"), item.get("target")
        if not _nonblank_str(label) or len(label) > _MAX_OVERVIEW_LABEL_CHARS:
            col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.markers[].label は1〜30字です", mp)
        if not _nonblank_str(target):
            col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.markers[].target は空にできません", mp)
        n = item.get("n")
        if isinstance(n, bool) or not isinstance(n, int):
            col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.markers[].n は整数である必要があります", mp)
            bad_n = True
            continue
        markers.append(OverviewMarker(n=n, label=label or "", target=target or ""))
    # A non-integer n is already reported; its gap must not also read as a sequence error.
    if not bad_n and [m.n for m in markers] != list(range(1, len(markers) + 1)):
        col.add(INVALID_COMPONENT_PAYLOAD, "first-screen.overview.markers の n は1からの連番である必要があります", path)
    return Overview(section=section or "", markers=tuple(markers))


def _validate_overview_links(sections_raw: list, sections: list[object], col: DiagnosticCollector) -> None:
    """Cross-section rules for the overview: placement, marker targets, and when it is required."""
    from .document_sections import extract_first_h2, has_marker_heading

    first = sections[0] if sections and isinstance(sections[0], FirstScreenSection) else None
    if first is None:
        return
    headed = sum(1 for s in sections
                 if isinstance(s, FigureSection)
                 or isinstance(s, NarrativeSection) and extract_first_h2(s.markup) is not None)
    asks = sum(1 for s in sections if isinstance(s, AskSection))
    if first.overview is None:
        if headed >= 3 or asks >= 3:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    "h2 節または ask が3つ以上ある資料では first-screen.overview が必要です",
                    "assembly.sections[0]")
        return
    # A section that was refused above is already reported; its missing id is not a second mistake.
    kept = {s.ir.id if isinstance(s, CanonicalSection) else getattr(s, "id", None) for s in sections}
    refused = {found for raw in sections_raw if isinstance(raw, dict)
               for found in (raw.get("id"), raw["ir"].get("id") if isinstance(raw.get("ir"), dict) else None)
               if isinstance(found, str) and found not in kept}
    second = sections[1] if len(sections) > 1 else None
    second_id = (second.ir.id if isinstance(second, CanonicalSection)
                 else second.id if isinstance(second, FigureSection) else None)
    if second_id != first.overview.section and first.overview.section not in refused:
        col.add(INVALID_COMPONENT_PAYLOAD,
                "first-screen.overview.section は first-screen 直後の figure / points / canonical セクションの id である必要があります",
                "assembly.sections[0].overview")
    linkable = {s.id: s for s in sections if isinstance(s, (AskSection, NarrativeSection, FigureSection, ClosingSection))}
    for i, marker in enumerate(first.overview.markers):
        target = linkable.get(marker.target)
        if target is None and marker.target in refused:
            continue
        if target is None:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"first-screen.overview.markers[{i}].target '{marker.target}' は ask / narrative / figure / points / closing セクションの id である必要があります",
                    "assembly.sections[0].overview")
        elif isinstance(target, NarrativeSection) and not has_marker_heading(target.markup):
            # The number is echoed on the narrative's first h2 (else h3); without one the
            # final v4 marker check would fail after rendering, so say it here instead.
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"first-screen.overview.markers[{i}].target '{marker.target}' の narrative には番号を付ける h2 か h3 が必要です",
                    "assembly.sections[0].overview")


def _validate_grid_markers(sections: list[object], col: DiagnosticCollector) -> None:
    """Numbers on a grid-diagram are the overview's numbers: only on the overview figure, all of them."""
    first = sections[0] if sections and isinstance(sections[0], FirstScreenSection) else None
    overview = first.overview if first is not None else None
    overview_id = overview.section if overview is not None else None
    for section in sections:
        if isinstance(section, CanonicalSection) and section.ir.grid_diagram is not None:
            grid, section_id = section.ir.grid_diagram, section.ir.id
        elif isinstance(section, FigureSection) and section.form == "grid-diagram":
            grid, section_id = section.body, section.id
        else:
            continue
        where = f"assembly.sections[{sections.index(section)}]"
        if section_id != overview_id:
            if grid.markers:
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION,
                        "grid-diagram の markers は first-screen.overview の図にだけ付けられます", where)
            continue
        targets = {m.n: m.target for m in overview.markers}
        if {m.n for m in grid.markers} != set(targets):
            col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION,
                    "全体図の grid-diagram の markers は first-screen.overview.markers と同じ番号を持つ必要があります",
                    where)
        for marker in grid.markers:
            if marker.ask is not None and targets.get(marker.n) != marker.ask:
                col.add(GRID_DIAGRAM_STRUCTURE_VIOLATION,
                        f"grid-diagram の marker {marker.n} の ask '{marker.ask}' は"
                        f" first-screen.overview.markers の同じ番号の target と一致する必要があります",
                        where)


def _validate_ask_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]):
    before = len(col.diagnostics)
    _check_keys(raw, _ASK_SECTION_KEYS, path, col)
    sid = raw.get("id")
    if not _nonblank_str(sid):
        col.add(INVALID_COMPONENT_PAYLOAD, "ask.id は空にできません", path)
    ask_type = raw.get("askType")
    if not isinstance(ask_type, str) or ask_type not in _ASK_TYPES:
        col.add(INVALID_COMPONENT_PAYLOAD,
                "ask.askType は decision / request / hypothesis のいずれかが必要です", path)
        ask_type = ""
    present = set(raw.keys()) - {"kind", "id", "askType"}
    if ask_type == "decision":
        foreign = present - _DECISION_ONLY_KEYS
        if foreign:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"decision ask に不正なフィールド {sorted(foreign)}", path)
        section = _validate_ask_decision(raw, path, col)
    elif ask_type == "request":
        foreign = present - _REQUEST_ONLY_KEYS
        if foreign:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"request ask に不正なフィールド {sorted(foreign)}", path)
        section = _validate_ask_request(raw, path, col)
    elif ask_type == "hypothesis":
        foreign = present - _HYPOTHESIS_ONLY_KEYS
        if foreign:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    f"hypothesis ask に不正なフィールド {sorted(foreign)}", path)
        section = _validate_ask_hypothesis(raw, path, col)
    else:
        section = None
    if len(col.diagnostics) > before or section is None:
        return None
    if sid in seen_ids:
        col.add(DUPLICATE_SEMANTIC_ID, f"section id '{sid}' が重複しています", path)
        return None
    seen_ids.add(sid)
    return section


def _validate_ask_decision(raw: dict, path: str, col: DiagnosticCollector) -> AskSection | None:
    before = len(col.diagnostics)
    question = raw.get("question")
    if not _nonblank_str(question):
        col.add(INVALID_COMPONENT_PAYLOAD, "decision.question は空にできません", path)
    evidence = raw.get("evidence")
    if not _nonblank_str(evidence):
        col.add(INVALID_COMPONENT_PAYLOAD,
                "decision.evidence は空にできません（file:line か実行結果の引用）", path)
    elif len(evidence) > _MAX_EVIDENCE_CHARS:
        col.add(INVALID_COMPONENT_PAYLOAD, f"decision.evidence は200字以内です（{len(evidence)}字）", path)
    elif not _EVIDENCE_RE.search(evidence):
        col.add(INVALID_COMPONENT_PAYLOAD,
                "decision.evidence には file:line か「」で囲んだ実行結果の引用が必要です", path)
    if "noDefaultReason" in raw:
        col.add(INVALID_COMPONENT_PAYLOAD,
                "decision.noDefaultReason は廃止されました。推奨案を defaultId で示してください", path)
    default_id = raw.get("defaultId")
    options_raw = raw.get("options")
    options: list[AskOption] = []
    option_ids: set[str] = set()
    if not isinstance(options_raw, list) or len(options_raw) < 2:
        col.add(INVALID_COMPONENT_PAYLOAD, "decision.options は2件以上必要です", path)
    else:
        for i, item in enumerate(options_raw):
            op = f"{path}.options[{i}]"
            if not isinstance(item, dict):
                col.add(INVALID_COMPONENT_PAYLOAD, "decision.options の各要素はオブジェクトである必要があります", op)
                continue
            _check_keys(item, _ASK_OPTION_KEYS, op, col)
            oid = item.get("id")
            accepted_id = False
            if not _nonblank_str(oid):
                col.add(INVALID_COMPONENT_PAYLOAD, "decision.options[].id は空にできません", op)
            elif oid in option_ids:
                col.add(DUPLICATE_SEMANTIC_ID, f"option id '{oid}' が重複しています", op)
            else:
                option_ids.add(oid)
                accepted_id = True
            label = item.get("label")
            if not _nonblank_str(label):
                col.add(INVALID_COMPONENT_PAYLOAD, "decision.options[].label は空にできません", op)
            tradeoff = item.get("tradeoff")
            if not _nonblank_str(tradeoff):
                col.add(INVALID_COMPONENT_PAYLOAD, "decision.options[].tradeoff は空にできません", op)
            benefit = item.get("benefit")
            if not _nonblank_str(benefit):
                if accepted_id and oid != default_id:
                    col.add(INVALID_COMPONENT_PAYLOAD,
                            f"推奨でない選択肢 '{oid}' にも benefit（選ぶ理由）が必要です", op)
                else:
                    col.add(INVALID_COMPONENT_PAYLOAD, "decision.options[].benefit は空にできません", op)
            withdrawn = item.get("withdrawn", False)
            if not isinstance(withdrawn, bool):
                col.add(INVALID_COMPONENT_PAYLOAD,
                        "decision.options[].withdrawn は true / false のいずれかです", op)
                withdrawn = False
            figure = None
            if "figure" in item:
                figure = _validate_option_figure(item["figure"], f"{op}.figure", col)
            if accepted_id and _nonblank_str(label) and _nonblank_str(tradeoff) and _nonblank_str(benefit):
                options.append(AskOption(id=oid, label=label, tradeoff=tradeoff,
                                         benefit=benefit, withdrawn=withdrawn, figure=figure))
        if len(options) == len(options_raw) and sum(1 for o in options if not o.withdrawn) < 2:
            col.add(INVALID_COMPONENT_PAYLOAD, "decision の取り下げていない選択肢は2件以上必要です", path)
        pictured = [isinstance(item, dict) and "figure" in item
                    for item in options_raw if not (isinstance(item, dict) and item.get("withdrawn") is True)]
        if any(pictured) and not all(pictured):
            col.add(INVALID_COMPONENT_PAYLOAD,
                    "選択肢の図は、取り下げていない選択肢すべてに付ける必要があります", path)
    if default_id is None:
        col.add(INVALID_COMPONENT_PAYLOAD, "decision には推奨案の defaultId が必要です", path)
    elif not _nonblank_str(default_id):
        col.add(INVALID_COMPONENT_PAYLOAD, "decision.defaultId は空にできません", path)
    elif default_id not in option_ids:
        col.add(INVALID_COMPONENT_PAYLOAD, f"decision.defaultId '{default_id}' が options にありません", path)
    elif any(o.id == default_id and o.withdrawn for o in options):
        col.add(INVALID_COMPONENT_PAYLOAD, "decision.defaultId は取り下げた選択肢を指せません", path)
    if len(col.diagnostics) > before:
        return None
    return AskSection(id=raw["id"], ask_type="decision", question=question,
                      options=tuple(options), default_id=default_id, evidence=evidence)


def _validate_option_figure(raw: object, path: str, col: DiagnosticCollector):
    """The picture of one option: the current form, or the older one with a written grid and labels."""
    from .figures.forms import read_grid
    from .figures.reader import Reader

    if not isinstance(raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "選択肢の figure はオブジェクトである必要があります", path)
        return None
    nodes = raw.get("nodes")
    named = isinstance(nodes, list) and any(isinstance(node, dict) and "name" in node for node in nodes)
    if "grid" in raw and not named:
        return _validate_grid_diagram(raw, path, col, thumbnail=True)
    before = len(col.diagnostics)
    figure = read_grid(raw, Reader(path, col), thumb=True)
    return figure if len(col.diagnostics) == before else None


def _validate_ask_request(raw: dict, path: str, col: DiagnosticCollector) -> AskSection | None:
    before = len(col.diagnostics)
    steps_raw = raw.get("steps")
    steps: list[AskStep] = []
    if not isinstance(steps_raw, list) or len(steps_raw) == 0:
        col.add(INVALID_COMPONENT_PAYLOAD, "request.steps は1件以上必要です", path)
    else:
        for i, item in enumerate(steps_raw):
            sp = f"{path}.steps[{i}]"
            if not isinstance(item, dict):
                col.add(INVALID_COMPONENT_PAYLOAD, "request.steps の各要素はオブジェクトである必要があります", sp)
                continue
            _check_keys(item, _ASK_STEP_KEYS, sp, col)
            role = item.get("role")
            if not isinstance(role, str) or role not in _ASK_ROLES:
                col.add(INVALID_COMPONENT_PAYLOAD,
                        "request.steps[].role は user / agent / third-party のみ有効です", sp)
            role_label = item.get("roleLabel")
            if not _nonblank_str(role_label):
                col.add(INVALID_COMPONENT_PAYLOAD, "request.steps[].roleLabel は空にできません", sp)
            text = item.get("text")
            if not _nonblank_str(text):
                col.add(INVALID_COMPONENT_PAYLOAD, "request.steps[].text は空にできません", sp)
            if (isinstance(role, str) and role in _ASK_ROLES
                    and _nonblank_str(role_label) and _nonblank_str(text)):
                steps.append(AskStep(role=role, role_label=role_label, text=text))
    if len(col.diagnostics) > before:
        return None
    return AskSection(id=raw["id"], ask_type="request", steps=tuple(steps))


def _validate_ask_hypothesis(raw: dict, path: str, col: DiagnosticCollector) -> AskSection | None:
    before = len(col.diagnostics)
    claim_raw = raw.get("claim")
    claim: AskClaim | None = None
    if not isinstance(claim_raw, dict):
        col.add(INVALID_COMPONENT_PAYLOAD, "hypothesis.claim はオブジェクトである必要があります", path)
    else:
        _check_keys(claim_raw, _ASK_CLAIM_KEYS, f"{path}.claim", col)
        text = claim_raw.get("text")
        if not _nonblank_str(text):
            col.add(INVALID_COMPONENT_PAYLOAD, "hypothesis.claim.text は空にできません", path)
        certainty = claim_raw.get("certainty")
        if not isinstance(certainty, str) or certainty not in _ASK_CERTAINTY:
            col.add(INVALID_COMPONENT_PAYLOAD,
                    "hypothesis.claim.certainty は confirmed / inferred / unverified のいずれかが必要です",
                    path)
        elif _nonblank_str(text):
            claim = AskClaim(text=text, certainty=certainty)
    verify = raw.get("verify")
    if not _nonblank_str(verify):
        col.add(INVALID_COMPONENT_PAYLOAD, "hypothesis.verify は空にできません", path)
    if len(col.diagnostics) > before or claim is None:
        return None
    return AskSection(id=raw["id"], ask_type="hypothesis", claim=claim, verify=verify)


def _validate_narrative_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]):
    # Narrative accepts only id and markup. Provenance, relationship, selection,
    # or asset fields are authoring violations.
    before = len(col.diagnostics)
    for key in raw:
        if key not in _NARRATIVE_SECTION_KEYS:
            col.add(INVALID_NARRATIVE_SECTION, f"narrative に不正なフィールド '{key}'", path)
    sid = raw.get("id")
    if not _nonblank_str(sid):
        col.add(INVALID_NARRATIVE_SECTION, "narrative.id は空にできません", path)
    markup = raw.get("markup")
    if not _nonblank_str(markup):
        col.add(INVALID_NARRATIVE_SECTION, "narrative.markup は空にできません", path)
    elif isinstance(markup, str):
        for code, message in scan_author_markup_bans(
            markup,
            section_label="narrative",
            forbid_reserved=True,
            code=INVALID_NARRATIVE_SECTION,
        ):
            col.add(code, message, path)
    reason = raw.get("textReason")
    low, high = _TEXT_REASON_CHARS
    if "textReason" in raw and not (isinstance(reason, str) and low <= len(reason.strip()) <= high):
        col.add(INVALID_NARRATIVE_SECTION, f"textReason は{low}〜{high}字で、図にしない理由を書いてください", path)
    if len(col.diagnostics) > before:
        return None
    if sid in seen_ids:
        col.add(DUPLICATE_SEMANTIC_ID, f"section id '{sid}' が重複しています", path)
        return None
    seen_ids.add(sid)
    return NarrativeSection(id=sid, markup=raw["markup"], text_reason=reason.strip() if reason else None)


def _validate_compatibility_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]):
    # Compatibility accepts only id, markup, and provenance. Any relationship,
    # selection, renderer, style, or script field is a provenance violation.
    before = len(col.diagnostics)
    for key in raw:
        if key not in _COMPAT_SECTION_KEYS:
            col.add(INVALID_COMPATIBILITY_PROVENANCE, f"compatibility に不正なフィールド '{key}'", path)
    sid = raw.get("id")
    if not _nonblank_str(sid):
        col.add(INVALID_COMPATIBILITY_PROVENANCE, "compatibility.id は空にできません", path)
    markup = raw.get("markup")
    if not _nonblank_str(markup):
        col.add(INVALID_COMPATIBILITY_PROVENANCE, "compatibility.markup は空にできません", path)
    elif isinstance(markup, str):
        for code, message in scan_author_markup_bans(
            markup,
            section_label="compatibility",
            forbid_reserved=False,
            code=INVALID_COMPATIBILITY_PROVENANCE,
        ):
            col.add(code, message, path)
        if _has_block_number_attr(markup):
            col.add(INVALID_COMPATIBILITY_PROVENANCE,
                    "compatibility に data-ve-blk は書けません（ビルドが付与します）", path)
    prov = raw.get("provenance")
    provenance = None
    if not isinstance(prov, dict):
        col.add(INVALID_COMPATIBILITY_PROVENANCE, "provenance はオブジェクトである必要があります", path)
    else:
        for key in prov:
            if key not in _PROVENANCE_KEYS:
                col.add(INVALID_COMPATIBILITY_PROVENANCE, f"provenance に不正なフィールド '{key}'", path)
        source = prov.get("source")
        reason = prov.get("reason")
        fmt = prov.get("format")
        if source not in _COMPAT_SOURCES:
            col.add(INVALID_COMPATIBILITY_PROVENANCE, f"未知の compatibility source '{source}'", path)
        if reason not in _COMPAT_REASONS:
            col.add(INVALID_COMPATIBILITY_PROVENANCE, f"未知の compatibility reason '{reason}'", path)
        if not _nonblank_str(fmt):
            col.add(INVALID_COMPATIBILITY_PROVENANCE, "provenance.format は空にできません", path)
        if source in _COMPAT_SOURCES and reason in _COMPAT_REASONS and _nonblank_str(fmt):
            provenance = CompatibilityProvenance(source=source, reason=reason, format=fmt)
    if isinstance(sid, str) and sid in seen_ids:
        col.add(DUPLICATE_SEMANTIC_ID, f"section id '{sid}' が重複しています", path)
    if isinstance(sid, str):
        seen_ids.add(sid)
    if len(col.diagnostics) > before or provenance is None or not _nonblank_str(sid) or not _nonblank_str(markup):
        return None
    return CompatibilitySection(id=sid, markup=markup, provenance=provenance)
