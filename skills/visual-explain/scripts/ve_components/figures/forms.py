"""Contracts of the forms added in phase 2: matrix, chevron, logic-tree."""
from __future__ import annotations

from .model import ChevronFigure, ChevronStep, MatrixCell, MatrixFigure, MatrixRow, TreeBranch, TreeFigure
from .reader import MAX_AXIS, MAX_NAME, SHORTEN, Reader

MIN_ROWS, MAX_ROWS = 2, 7
MIN_COLUMNS, MAX_COLUMNS = 2, 4
MAX_CELL_NOTE = 20
MIN_STEPS, MAX_STEPS = 2, 6
MIN_BRANCHES, MAX_BRANCHES = 2, 4
MAX_LEAVES = 2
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
