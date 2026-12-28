"""Contract of the ``figure`` and ``points`` sections: shape, limits and references.

Every message says what to change. Nothing is cut, shrunk or guessed here.
"""
from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal

from ..diagnostics import DUPLICATE_SEMANTIC_ID, FIGURE_CONTRACT_VIOLATION, DiagnosticCollector
from ..numeric import is_numeric, to_decimal
from .flow import too_many_columns
from .model import (
    FORMS, Detail, EnumerationFigure, EnumItem, Evidence, EvidenceFigure, FigureSection, FlowEdge, FlowFigure, FlowNode,
    Graph,
)

CERTAINTIES = ("confirmed", "inferred", "unverified")
MAX_CLAIM = 40
MAX_NAME = 12
MAX_NOTE = 30
MAX_ITEMS = 6
MAX_EVIDENCE = 4
MAX_FLOW_NODES = 12
MAX_DETAILS = 2
MAX_AXIS = 8
MAX_UNIT = 6
MAX_GRAPH_NAME = 6
MAX_SOURCE = 24
SHORTEN = "短くする、details へ移す、図を分ける のどれかで直してください"

_COMMON_KEYS = {"kind", "id", "claim", "certainty", "sources", "details"}
_HEADING_RE = re.compile(r"<\s*h[12]\b", re.IGNORECASE)
_SENTENCE_END = "。！？!?"


class _Reader:
    """Reads one section and reports every violation under its path."""

    def __init__(self, path: str, col: DiagnosticCollector) -> None:
        self.path = path
        self.col = col

    def fail(self, message: str) -> None:
        self.col.add(FIGURE_CONTRACT_VIOLATION, message, self.path)

    def keys(self, raw: dict, allowed: set[str], where: str) -> None:
        for key in raw:
            if key not in allowed:
                self.fail(f"{where} に不正なフィールド '{key}'")

    def text(self, raw: dict, key: str, where: str, limit: int | None = None, *, required: bool = True,
             quoted: bool = False) -> str:
        value = raw.get(key)
        name = f"{where} {key}".strip()
        if value is None and not required:
            return ""
        if not isinstance(value, str) or not value.strip():
            self.fail(f"{name} は空にできません")
            return ""
        value = value.strip()
        if limit is not None and len(value) > limit:
            name = f"{name} の「{value}」" if quoted else name
            self.fail(f"{name} は{limit}字以内です（{len(value)}字）。{SHORTEN}")
        return value

    def sentence(self, raw: dict, key: str, where: str) -> str:
        value = self.text(raw, key, where, MAX_NOTE)
        if any(ch in _SENTENCE_END for ch in value[:-1]):
            self.fail(f"{where} {key} は1文で書いてください"
                      f"（途中の「。」をやめて「、」でつなぐか、後ろの文を details へ移す）: 「{value}」")
        return value

    def certainty(self, raw: dict, where: str = "") -> str:
        value = raw.get("certainty")
        if value not in CERTAINTIES:
            self.fail(f"{where} certainty は confirmed / inferred / unverified のどれかが必要です".strip())
            return ""
        return value

    def objects(self, raw: object, where: str) -> list[dict]:
        if not isinstance(raw, list):
            self.fail(f"{where} は配列である必要があります")
            return []
        if any(not isinstance(item, dict) for item in raw):
            self.fail(f"{where} の各要素はオブジェクトである必要があります")
            return []
        return raw


def _forward_cycle(nodes: list[str], edges: list[FlowEdge]) -> list[str] | None:
    """The first cycle made of next/branch lines only, as the ids along it."""
    following: dict[str, list[str]] = {node: [] for node in nodes}
    for edge in edges:
        if edge.kind != "back" and edge.source in following and edge.target in following:
            following[edge.source].append(edge.target)
    done: set[str] = set()

    def visit(node: str, trail: list[str]) -> list[str] | None:
        if node in trail:
            return trail[trail.index(node):] + [node]
        if node in done:
            return None
        for target in following[node]:
            found = visit(target, trail + [node])
            if found:
                return found
        done.add(node)
        return None

    for node in nodes:
        found = visit(node, [])
        if found:
            return found
    return None


def _columns_without_cycles(nodes: list[FlowNode], edges: list[FlowEdge]) -> str | None:
    """What the layout would say about the columns once every closing line goes back."""
    known = {node.id for node in nodes}
    edges = [edge for edge in edges if edge.source in known and edge.target in known]
    while cycle := _forward_cycle([node.id for node in nodes], edges):
        edges = [replace(edge, kind="back") if (edge.source, edge.target) == (cycle[-2], cycle[-1]) else edge
                 for edge in edges]
    return too_many_columns(FlowFigure("", (), tuple(nodes), tuple(edges)))


def _flow(raw: dict, read: _Reader) -> FlowFigure:
    read.keys(raw, {"laneAxis", "lanes", "nodes", "edges"}, "flow")
    axis = raw.get("laneAxis")
    if not isinstance(axis, str) or not 1 <= len(axis.strip()) <= MAX_AXIS:
        read.fail(f"laneAxis は1〜{MAX_AXIS}字で、段が何を表すかを書いてください（例: 誰がやるか）")
        axis = ""
    lanes_raw = raw.get("lanes")
    lanes: list[str] = []
    if not isinstance(lanes_raw, list) or not lanes_raw:
        read.fail("lanes は段の名前の配列です（1つ以上）")
        lanes_raw = []
    for lane in lanes_raw:
        name = read.text({"lanes": lane}, "lanes", "", MAX_NAME, quoted=True)
        if name in lanes:
            read.fail(f"lanes の '{name}' が重複しています")
        elif name:
            lanes.append(name)

    nodes_raw = read.objects(raw.get("nodes", []), "nodes")
    edges_raw = read.objects(raw.get("edges", []), "edges")
    if len(nodes_raw) < 2 or not edges_raw:
        read.fail("flow には箱が2つ以上、線が1本以上必要です")
    if len(nodes_raw) > MAX_FLOW_NODES:
        read.fail(f"flow の箱は{MAX_FLOW_NODES}個まで（{len(nodes_raw)}個）。{SHORTEN}")
    nodes: list[FlowNode] = []
    known: set[str] = set()
    for item in nodes_raw:
        read.keys(item, {"id", "name", "lane"}, "nodes")
        node_id = read.text(item, "id", "箱の")
        where = f"箱 '{node_id}' の"
        name, lane = read.text(item, "name", where, MAX_NAME), read.text(item, "lane", where)
        if lane and lane not in lanes:
            read.fail(f"箱 '{node_id}' の段 '{lane}' が lanes にありません")
        if node_id in known:
            read.fail(f"箱 '{node_id}' が重複しています")
            continue
        if node_id:
            known.add(node_id)
            nodes.append(FlowNode(node_id, name, lane))
    used_lanes = {node.lane for node in nodes}
    for lane in lanes:
        if nodes and lane not in used_lanes:
            read.fail(f"段 '{lane}' に箱がありません。lanes から外すか、箱を置いてください")

    edges: list[FlowEdge] = []
    for item in edges_raw:
        read.keys(item, {"from", "to", "kind", "label"}, "edges")
        source, target = read.text(item, "from", "線の"), read.text(item, "to", "線の")
        edge_id = f"{source}→{target}"
        where = f"線 '{edge_id}' の"
        kind = item.get("kind", "next")
        if kind not in ("next", "branch", "back"):
            read.fail(f"{where} kind は next / branch / back のどれかです")
            continue
        label = read.text(item, "label", where, MAX_NAME, required=False)
        if kind == "back" and "label" not in item:
            read.fail(f"戻る線には条件のラベルが必要です: '{edge_id}'")
        for end in (source, target):
            if end and end not in known:
                read.fail(f"線 '{edge_id}' の端の箱 '{end}' がありません")
        if source and source == target:
            read.fail(f"同じ箱に戻る線は書けません: '{edge_id}'")
        elif any(edge.id == edge_id for edge in edges):
            read.fail(f"同じ線が2回書かれています: '{edge_id}'")
        else:
            edges.append(FlowEdge(edge_id, source, target, kind, label))
    if edges:
        joined = {end for edge in edges for end in (edge.source, edge.target)}
        for node in nodes:
            if node.id not in joined:
                read.fail(f"箱 '{node.id}' がどの線にもつながっていません")
    cycle = _forward_cycle([node.id for node in nodes], edges)
    if cycle:
        read.fail(f"「進む」線だけで循環しています: {' → '.join(cycle)}。"
                  f"線 '{cycle[-2]}→{cycle[-1]}' の kind を back にして、label に戻る条件を書いてください")
        crowded = _columns_without_cycles(nodes, edges)
        if crowded:
            read.fail(f"戻る線を直しても、{crowded}")
    return FlowFigure(axis.strip(), tuple(lanes), tuple(nodes), tuple(edges))


def _number(raw: object, read: _Reader, where: str, low: int = 0) -> Decimal | None:
    if not is_numeric(raw) or not to_decimal(raw).is_finite() or to_decimal(raw) < low:
        read.fail(f"{where} は{low}以上の数値である必要があります")
        return None
    return to_decimal(raw)


def _graph(raw: object, read: _Reader, where: str) -> Graph | None:
    if not isinstance(raw, dict) or raw.get("kind") not in ("compare", "change", "range"):
        read.fail(f"{where} graph.kind は compare / change / range のどれかです")
        return None
    kind = raw["kind"]
    where = f"{where} graph の"
    allowed = {"compare": {"kind", "from", "to", "unit"}, "change": {"kind", "percent", "from", "to"},
               "range": {"kind", "low", "high", "unit"}}[kind]
    read.keys(raw, allowed, "graph")
    unit = "%"
    if kind != "change":
        unit = raw.get("unit") if isinstance(raw.get("unit"), str) else ""
        if not 1 <= len(unit.strip()) <= MAX_UNIT:
            read.fail(f"{where} unit は1〜{MAX_UNIT}字で書いてください")
    if kind == "range":
        low, high = _number(raw.get("low"), read, f"{where} low"), _number(raw.get("high"), read, f"{where} high")
        if low is not None and high is not None and low > high:
            read.fail(f"{where} 数値は low が high 以下である必要があります（{low} > {high}）")
        return None if low is None or high is None else Graph(kind, unit.strip(), (), (low, high))
    if kind == "change":
        names = tuple(read.text(raw, key, where, MAX_GRAPH_NAME) for key in ("from", "to"))
        percent = _number(raw.get("percent"), read, f"{where} percent", low=-100)
        return None if percent is None else Graph(kind, unit, names, (Decimal(100), Decimal(100) + percent))
    names, values = [], []
    for key in ("from", "to"):
        end = raw.get(key)
        if not isinstance(end, dict):
            read.fail(f"{where} {key} は name と value を持つオブジェクトです")
            return None
        read.keys(end, {"name", "value"}, f"graph.{key}")
        names.append(read.text(end, "name", f"{where} {key}", MAX_GRAPH_NAME))
        values.append(_number(end.get("value"), read, f"{where} {key}.value"))
    return None if None in values else Graph(kind, unit.strip(), tuple(names), tuple(values))


def _evidence_map(raw: dict, read: _Reader) -> EvidenceFigure:
    read.keys(raw, {"conclusion", "evidence"}, "evidence-map")
    conclusion = read.text(raw, "conclusion", "", MAX_NAME)
    items = read.objects(raw.get("evidence"), "evidence")
    if not 1 <= len(items) <= MAX_EVIDENCE:
        read.fail(f"根拠は1〜{MAX_EVIDENCE}件です（{len(items)}件）。{SHORTEN}")
    evidence = []
    for number, item in enumerate(items, start=1):
        where = f"根拠{number}の"
        read.keys(item, {"supports", "note", "certainty", "source", "graph"}, f"根拠{number}")
        evidence.append(Evidence(
            id=f"evidence-{number}", supports=read.text(item, "supports", where, MAX_NAME),
            note=read.sentence(item, "note", where), certainty=read.certainty(item, where),
            source=read.text(item, "source", where, MAX_SOURCE),
            graph=_graph(item["graph"], read, where) if "graph" in item else None))
    return EvidenceFigure(conclusion, tuple(evidence))


def _items(raw: object, read: _Reader, *, attention: bool) -> EnumerationFigure:
    items_raw = read.objects(raw, "items")
    if not 2 <= len(items_raw) <= MAX_ITEMS:
        read.fail(f"項目は2〜{MAX_ITEMS}件です（{len(items_raw)}件）。{SHORTEN}")
    items = []
    for number, item in enumerate(items_raw, start=1):
        where = f"項目{number}の"
        read.keys(item, {"name", "note", "value", "unit"} | ({"attention"} if attention else set()), f"項目{number}")
        value = item.get("value")
        if is_numeric(value):
            value = str(value)
        value = read.text({"value": value}, "value", where, required="value" in item)
        unit = read.text(item, "unit", where, MAX_UNIT, required=False)
        if unit and "value" not in item:
            read.fail(f"{where} unit は value と一緒に書いてください")
        flag = item.get("attention", False)
        if not isinstance(flag, bool):
            read.fail(f"{where} attention は true / false です")
        items.append(EnumItem(id=f"item-{number}", name=read.text(item, "name", where, MAX_NAME),
                              note=read.sentence(item, "note", where), value=value, unit=unit, attention=flag is True))
    return EnumerationFigure(tuple(items))


def _details(raw: object, read: _Reader) -> tuple[Detail, ...]:
    from ..checker import validate_content_markup
    from ..validation import scan_author_markup_bans

    items = read.objects(raw, "details")
    if len(items) > MAX_DETAILS:
        read.fail(f"details は{MAX_DETAILS}件までです（{len(items)}件）。図を分けてください")
    details = []
    for number, item in enumerate(items, start=1):
        where = f"details {number}件目の"
        read.keys(item, {"heading", "body"}, "details")
        heading, body = read.text(item, "heading", where, MAX_CLAIM), read.text(item, "body", where)
        if _HEADING_RE.search(body):
            read.fail(f"{where} body に見出し（h1 / h2）は置けません。節を分けてください")
        for _code, message in scan_author_markup_bans(body, section_label="details", forbid_reserved=True,
                                                      code=FIGURE_CONTRACT_VIOLATION):
            read.fail(message)
        for diagnostic in validate_content_markup(body, section_kind="narrative"):
            read.fail(diagnostic.message)
        details.append(Detail(heading, body))
    return tuple(details)


def _section(raw: dict, form: str, read: _Reader, seen_ids: set[str], before: int, read_body) -> FigureSection | None:
    section_id = read.text(raw, "id", "図の")
    if re.search(r"\s", section_id):
        read.fail(f"図の id に空白は使えません: '{section_id}'")
    claim = read.text(raw, "claim", "", MAX_CLAIM)
    certainty = read.certainty(raw)
    sources_raw = raw.get("sources", [])
    if not isinstance(sources_raw, list) or any(not isinstance(s, str) or not s.strip() for s in sources_raw):
        read.fail("sources は空でない文字列の配列です")
        sources_raw = []
    details = _details(raw.get("details", []), read)
    body = read_body()
    if section_id in seen_ids:
        read.col.add(DUPLICATE_SEMANTIC_ID, f"section id '{section_id}' が重複しています", read.path)
    if len(read.col.diagnostics) > before:
        return None
    seen_ids.add(section_id)
    return FigureSection(id=section_id, form=form, claim=claim, certainty=certainty, body=body,
                         sources=tuple(sources_raw), details=details)


def validate_figure_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]) -> FigureSection | None:
    read, before = _Reader(path, col), len(col.diagnostics)
    form = raw.get("form")
    if form not in FORMS:
        read.fail(f"figure の form は {' / '.join(FORMS)} のどれかです。ほかの形式は kind: \"canonical\" で書いてください")
        return None
    read.keys(raw, _COMMON_KEYS | {"form", form}, "figure")
    body = raw.get(form)
    if not isinstance(body, dict):
        read.fail(f"form が {form} の figure は、中身は '{form}' キーに書いてください")
        return None

    def read_body():
        if form == "flow":
            return _flow(body, read)
        if form == "evidence-map":
            return _evidence_map(body, read)
        read.keys(body, {"items"}, "enumeration")
        return _items(body.get("items"), read, attention=True)

    return _section(raw, form, read, seen_ids, before, read_body)


def validate_points_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]) -> FigureSection | None:
    read, before = _Reader(path, col), len(col.diagnostics)
    read.keys(raw, _COMMON_KEYS | {"items"}, "points")
    return _section(raw, "enumeration", read, seen_ids, before,
                    lambda: _items(raw.get("items"), read, attention=False))
