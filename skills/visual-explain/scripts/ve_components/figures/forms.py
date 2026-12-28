"""Contracts of the forms added in phase 2: matrix, chevron, logic-tree, grid-diagram."""
from __future__ import annotations

from ..grid_layout import node_cells, region_cells
from ..model import GridMarker, GridNode, GridRegion
from .model import (
    ChevronFigure, ChevronStep, FlowEdge, GridFigure, MatrixCell, MatrixFigure, MatrixRow, TreeBranch, TreeFigure,
)
from .reader import MAX_AXIS, MAX_NAME, SHORTEN, Reader

MIN_ROWS, MAX_ROWS = 2, 7
MIN_COLUMNS, MAX_COLUMNS = 2, 4
MAX_CELL_NOTE = 20
MIN_STEPS, MAX_STEPS = 2, 6
MIN_BRANCHES, MAX_BRANCHES = 2, 4
MAX_LEAVES = 2
MAX_GRID_COLS, MAX_GRID_ROWS = 6, 5
MIN_NODES, MAX_NODES = 2, 12
MAX_THUMB_SIDE, MAX_THUMB_NODES = 3, 9
MAX_EDGES = 16
MAX_REGIONS = 4
MAX_MARKERS = 5
TONES = ("base", "primary", "warning")
MARKS = ("yes", "partial", "no")
LEVELS = (1, 2, 3)


def _cell(raw: object, read: Reader, where: str) -> MatrixCell:
    if isinstance(raw, str):
        return MatrixCell(read.sentence({where: raw}, where, ""))
    if isinstance(raw, list):
        read.fail(f"{where} が配列です。1つの文（30字以内）にまとめ、残りは details へ移すか、図を分けてください")
        return MatrixCell("")
    if not isinstance(raw, dict):
        read.fail(f"{where} は、文か、mark か level と text を持つオブジェクトです")
        return MatrixCell("")
    read.keys(raw, {"mark", "level", "text", "note"}, where)
    mark, level = raw.get("mark", ""), raw.get("level", 0)
    if ("mark" in raw) == ("level" in raw):
        read.fail(f"{where} には mark か level のどちらか1つを書いてください。文だけなら、文字列で書けます")
    elif "mark" in raw and mark not in MARKS:
        read.fail(f"{where} の mark は {' / '.join(MARKS)} のどれかです")
    elif "level" in raw and (isinstance(level, bool) or level not in LEVELS):
        read.fail(f"{where} の level は 1 / 2 / 3 のどれかです（1が小さい）")
    return MatrixCell(read.text(raw, "text", f"{where}の", MAX_NAME),
                      read.text(raw, "note", f"{where}の", MAX_CELL_NOTE, required=False), mark, level)


def _names(raw: list, read: Reader, kind: str, key: str) -> list[str]:
    names: list[str] = []
    for value in raw:
        name = read.text({key: value}, key, "", MAX_NAME, quoted=True)
        if name and name in names:
            read.fail(f"{kind} '{name}' が重複しています")
        names.append(name)
    return names


def _highlight(raw: dict, read: Reader, names: dict[str, list[str]]) -> tuple[str, int] | None:
    value = raw.get("highlight")
    if value is None:
        read.fail('結論に当たる行か列を highlight に書いてください。どれも同じ重さなら "none" と書いてください')
    elif value != "none":
        if not isinstance(value, dict) or len(value) != 1 or not set(value) <= set(names):
            read.fail('highlight は {"column": 列の名前} / {"row": 行の名前} / "none" のどれかです')
            return None
        (kind, name), = value.items()
        name = name.strip() if isinstance(name, str) else name
        if name in names[kind]:
            return kind, names[kind].index(name)
        read.fail(f"highlight の{'列' if kind == 'column' else '行'} '{name}' が {kind}s にありません")
    return None


def read_matrix(raw: dict, read: Reader) -> MatrixFigure:
    read.keys(raw, {"rowAxis", "columns", "rows", "highlight"}, "matrix")
    axis = raw.get("rowAxis")
    if not isinstance(axis, str) or not 1 <= len(axis.strip()) <= MAX_AXIS:
        read.fail(f"rowAxis は1〜{MAX_AXIS}字で、行が何を表すかを書いてください（例: 操作）")
        axis = ""
    columns_raw = raw.get("columns")
    if not isinstance(columns_raw, list):
        read.fail("columns は列の名前の配列です")
        columns_raw = []
    elif len(columns_raw) == 1:
        read.fail('列が1つなら表は要りません。kind: "points" で、行の名前を name、セルの文を note に書いてください')
    elif not MIN_COLUMNS <= len(columns_raw) <= MAX_COLUMNS:
        read.fail(f"列は{MIN_COLUMNS}〜{MAX_COLUMNS}つです（{len(columns_raw)}つ）。{SHORTEN}")
    columns = _names(columns_raw, read, "列", "columns")
    rows_raw = read.objects(raw.get("rows"), "rows")
    if not MIN_ROWS <= len(rows_raw) <= MAX_ROWS:
        read.fail(f"行は{MIN_ROWS}〜{MAX_ROWS}件です（{len(rows_raw)}件）。{SHORTEN}")
    names = _names([row.get("name") for row in rows_raw], read, "行", "rows の name")
    rows = []
    for name, row in zip(names, rows_raw):
        read.keys(row, {"name", "cells"}, f"行 '{name}'")
        cells = row.get("cells")
        if not isinstance(cells, list):
            read.fail(f"行 '{name}' の cells は、列と同じ数のセルの配列です")
            continue
        if len(cells) != len(columns):
            read.fail(f"行 '{name}' のセルが{len(cells)}個です（列は{len(columns)}つ）")
        rows.append(MatrixRow(name, tuple(_cell(cell, read, f"行 '{name}' のセル{number}")
                                          for number, cell in enumerate(cells, start=1))))
    return MatrixFigure(axis.strip(), tuple(columns), tuple(rows), _highlight(raw, read, {"column": columns, "row": names}))


def read_chevron(raw: dict, read: Reader) -> ChevronFigure:
    read.keys(raw, {"steps", "loop"}, "chevron")
    steps_raw = read.objects(raw.get("steps"), "steps")
    if not MIN_STEPS <= len(steps_raw) <= MAX_STEPS:
        read.fail(f"段は{MIN_STEPS}〜{MAX_STEPS}つです（{len(steps_raw)}つ）。{SHORTEN}")
    steps = []
    for number, step in enumerate(steps_raw, start=1):
        where = f"段{number}の"
        read.keys(step, {"name", "note", "handsOver"}, f"段{number}")
        if number == len(steps_raw) and "handsOver" in step:
            read.fail("最後の段には次がないので、handsOver は書けません")
        steps.append(ChevronStep(f"step-{number}", read.text(step, "name", where, MAX_NAME), read.sentence(step, "note", where),
                                 read.text(step, "handsOver", where, MAX_NAME, required="handsOver" in step)))
    loop = raw.get("loop", "")
    if "loop" in raw and (not isinstance(loop, str) or not loop.strip()):
        read.fail(f"loop には、最後の段から最初の段へ戻る条件を書いてください（{MAX_NAME}字以内。戻らないなら loop を消す）")
        loop = ""
    return ChevronFigure(tuple(steps), read.text(raw, "loop", "", MAX_NAME) if loop else "")


def _leaves(raw: object, read: Reader, where: str) -> tuple[str, ...]:
    if not isinstance(raw, list):
        read.fail(f"{where} の leaves は、文の配列です（1〜{MAX_LEAVES}件）")
        return ()
    if not 1 <= len(raw) <= MAX_LEAVES:
        read.fail(f"{where} の leaves は1〜{MAX_LEAVES}件です（{len(raw)}件）。{SHORTEN}")
    if any(not isinstance(leaf, str) for leaf in raw):
        read.fail(f"{where} の葉は1つの文です。その下に枝は作れません。下の階層は別の図に分けてください")
        return ()
    return tuple(read.sentence({"葉": leaf}, "葉", f"{where} の") for leaf in raw)


def read_tree(raw: dict, read: Reader) -> TreeFigure:
    read.keys(raw, {"root", "branches"}, "logic-tree")
    root = read.text(raw, "root", "", MAX_NAME)
    branches_raw = read.objects(raw.get("branches"), "branches")
    if not MIN_BRANCHES <= len(branches_raw) <= MAX_BRANCHES:
        read.fail(f"枝は{MIN_BRANCHES}〜{MAX_BRANCHES}本です（{len(branches_raw)}本）。{SHORTEN}")
    names = _names([branch.get("name") for branch in branches_raw], read, "枝", "branches の name")
    branches = []
    for number, (name, branch) in enumerate(zip(names, branches_raw), start=1):
        where = f"枝 '{name}'"
        read.keys(branch, {"name", "leaves", "key"}, where)
        branches.append(TreeBranch(f"branch-{number}", name, _leaves(branch.get("leaves"), read, where),
                                   read.text(branch, "key", f"{where} の", MAX_NAME, required="key" in branch)))
    keyed = [branch.name for branch in branches if branch.key]
    if len(keyed) > 1:
        read.fail(f"強調できる枝は1つだけです（{' と '.join(repr(name) for name in keyed)}）。key を1つだけ残してください")
    return TreeFigure(root, tuple(branches))


def _pair(raw: object) -> tuple[int, int] | None:
    if (isinstance(raw, list) and len(raw) == 2
            and all(isinstance(n, int) and not isinstance(n, bool) and n >= 1 for n in raw)):
        return raw[0], raw[1]
    return None


def _place(raw: dict, key: str, read: Reader, where: str) -> tuple[int, int]:
    pair = _pair(raw.get(key))
    if pair is None:
        read.fail(f"{where} の {key} は [列, 行] です（1から数える整数2つ）")
    return pair or (1, 1)


def _grid_nodes(raw: object, read: Reader) -> list[GridNode]:
    nodes: list[GridNode] = []
    for item in read.objects(raw, "nodes"):
        node_id = read.text(item, "id", "箱の")
        where = f"箱 '{node_id}'"
        if "label" in item and "name" not in item:
            read.fail(f"{where} は label ではなく name に名前を書いてください")
            continue
        read.keys(item, {"id", "name", "cell", "span", "tone"}, where)
        name = read.text(item, "name", f"{where} の", MAX_NAME)
        col, row = _place(item, "cell", read, where)
        span = _pair(item.get("span", [1, 1]))
        if span is None:
            read.fail(f"{where} の span は [幅, 高さ] です（1以上の整数2つ）")
        tone = item.get("tone", "base")
        if tone not in TONES:
            read.fail(f"{where} の tone は {' / '.join(TONES)} のどれかです")
        if node_id and any(node.id == node_id for node in nodes):
            read.fail(f"{where} が重複しています")
        elif node_id:
            nodes.append(GridNode(node_id, name, col, row, *(span or (1, 1)), tone))
    return nodes


def _grid_regions(raw: object, read: Reader) -> list[GridRegion]:
    items = read.objects(raw, "regions")
    if len(items) > MAX_REGIONS:
        read.fail(f"囲みは{MAX_REGIONS}つまでです（{len(items)}つ）。{SHORTEN}")
    names = _names([item.get("name") for item in items], read, "囲み", "regions の name")
    regions = []
    for number, (name, item) in enumerate(zip(names, items), start=1):
        where = f"囲み '{name}'"
        read.keys(item, {"name", "from", "to"}, where)
        (c0, r0), (c1, r1) = _place(item, "from", read, where), _place(item, "to", read, where)
        if c0 > c1 or r0 > r1:
            read.fail(f"{where} の from は to の左上に書いてください")
            continue
        regions.append(GridRegion(f"region-{number}", name, c0, r0, c1, r1))
    return regions


def _grid_edges(raw: object, read: Reader, known: set[str]) -> list[FlowEdge]:
    items = read.objects(raw, "edges")
    if len(items) > MAX_EDGES:
        read.fail(f"線は{MAX_EDGES}本までです（{len(items)}本）。{SHORTEN}")
    edges: dict[tuple[str, str], FlowEdge] = {}
    for item in items:
        read.keys(item, {"from", "to", "kind", "label"}, "edges")
        source, target = read.text(item, "from", "線の"), read.text(item, "to", "線の")
        edge_id, kind = f"{source}→{target}", item.get("kind", "next")
        where = f"線 '{edge_id}' の"
        if kind not in ("next", "back"):
            read.fail(f"{where} kind は next / back のどれかです")
            continue
        label = read.text(item, "label", where, MAX_NAME, required=False)
        if kind == "back" and "label" not in item:
            read.fail(f"戻る線には条件のラベルが必要です: '{edge_id}'")
        for end in (source, target):
            if end and end not in known:
                read.fail(f"線 '{edge_id}' の端の箱 '{end}' がありません")
        opposite = edges.get((target, source))
        if source and source == target:
            read.fail(f"同じ箱に戻る線は書けません: '{edge_id}'")
        elif (source, target) in edges:
            read.fail(f"同じ線が2回書かれています: '{edge_id}'")
        elif opposite is not None and (kind == "back") == (opposite.kind == "back"):
            read.fail(f"'{target}' と '{source}' の間に逆向きの線があります。戻る線なら kind を back にして、label に条件を書いてください")
        else:
            edges[source, target] = FlowEdge(edge_id, source, target, kind, label)
    return list(edges.values())


def _grid_markers(raw: object, read: Reader, known: set[str]) -> list[GridMarker]:
    markers: list[GridMarker] = []
    for item in read.objects(raw, "markers"):
        read.keys(item, {"n", "target"}, "markers")
        n, target = item.get("n"), read.text(item, "target", "番号の")
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_MARKERS:
            read.fail(f"markers の n は1〜{MAX_MARKERS}の整数です")
            continue
        if target and target not in known:
            read.fail(f"番号 {n} の箱 '{target}' がありません")
        if any(marker.n == n for marker in markers):
            read.fail(f"番号 {n} が重複しています")
        if target and any(marker.target == target for marker in markers):
            read.fail(f"箱 '{target}' に番号が2つあります")
        markers.append(GridMarker(n, target))
    return markers


def _grid_places(nodes: list[GridNode], regions: list[GridRegion], read: Reader) -> None:
    """Boxes share no cell, regions share no cell, and a box is inside a region or outside it."""
    for index, node in enumerate(nodes):
        for other in nodes[index + 1:]:
            if node_cells(node) & node_cells(other):
                read.fail(f"箱 '{node.id}' と '{other.id}' が同じマスにあります")
        for region in regions:
            shared = node_cells(node) & region_cells(region)
            if shared and shared != node_cells(node):
                read.fail(f"箱 '{node.id}' が囲み '{region.label}' の境をまたいでいます。箱か囲みの場所を変えてください")
    for index, region in enumerate(regions):
        for other in regions[index + 1:]:
            if region_cells(region) & region_cells(other):
                read.fail(f"囲み '{region.label}' と '{other.label}' が重なっています")


def read_grid(raw: dict, read: Reader, *, thumb: bool = False) -> GridFigure:
    """``thumb`` reads the small picture of an option: at most 3x3, one box is enough, no numbers."""
    if "grid" in raw:
        read.fail("grid は書けません。大きさは箱と囲みの位置から決まります")
    read.keys(raw, {"grid", "nodes", "edges", "regions"} | (set() if thumb else {"markers"}), "grid-diagram")
    nodes = _grid_nodes(raw.get("nodes"), read)
    low, high = (1, MAX_THUMB_NODES) if thumb else (MIN_NODES, MAX_NODES)
    count = len(raw["nodes"]) if isinstance(raw.get("nodes"), list) else 0
    if not low <= count <= high:
        read.fail(f"箱は{low}〜{high}個です（{count}個）。{SHORTEN}")
    known = {node.id for node in nodes}
    regions = _grid_regions(raw.get("regions", []), read)
    edges = _grid_edges(raw.get("edges", []), read, known)
    markers = [] if thumb else _grid_markers(raw.get("markers", []), read, known)
    cols = max([1, *(node.col + node.span_cols - 1 for node in nodes), *(region.to_col for region in regions)])
    rows = max([1, *(node.row + node.span_rows - 1 for node in nodes), *(region.to_row for region in regions)])
    max_cols, max_rows = (MAX_THUMB_SIDE, MAX_THUMB_SIDE) if thumb else (MAX_GRID_COLS, MAX_GRID_ROWS)
    if cols > max_cols or rows > max_rows:
        read.fail(f"格子は{max_cols}列×{max_rows}行までです（{cols}列×{rows}行）。箱を詰めるか、図を分けてください")
    else:
        _grid_places(nodes, regions, read)
    return GridFigure(cols, rows, tuple(nodes), tuple(regions), tuple(edges), tuple(markers))
