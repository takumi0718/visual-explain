"""Contract of the ``figure`` and ``points`` sections: shape, limits and references.

Every message says what to change. Nothing is cut, shrunk or guessed here.
"""
from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal

from ..diagnostics import DUPLICATE_SEMANTIC_ID, FIGURE_CONTRACT_VIOLATION, DiagnosticCollector
from ..numeric import is_numeric
from .flow import too_many_columns
from .forms import read_chevron, read_grid, read_matrix, read_tree
from .measures import read_bars, read_kpi, read_pyramid, read_slope, read_stairs, read_waterfall
from .model import (
    FORMS, Case, Detail, EnumerationFigure, EnumItem, Evidence, EvidenceFigure, FigureSection, FlowEdge, FlowFigure, FlowNode,
    Graph,
)
from .reader import MAX_AXIS, MAX_CLAIM, MAX_NAME, MAX_NOTE, MAX_SOURCE, MAX_UNIT, SHORTEN, Reader

MAX_ITEMS = 6
MAX_EVIDENCE = 4
MAX_FLOW_NODES = 12
MAX_DETAILS = 2
MAX_GRAPH_NAME = 6
MIN_CASES, MAX_CASES = 2, 4
MAX_CASE_NAME, MAX_OUTCOME = 16, 60
MIN_WAY, MAX_WAY = 2, 24
MIN_REASON, MAX_REASON = 10, 80

_COMMON_KEYS = {"kind", "id", "claim", "certainty", "sources", "details"}
_HEADING_RE = re.compile(r"<\s*h[12]\b", re.IGNORECASE)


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


def _cases(raw: object, read: Reader, known: set[str], edges: list[FlowEdge]) -> tuple[Case, ...]:
    """Every case the author wrote; its way has to follow lines that exist."""
    items = read.objects(raw, "cases")
    if isinstance(raw, list) and not MIN_CASES <= len(items) <= MAX_CASES:
        read.fail(f"場合は{MIN_CASES}〜{MAX_CASES}件です（{len(items)}件）。読み手が知りたい違いだけに絞ってください")
    lines = {(edge.source, edge.target) for edge in edges}
    cases: list[Case] = []
    for number, item in enumerate(items, start=1):
        read.keys(item, {"name", "way", "outcome"}, f"場合{number}")
        name = read.short_sentence(item, "name", f"場合{number}の", MAX_CASE_NAME)
        outcome = read.short_sentence(item, "outcome", f"場合{number}の", MAX_OUTCOME)
        way = item.get("way")
        if not isinstance(way, list) or not MIN_WAY <= len(way) <= MAX_WAY or any(not isinstance(box, str) for box in way):
            read.fail(f"場合「{name}」の way は、通る箱の id を{MIN_WAY}〜{MAX_WAY}個、順に並べた配列です")
            continue
        missing = [box for box in dict.fromkeys(way) if box not in known]
        for box in missing:
            read.fail(f"場合「{name}」の way の箱 '{box}' がありません")
        if not missing:
            for a, b in dict.fromkeys(zip(way, way[1:])):
                if (a, b) not in lines:
                    read.fail(f"場合「{name}」の way で、'{a}' から '{b}' へ進む線がありません。edges に線を足すか、way を直してください")
        for other in cases:
            if name and name == other.name:
                read.fail(f"場合「{name}」が重複しています")
            elif tuple(way) == other.way:
                read.fail(f"場合「{other.name}」と「{name}」は同じ道です。違いが出るように書き分けるか、1つにしてください")
        cases.append(Case(name, tuple(way), outcome))
    return tuple(cases)


def _flow(raw: dict, read: Reader) -> FlowFigure:
    read.keys(raw, {"laneAxis", "lanes", "nodes", "edges", "cases", "casesReason"}, "flow")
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
        if re.search(r"\s", node_id):
            read.fail(f"箱の id に空白は使えません: '{node_id}'")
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
    cases = _cases(raw["cases"], read, known, edges) if "cases" in raw else ()
    reason = raw.get("casesReason", "")
    if "casesReason" in raw and not (isinstance(reason, str) and MIN_REASON <= len(reason.strip()) <= MAX_REASON):
        read.fail(f"casesReason は{MIN_REASON}〜{MAX_REASON}字で、場合に分けない理由を書いてください")
        reason = ""
    figure = FlowFigure(axis.strip(), tuple(lanes), tuple(nodes), tuple(edges), cases, reason.strip())
    if "cases" in raw:
        if "casesReason" in raw:
            read.fail("cases と casesReason は、どちらか一方だけ書いてください")
        sources = [edge.source for edge in edges]
        if edges and not figure.parts_ways and len(set(sources)) == len(sources):
            read.fail("一本道の流れには cases を書けません。cases を外してください")
    return figure


def _graph(raw: object, read: Reader, where: str) -> Graph | None:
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
        low, high = read.number(raw.get("low"), f"{where} low"), read.number(raw.get("high"), f"{where} high")
        if low is not None and high is not None and low > high:
            read.fail(f"{where} 数値は low が high 以下である必要があります（{low} > {high}）")
        return None if low is None or high is None else Graph(kind, unit.strip(), (), (low, high))
    if kind == "change":
        names = tuple(read.text(raw, key, where, MAX_GRAPH_NAME) for key in ("from", "to"))
        percent = read.number(raw.get("percent"), f"{where} percent", low=-100)
        return None if percent is None else Graph(kind, unit, names, (Decimal(100), Decimal(100) + percent))
    names, values = [], []
    for key in ("from", "to"):
        end = raw.get(key)
        if not isinstance(end, dict):
            read.fail(f"{where} {key} は name と value を持つオブジェクトです")
            return None
        read.keys(end, {"name", "value"}, f"graph.{key}")
        names.append(read.text(end, "name", f"{where} {key}", MAX_GRAPH_NAME))
        values.append(read.number(end.get("value"), f"{where} {key}.value"))
    return None if None in values else Graph(kind, unit.strip(), tuple(names), tuple(values))


def _evidence_map(raw: dict, read: Reader) -> EvidenceFigure:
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


def _items(raw: object, read: Reader, *, attention: bool) -> EnumerationFigure:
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


def _enumeration(raw: dict, read: Reader) -> EnumerationFigure:
    read.keys(raw, {"items"}, "enumeration")
    return _items(raw.get("items"), read, attention=True)


_BODIES = {"flow": _flow, "evidence-map": _evidence_map, "enumeration": _enumeration, "matrix": read_matrix,
           "chevron": read_chevron, "logic-tree": read_tree, "grid-diagram": read_grid, "bars": read_bars, "kpi": read_kpi, "slope": read_slope, "waterfall": read_waterfall, "stairs": read_stairs, "pyramid": read_pyramid}


def _details(raw: object, read: Reader) -> tuple[Detail, ...]:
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


def _section(raw: dict, form: str, read: Reader, seen_ids: set[str], before: int, read_body) -> FigureSection | None:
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
    read, before = Reader(path, col), len(col.diagnostics)
    form = raw.get("form")
    if form not in FORMS:
        read.fail(f"figure の form は {' / '.join(FORMS)} のどれかです")
        return None
    read.keys(raw, _COMMON_KEYS | {"form", form}, "figure")
    body = raw.get(form)
    if not isinstance(body, dict):
        read.fail(f"form が {form} の figure は、中身は '{form}' キーに書いてください")
        return None

    return _section(raw, form, read, seen_ids, before, lambda: _BODIES[form](body, read))


def validate_points_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]) -> FigureSection | None:
    read, before = Reader(path, col), len(col.diagnostics)
    read.keys(raw, _COMMON_KEYS | {"items"}, "points")
    return _section(raw, "enumeration", read, seen_ids, before,
                    lambda: _items(raw.get("items"), read, attention=False))
