"""Bounded diagnostics for the component foundation.

The diagnostic vocabulary is a small, closed set. Later tasks consume these
exact codes; nothing invents new ones. A ``ContractError`` carries one or more
diagnostics and is raised, never silently swallowed.
"""
from __future__ import annotations

from dataclasses import dataclass, field


MAX_DIAGNOSTICS = 32
MAX_DIAGNOSTIC_MESSAGE_CHARS = 384
MAX_DIAGNOSTIC_PATH_CHARS = 384
MAX_CONTRACT_ERROR_CHARS = 16384
_OMITTED_MESSAGE = "診断上限により追加の{count}件を省略しました"


def _truncate(value: object, limit: int) -> str:
    rendered = str(value)
    if len(rendered) <= limit:
        return rendered
    return rendered[:limit - 1] + "…"

# Task 1 — contract / IR codes.
INVALID_RELATIONSHIP_DECLARATION = "invalid_relationship_declaration"
INVALID_COMPONENT_PAYLOAD = "invalid_component_payload"
DUPLICATE_SEMANTIC_ID = "duplicate_semantic_id"
INVALID_MATRIX_REFERENCE = "invalid_matrix_reference"
INVALID_FLOW_EDGE = "invalid_flow_edge"
MISSING_REQUIRED_SLOT = "missing_required_slot"
FORBIDDEN_AUTHORING_FIELD = "forbidden_authoring_field"
INVALID_COMPATIBILITY_PROVENANCE = "invalid_compatibility_provenance"

# Narrative section codes.
INVALID_NARRATIVE_SECTION = "invalid_narrative_section"

# Task 2 — selection codes.
NO_MATCHING_COMPONENT = "no_matching_component"
SELECTION_OUTSIDE_CANDIDATE_SET = "selection_outside_candidate_set"
SELECTION_REASON_MISMATCH = "selection_reason_mismatch"

# Task 2 — registry / fail-closed resolution codes.
INVALID_REGISTRY_ENTRY = "invalid_registry_entry"
UNKNOWN_COMPONENT = "unknown_component"
UNKNOWN_RENDERER = "unknown_renderer"
UNKNOWN_DEPENDENCY = "unknown_dependency"
UNKNOWN_CHECKER_RULE = "unknown_checker_rule"
INVALID_ASSET_DEFINITION = "invalid_asset_definition"

# Task 3 — skeleton / safety codes.
MISSING_CONTROLLED_MARKER = "missing_controlled_marker"
FIXED_REGION_MISMATCH = "fixed_region_mismatch"
FORBIDDEN_CONTENT_MARKUP = "forbidden_content_markup"
INVALID_CONTROLLED_ASSET = "invalid_controlled_asset"

# Task 4 — assembly / composition codes.
DUPLICATE_SECTION_ID = "duplicate_section_id"
RENDERER_FAILURE = "renderer_failure"
FINAL_CHECK_FAILURE = "final_check_failure"

# Task 1 — flow topology codes.
FLOW_TOPOLOGY_VIOLATION = "flow_topology_violation"
FLOW_TOPOLOGY_TOO_COMPLEX = "flow_topology_too_complex"

# Task 7 — manifest-to-DOM / final provenance codes.
MANIFEST_DOM_MISMATCH = "manifest_dom_mismatch"
MISSING_PROVENANCE = "missing_provenance"

# Round 2 — artifact-only semantic/static integrity of the final DOM.
ARTIFACT_SEMANTIC_MISMATCH = "artifact_semantic_mismatch"

# S1 — enumeration structure codes.
ENUMERATION_STRUCTURE_VIOLATION = "enumeration_structure_violation"
ENUMERATION_EMPHASIS_NOT_FOUND = "enumeration-emphasis-not-found"

# S2 — chevron structure codes.
CHEVRON_STRUCTURE_VIOLATION = "chevron_structure_violation"

# S3 — pyramid / stairs structure codes.
PYRAMID_STRUCTURE_VIOLATION = "pyramid_structure_violation"
STAIRS_STRUCTURE_VIOLATION = "stairs_structure_violation"
LOGIC_TREE_STRUCTURE_VIOLATION = "logic_tree_structure_violation"
WATERFALL_STRUCTURE_VIOLATION = "waterfall_structure_violation"
WATERFALL_ARITHMETIC_MISMATCH = "waterfall_arithmetic_mismatch"

# S6 — slope / evidence-map / renderer-svg codes.
SLOPE_STRUCTURE_VIOLATION = "slope_structure_violation"
EVIDENCE_MAP_STRUCTURE_VIOLATION = "evidence_map_structure_violation"
RENDERER_SVG_VIOLATION = "renderer_svg_violation"

# S7 — bars structure codes.
BARS_ITEM_LIMIT = "bars-item-limit"
BARS_WIDTH_CLASSES = "bars-width-classes"

# S7 — kpi structure codes.
KPI_ITEM_LIMIT = "kpi-item-limit"
KPI_STRUCTURE_VIOLATION = "kpi_structure_violation"

# Phase 4 — grid-diagram structure and layout codes.
GRID_DIAGRAM_STRUCTURE_VIOLATION = "grid_diagram_structure_violation"

# Task 7 — ask block contract codes.
ASK_CONTRACT_VIOLATION = "ask_contract_violation"

# Task 8 — final-document structure checks (group 3).
DOCUMENT_STRUCTURE_VIOLATION = "document_structure_violation"

# Task 3 — document-wide notation rules.
NOTATION_EMPHASIS_LIMIT = "notation-emphasis-limit"
NOTATION_HIGHLIGHT_LIMIT = "notation-highlight-limit"
NOTATION_CERTAINTY_VOCABULARY = "notation-certainty-vocabulary"
QUANTITATIVE_UNIT_REQUIRED = "quantitative-unit-required"

# S4 — matrix concept presentation codes.
MATRIX_CONCEPT_LENGTH = "matrix-concept-length"
REDUNDANT_TEXT = "redundant_text"

# @3 figures, the text gate and the drawn-page check.
FIGURE_CONTRACT_VIOLATION = "figure_contract_violation"
FIGURE_LAYOUT_VIOLATION = "figure_layout_violation"
TEXT_REASON_REQUIRED = "text_reason_required"
RENDER_CHECK_VIOLATION = "render_check_violation"

ALL_CODES = frozenset({
    INVALID_RELATIONSHIP_DECLARATION,
    INVALID_COMPONENT_PAYLOAD,
    DUPLICATE_SEMANTIC_ID,
    INVALID_MATRIX_REFERENCE,
    INVALID_FLOW_EDGE,
    MISSING_REQUIRED_SLOT,
    FORBIDDEN_AUTHORING_FIELD,
    INVALID_COMPATIBILITY_PROVENANCE,
    INVALID_NARRATIVE_SECTION,
    NO_MATCHING_COMPONENT,
    SELECTION_OUTSIDE_CANDIDATE_SET,
    SELECTION_REASON_MISMATCH,
    INVALID_REGISTRY_ENTRY,
    UNKNOWN_COMPONENT,
    UNKNOWN_RENDERER,
    UNKNOWN_DEPENDENCY,
    UNKNOWN_CHECKER_RULE,
    INVALID_ASSET_DEFINITION,
    MISSING_CONTROLLED_MARKER,
    FIXED_REGION_MISMATCH,
    FORBIDDEN_CONTENT_MARKUP,
    INVALID_CONTROLLED_ASSET,
    DUPLICATE_SECTION_ID,
    RENDERER_FAILURE,
    FINAL_CHECK_FAILURE,
    MANIFEST_DOM_MISMATCH,
    MISSING_PROVENANCE,
    ARTIFACT_SEMANTIC_MISMATCH,
    FLOW_TOPOLOGY_VIOLATION,
    FLOW_TOPOLOGY_TOO_COMPLEX,
    ASK_CONTRACT_VIOLATION,
    DOCUMENT_STRUCTURE_VIOLATION,
    ENUMERATION_STRUCTURE_VIOLATION,
    ENUMERATION_EMPHASIS_NOT_FOUND,
    CHEVRON_STRUCTURE_VIOLATION,
    PYRAMID_STRUCTURE_VIOLATION,
    STAIRS_STRUCTURE_VIOLATION,
    LOGIC_TREE_STRUCTURE_VIOLATION,
    WATERFALL_STRUCTURE_VIOLATION,
    WATERFALL_ARITHMETIC_MISMATCH,
    SLOPE_STRUCTURE_VIOLATION,
    EVIDENCE_MAP_STRUCTURE_VIOLATION,
    RENDERER_SVG_VIOLATION,
    BARS_ITEM_LIMIT,
    BARS_WIDTH_CLASSES,
    KPI_ITEM_LIMIT,
    KPI_STRUCTURE_VIOLATION,
    GRID_DIAGRAM_STRUCTURE_VIOLATION,
    NOTATION_EMPHASIS_LIMIT,
    NOTATION_HIGHLIGHT_LIMIT,
    NOTATION_CERTAINTY_VOCABULARY,
    QUANTITATIVE_UNIT_REQUIRED,
    MATRIX_CONCEPT_LENGTH,
    REDUNDANT_TEXT,
    FIGURE_CONTRACT_VIOLATION,
    FIGURE_LAYOUT_VIOLATION,
    TEXT_REASON_REQUIRED,
    RENDER_CHECK_VIOLATION,
})


@dataclass(frozen=True)
class Diagnostic:
    """One bounded, human-readable finding."""

    code: str
    message: str
    path: str = ""

    def __post_init__(self) -> None:
        if self.code not in ALL_CODES:
            raise ValueError(f"unknown diagnostic code: {self.code}")
        object.__setattr__(self, "message", _truncate(self.message, MAX_DIAGNOSTIC_MESSAGE_CHARS))
        object.__setattr__(self, "path", _truncate(self.path, MAX_DIAGNOSTIC_PATH_CHARS))

    def __str__(self) -> str:
        where = f" [{self.path}]" if self.path else ""
        return f"{self.code}: {self.message}{where}"


class ContractError(Exception):
    """Raised when authoring, registry, or checker contracts are violated."""

    def __init__(self, diagnostics: list[Diagnostic]):
        if not diagnostics:
            raise ValueError("ContractError requires at least one diagnostic")
        source = list(diagnostics)
        if len(source) > MAX_DIAGNOSTICS:
            omitted = len(source) - (MAX_DIAGNOSTICS - 1)
            source = source[:MAX_DIAGNOSTICS - 1] + [Diagnostic(
                source[MAX_DIAGNOSTICS - 1].code,
                _OMITTED_MESSAGE.format(count=omitted),
                source[MAX_DIAGNOSTICS - 1].path,
            )]
        self.diagnostics = source
        rendered = "; ".join(str(d) for d in self.diagnostics)
        super().__init__(_truncate(rendered, MAX_CONTRACT_ERROR_CHARS))

    @classmethod
    def single(cls, code: str, message: str, path: str = "") -> "ContractError":
        return cls([Diagnostic(code, message, path)])

    @property
    def codes(self) -> set[str]:
        return {d.code for d in self.diagnostics}


@dataclass
class DiagnosticCollector:
    """Accumulates diagnostics so a validator can report several at once."""

    diagnostics: list[Diagnostic] = field(default_factory=list)
    _omitted: int = field(default=0, init=False, repr=False, compare=False)

    def add(self, code: str, message: str, path: str = "") -> None:
        diagnostic = Diagnostic(code, message, path)
        if len(self.diagnostics) < MAX_DIAGNOSTICS:
            self.diagnostics.append(diagnostic)
            return
        if self._omitted == 0:
            # Keep the stable cap inclusive of one explicit omission marker.
            # The prior final finding and this new finding are now omitted.
            self._omitted = 2
            self.diagnostics[-1] = Diagnostic(
                diagnostic.code,
                _OMITTED_MESSAGE.format(count=self._omitted),
                diagnostic.path,
            )
            return
        self._omitted += 1
        marker = self.diagnostics[-1]
        self.diagnostics[-1] = Diagnostic(
            marker.code,
            _OMITTED_MESSAGE.format(count=self._omitted),
            marker.path,
        )

    def __bool__(self) -> bool:
        return bool(self.diagnostics)

    def raise_if_any(self) -> None:
        if self.diagnostics:
            raise ContractError(self.diagnostics)
