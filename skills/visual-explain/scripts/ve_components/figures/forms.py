"""Contracts of the forms added in phase 2: matrix, chevron."""
from __future__ import annotations

from .model import ChevronFigure, ChevronStep, MatrixCell, MatrixFigure, MatrixRow
from .reader import MAX_AXIS, MAX_NAME, SHORTEN, Reader

MIN_ROWS, MAX_ROWS = 2, 7
MIN_COLUMNS, MAX_COLUMNS = 2, 4
MAX_CELL_NOTE = 20
MIN_STEPS, MAX_STEPS = 2, 6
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
