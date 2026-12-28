"""Typed IR of the @3 figures: meaning only, never positions or colours."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ..model import GridMarker, GridNode, GridRegion

FORMS = ("flow", "evidence-map", "enumeration", "matrix", "chevron", "logic-tree", "grid-diagram", "bars", "kpi", "slope")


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
class MatrixCell:
    """A sentence, or a few words with either a mark (yes / partial / no) or a level (1 to 3)."""
    text: str
    note: str = ""
    mark: str = ""
    level: int = 0


@dataclass(frozen=True)
class MatrixRow:
    name: str
    cells: tuple[MatrixCell, ...]


@dataclass(frozen=True)
class MatrixFigure:
    row_axis: str
    columns: tuple[str, ...]
    rows: tuple[MatrixRow, ...]
    highlight: tuple[str, int] | None           # ("row", index) or ("column", index)


@dataclass(frozen=True)
class ChevronStep:
    id: str
    name: str
    note: str
    hands_over: str                             # what the next step receives


@dataclass(frozen=True)
class ChevronFigure:
    steps: tuple[ChevronStep, ...]
    loop: str                                   # why the last step leads back to the first; empty: it does not


@dataclass(frozen=True)
class TreeBranch:
    id: str
    name: str
    leaves: tuple[str, ...]
    key: str                                    # why this branch stands out; empty: it does not


@dataclass(frozen=True)
class TreeFigure:
    root: str
    branches: tuple[TreeBranch, ...]


@dataclass(frozen=True)
class GridFigure:
    """Boxes on the cells the author chose; the size follows from the outermost cells."""
    cols: int
    rows: int
    nodes: tuple[GridNode, ...]
    regions: tuple[GridRegion, ...]
    edges: tuple[FlowEdge, ...]
    markers: tuple[GridMarker, ...] = ()


@dataclass(frozen=True)
class Amount:
    name: str
    value: Decimal


@dataclass(frozen=True)
class BarsFigure:
    unit: str
    items: tuple[Amount, ...]
    compare: tuple[int, int] | None             # the two that carry the conclusion, as (base, main)


@dataclass(frozen=True)
class Measure:
    name: str
    value: Decimal
    unit: str
    reference: Decimal
    kind: str                                   # target | previous: what the reference is
    better: str                                 # up | down


@dataclass(frozen=True)
class KpiFigure:
    items: tuple[Measure, ...]


@dataclass(frozen=True)
class SlopeItem:
    name: str
    before: Decimal
    after: Decimal


@dataclass(frozen=True)
class SlopeFigure:
    before_name: str
    after_name: str
    unit: str
    items: tuple[SlopeItem, ...]
    highlight: int | None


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
    body: (FlowFigure | EvidenceFigure | EnumerationFigure | MatrixFigure | ChevronFigure | TreeFigure | GridFigure
           | BarsFigure | KpiFigure | SlopeFigure)
    sources: tuple[str, ...] = ()
    details: tuple[Detail, ...] = ()
