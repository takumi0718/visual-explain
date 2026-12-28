"""Typed IR of the @3 figures: meaning only, never positions or colours."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

FORMS = ("flow", "evidence-map", "enumeration")


@dataclass(frozen=True)
class FlowNode:
    id: str
    name: str
    lane: str


@dataclass(frozen=True)
class FlowEdge:
    id: str
    source: str
    target: str
    kind: str                                   # next | branch | back
    label: str


@dataclass(frozen=True)
class FlowFigure:
    lane_axis: str
    lanes: tuple[str, ...]
    nodes: tuple[FlowNode, ...]
    edges: tuple[FlowEdge, ...]


@dataclass(frozen=True)
class Graph:
    """``change`` keeps the base as 100, so its values are (100, 100 + percent)."""
    kind: str                                   # compare | change | range
    unit: str
    names: tuple[str, ...]
    values: tuple[Decimal, ...]


@dataclass(frozen=True)
class Evidence:
    id: str
    supports: str
    note: str
    certainty: str
    source: str
    graph: Graph | None


@dataclass(frozen=True)
class EvidenceFigure:
    conclusion: str
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True)
class EnumItem:
    id: str
    name: str
    note: str
    value: str
    unit: str
    attention: bool


@dataclass(frozen=True)
class EnumerationFigure:
    items: tuple[EnumItem, ...]


@dataclass(frozen=True)
class Detail:
    heading: str
    body: str


@dataclass(frozen=True)
class FigureSection:
    id: str
    form: str
    claim: str
    certainty: str
    body: FlowFigure | EvidenceFigure | EnumerationFigure
    sources: tuple[str, ...] = ()
    details: tuple[Detail, ...] = ()
