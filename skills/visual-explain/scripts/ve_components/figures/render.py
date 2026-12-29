"""Draw scenes as SVG and wrap them in the fixed figure section.

Every coordinate comes from the scene; colours and stroke styles live in the
one shared stylesheet, chosen by role, relation and certainty.
"""
from __future__ import annotations

import html
from typing import Callable, Iterable

from ..assembly import AssetRef, RenderedFigure, glue_certainty_chips, insert_link_domain_markers
from ..diagnostics import FIGURE_LAYOUT_VIOLATION, INVALID_CONTROLLED_ASSET, ContractError, Diagnostic
from ..grid_layout import node_cells, region_cells
from ..model import AskSection
from ..registry import Registry
from .amounts import change, gap, signed
from .checks import FIGURE_ASSET_OWNER, FIGURE_VERSION
from .bars import layout_bars
from .chevron import layout_chevron
from .enumeration import layout_enumeration
from .evidence import layout_evidence
from .flow import layout_flow
from .grid import grid_scene, layout_grid
from .kpi import layout_kpi, reference_text, verdict
from .matrix import layout_matrix
from .model import (
    BarsFigure, ChevronFigure, EnumerationFigure, EvidenceFigure, FigureSection, FlowEdge, FlowFigure, GridFigure, KpiFigure,
    MatrixCell, MatrixFigure, PyramidFigure, SlopeFigure, StairsFigure, TreeFigure, WaterfallFigure,
)
from .parts import CERTAINTY_WORDS, headline, number_text
from .scene import (
    ARROW, ARROW_HALF, ARROW_TIP, CAPTION_FONT, DISC_R, Bar, Box, Climb, Disc, Label, Line, Point, Scene, Trend,
    caption_baseline, first_baseline, line_height, still, text_area,
)
from .pyramid import layout_pyramid
from .slope import layout_slope
from .stairs import NOW, layout_stairs
from .tree import layout_tree
from .waterfall import caption, layout_waterfall

LAYOUTS: dict[str, Callable] = {
    "flow": layout_flow,
    "evidence-map": layout_evidence,
    "enumeration": layout_enumeration,
    "matrix": layout_matrix,
    "chevron": layout_chevron,
    "logic-tree": layout_tree,
    "grid-diagram": layout_grid,
    "bars": layout_bars,
    "kpi": layout_kpi,
    "slope": layout_slope,
    "waterfall": layout_waterfall,
    "stairs": layout_stairs,
    "pyramid": layout_pyramid,
}
# Boxes whose text starts at the left edge; a step in a flow is centred instead.
_TEXT_INSET = {"conclusion": 18, "support": 12, "item": 18, "attention": 18, "header": 20, "leaf": 8}
# Sentences in a box without an outline are not set bold.
_PLAIN = frozenset({"leaf"})
# How many stylesheets each form was released with. A released stylesheet never changes again.
_STYLE_COUNT = {"flow": 1, "evidence-map": 1, "enumeration": 1, "matrix": 2, "chevron": 2, "logic-tree": 2, "grid-diagram": 2}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _pairs(points) -> str:
    return " ".join(f"{x},{y}" for x, y in points)


def _step(part: Box | Line | Label | Bar | Disc | Trend | Climb) -> str:
    """When the part appears; the ground, which is always there, says nothing."""
    return f' data-ve-step="{part.step}"' if part.step else ""


def _text(text: str, x: int, y: int, anchor: str, font: int, role: str, bold: bool, tail: str = "", extra: str = "") -> str:
    weight = ' font-weight="700"' if bold else ""
    return (f'<text class="ve-fig-{role}" x="{x}" y="{y}" text-anchor="{anchor}" font-size="{font}"{weight}{extra}>'
            f"{_esc(text)}{tail}</text>")


def _rect(css: str, rect, extra: str = "") -> str:
    return (f'<rect class="{css}" x="{rect.x0}" y="{rect.y0}" width="{rect.width}" height="{rect.height}"{extra}></rect>')


def _outline(box: Box) -> str:
    if box.shape == "rect":
        return _rect("ve-fig-box", box.rect)
    r = box.rect
    if box.shape == "tier":
        sides = ((r.x0 + box.slant, r.y0), (r.x1 - box.slant, r.y0), (r.x1, r.y1), (r.x0, r.y1))
        return f'<polygon class="ve-fig-box" points="{_pairs(sides)}"></polygon>'
    corners = [(r.x0, r.y0), (r.x1 - ARROW_TIP, r.y0), (r.x1, r.cy), (r.x1 - ARROW_TIP, r.y1), (r.x0, r.y1)]
    if box.shape == "arrow":
        corners.append((r.x0 + ARROW_TIP, r.cy))
    return f'<polygon class="ve-fig-box" points="{_pairs(corners)}"></polygon>'


def _box(box: Box) -> str:
    inset = _TEXT_INSET.get(box.role)
    x, anchor = (text_area(box).cx, "middle") if inset is None else (box.rect.x0 + inset, "start")
    step, first = line_height(box.font), first_baseline(box)
    texts = "".join(_text(line, x, first + i * step, anchor, box.font, "name", box.role not in _PLAIN) for i, line in enumerate(box.lines))
    if box.caption:
        texts += _text(box.caption, x, caption_baseline(box), anchor, CAPTION_FONT, "name", True)
    return f'<g data-ve-box="{_esc(box.id)}" class="ve-fig-{box.role}"{_step(box)}>{_outline(box)}{texts}</g>'


def _arrowhead(tip: Point, before: Point, role: str = "arrow") -> tuple[Point, str]:
    """Where the line stops, and the triangle from there to the tip."""
    dx, dy = ((tip[i] > before[i]) - (tip[i] < before[i]) for i in (0, 1))
    base = (tip[0] - ARROW * dx, tip[1] - ARROW * dy)
    corners = ((base[0] - ARROW_HALF * dy, base[1] + ARROW_HALF * dx),
               (base[0] + ARROW_HALF * dy, base[1] - ARROW_HALF * dx))
    return base, f'<polygon class="ve-fig-{role}" points="{_pairs((tip, *corners))}"></polygon>'


def _line(line: Line) -> str:
    points, head = list(line.points), ""
    if line.arrow:
        points[-1], head = _arrowhead(points[-1], points[-2])
    drawn = f'<polyline class="ve-fig-line" points="{_pairs(points[max(line.stem - 1, 0):])}"></polyline>'
    if line.stem > 1:
        drawn = f'<polyline class="ve-fig-stem" points="{_pairs(points[:line.stem])}"></polyline>{drawn}'
    extra = f' data-ve-certainty="{line.certainty}"' if line.certainty else ""
    extra += ' data-ve-key="true"' if line.key else ""
    return (f'<g data-ve-line="{_esc(line.id)}" data-ve-from="{_esc(line.source)}" data-ve-to="{_esc(line.target)}"'
            f' data-ve-relation="{line.relation}"{extra}{_step(line)}>{drawn}{head}</g>')


def _label(label: Label) -> str:
    tail = f'<tspan font-size="{label.tail_font}">{_esc(label.tail)}</tspan>' if label.tail else ""
    return _text(label.text, label.x, label.y, label.anchor, label.font, label.role, label.bold, tail,
                 _step(label) + (f' data-ve-for="{_esc(label.line)}"' if label.line else ""))


def _disc(disc: Disc) -> str:
    number = _text(str(disc.n), disc.x, disc.y + 5, "middle", 13, "disc-number", True)
    return (f'<g data-ve-disc="{disc.n}"{_step(disc)}><circle class="ve-fig-disc" cx="{disc.x}" cy="{disc.y}" r="{DISC_R}"></circle>'
            f"{number}</g>")


def _trend(trend: Trend) -> str:
    dots = "".join(f'<circle class="ve-fig-dot" cx="{x}" cy="{y}" r="{trend.dot_r}"></circle>' for x, y in (trend.start, trend.end))
    key = ' data-ve-key="true"' if trend.key else ""
    return (f'<g data-ve-trend="true"{key}{_step(trend)}><polyline class="ve-fig-trend" points="{_pairs((trend.start, trend.end))}"></polyline>'
            f"{dots}</g>")


def _bar(bar: Bar) -> str:
    # Only a stroke can be dotted, so the thin joint between two bars is a line.
    if bar.role == "joint":
        r = bar.rect
        end = (r.x0, r.y1) if r.height > r.width else (r.x1, r.y0)
        return f'<polyline class="ve-fig-joint" points="{_pairs(((r.x0, r.y0), end))}"{_step(bar)}></polyline>'
    return _rect(f"ve-fig-bar-{bar.role}", bar.rect, _step(bar))


def _climb(climb: Climb) -> str:
    head = _arrowhead((climb.x, climb.tip), (climb.x, climb.foot), "tip")[1]
    key = ' data-ve-key="true"' if climb.key else ""
    return f'<g data-ve-climb="true"{key}{_step(climb)}>{_rect("ve-fig-bar-climb", climb.shaft)}{head}</g>'


def draw_svg(scene: Scene, id_base: str, name: str) -> str:
    """One scene as SVG; the narrow picture repeats the wide one, so it stays silent."""
    if scene.viewport == "thumb":               # the small picture of an option never moves
        scene = still(scene)
    access = 'aria-hidden="true"' if scene.viewport == "narrow" else f'role="img" aria-label="{_esc(name)}"'
    suffix = "svg" if scene.viewport == "thumb" else scene.viewport
    parts = [_rect("ve-fig-rule" if 1 in (band.width, band.height) else "ve-fig-band", band) for band in scene.bands]
    parts += [_rect(f"ve-fig-shade-{shade.role}", shade.rect) for shade in scene.shades]
    # The emphasised way lies over the stem it shares with the others.
    parts += [_line(line) for line in sorted(scene.lines, key=lambda line: line.key)]
    parts += [_box(box) for box in scene.boxes]
    parts += [_bar(bar) for bar in scene.bars]
    parts += [_trend(trend) for trend in sorted(scene.trends, key=lambda trend: trend.key)]
    parts += [_climb(climb) for climb in scene.climbs]
    parts += [_label(label) for label in scene.labels]
    parts += [_disc(disc) for disc in scene.discs]
    return (f'<svg class="ve-fig-{scene.viewport}" id="{_esc(id_base)}-{suffix}"'
            f' viewBox="0 0 {scene.width} {scene.height}" {access}>{"".join(parts)}</svg>')


def _flow_items(figure: FlowFigure) -> list[str]:
    return ([f"{node.name}（{figure.lane_axis}: {node.lane}）" for node in figure.nodes]
            + _edge_items(figure.edges, {node.id: node.name for node in figure.nodes}))


def _edge_items(edges: Iterable[FlowEdge], names: dict[str, str]) -> list[str]:
    items = []
    for edge in edges:
        source, target = names[edge.source], names[edge.target]
        label = f"（{edge.label}）" if edge.label else ""
        items.append(f"{source} から {target} へ戻る{label}" if edge.kind == "back" else f"{source} → {target}{label}")
    return items


def _evidence_items(figure: EvidenceFigure) -> list[str]:
    items = [f"結論: {figure.conclusion}"]
    for item in figure.evidence:
        number = ""
        if item.graph is not None:
            pairs = "、".join(f"{name} {number_text(value)}" for name, value in zip(item.graph.names, item.graph.values))
            number = f" {headline(item.graph)}{item.graph.unit}{f'（{pairs}）' if pairs else ''}。"
        items.append(f"根拠「{item.supports}」:{number} {item.note}（{CERTAINTY_WORDS[item.certainty]}・{item.source}）")
    return items


def _enumeration_items(figure: EnumerationFigure) -> list[str]:
    return [f"{item.name}{f' {item.value}{item.unit}' if item.value else ''}: {item.note}"
            f"{'（注意）' if item.attention else ''}" for item in figure.items]


_MARK_WORDS = {"yes": "可", "partial": "一部", "no": "不可"}
_LEVEL_WORDS = {1: "小", 2: "中", 3: "大"}


def _matrix_cell(cell: MatrixCell) -> str:
    sign = _MARK_WORDS.get(cell.mark) or _LEVEL_WORDS.get(cell.level)
    return f"{cell.text}（{'・'.join(part for part in (sign, cell.note) if part)}）" if sign else cell.text


def _matrix_items(figure: MatrixFigure) -> list[str]:
    conclusion = ""
    if figure.highlight:
        kind, at = figure.highlight
        name = figure.columns[at] if kind == "column" else figure.rows[at].name
        conclusion = f"（結論の{'列' if kind == 'column' else '行'}: {name}）"
    return [f"{figure.row_axis}ごとの比較{conclusion}"] + [
        f"{row.name} / {column}: {_matrix_cell(cell)}"
        for row in figure.rows for column, cell in zip(figure.columns, row.cells)]


def _chevron_items(figure: ChevronFigure) -> list[str]:
    items = [f"{number}. {step.name}: {step.note}{f'（次へ渡す: {step.hands_over}）' if step.hands_over else ''}"
             for number, step in enumerate(figure.steps, start=1)]
    if figure.loop:
        items.append(f"{figure.steps[-1].name} から {figure.steps[0].name} へ戻る（{figure.loop}）")
    return items


def _tree_items(figure: TreeFigure) -> list[str]:
    return [f"分ける元: {figure.root}"] + [
        f"{branch.name}{f'（{branch.key}）' if branch.key else ''}: {' / '.join(branch.leaves)}" for branch in figure.branches]


def _grid_items(figure: GridFigure) -> list[str]:
    items = []
    for node in figure.nodes:
        inside = [region.label for region in figure.regions if node_cells(node) <= region_cells(region)]
        items.append(f"{node.label}（{node.col}列目・{node.row}行目{f'、囲み: {inside[0]}' if inside else ''}）")
    return items + _edge_items(figure.edges, {node.id: node.label for node in figure.nodes})


def _bars_items(figure: BarsFigure) -> list[str]:
    items = [f"{item.name}: {number_text(item.value)}{figure.unit}" for item in figure.items]
    if figure.compare:
        base, main = (figure.items[at] for at in figure.compare)
        items.append(f"{base.name}と{main.name}の差: {gap(base.value, main.value, figure.unit).sentence}")
    return items


def _kpi_items(figure: KpiFigure) -> list[str]:
    return [f"{item.name}: {number_text(item.value)}{item.unit}（{reference_text(item)}）。{verdict(item)[0].lstrip('✓△▲▼ ')}"
            for item in figure.items]


def _slope_items(figure: SlopeFigure) -> list[str]:
    return [f"{item.name}{'（結論の項目）' if index == figure.highlight else ''}: "
            f"{figure.before_name} {number_text(item.before)}{figure.unit} → "
            f"{figure.after_name} {number_text(item.after)}{figure.unit}。{change(item.before, item.after, figure.unit)}"
            for index, item in enumerate(figure.items)]


def _waterfall_items(figure: WaterfallFigure) -> list[str]:
    items = [f"{figure.start.name}: {number_text(figure.start.value)}{figure.unit}"]
    for at, (step, total) in enumerate(zip(figure.steps, figure.totals[1:])):
        key = at == figure.key
        items.append(f"{step.name}{f'（{caption(figure)}）' if key else ''}: {signed(step.delta, figure.unit)}で "
                     f"{number_text(total)}{figure.unit}{f'。理由: {step.reason}' if key else ''}")
    return items + [f"{figure.end.name}: {number_text(figure.end.value)}{figure.unit}"]


def _stairs_items(figure: StairsFigure) -> list[str]:
    return [f"{number}段目 {step.name}{f'（{NOW}）' if number - 1 == figure.now else ''}"
            f"{f'。次の段へ上がる条件: {step.to_next}' if step.to_next else ''}"
            for number, step in enumerate(figure.steps, start=1)]


def _pyramid_items(figure: PyramidFigure) -> list[str]:
    return [f"並び: {figure.axis}"] + [f"上から{number}番目 {tier.name}。理由: {tier.why}"
                                      for number, tier in enumerate(figure.tiers, start=1)]


_TEXT_ITEMS = {"flow": _flow_items, "evidence-map": _evidence_items, "enumeration": _enumeration_items,
               "matrix": _matrix_items, "chevron": _chevron_items, "logic-tree": _tree_items,
               "grid-diagram": _grid_items, "bars": _bars_items, "kpi": _kpi_items, "slope": _slope_items, "waterfall": _waterfall_items, "stairs": _stairs_items, "pyramid": _pyramid_items}


def style_assets(registry: Registry, form: str) -> tuple[AssetRef, ...]:
    """The stylesheets one form needs, oldest first."""
    styles = registry.figure_styles[:_STYLE_COUNT.get(form)]
    if not styles:
        raise ContractError.single(INVALID_CONTROLLED_ASSET, "registry に figureStyles がありません", "registry.figureStyles")
    return tuple(AssetRef(FIGURE_ASSET_OWNER, FIGURE_VERSION, style) for style in styles)


def layout_findings(sections: Iterable[object]) -> list[Diagnostic]:
    """Everything that keeps the given figures from being drawn, for all of them at once."""
    found = []
    for section in sections:
        if isinstance(section, FigureSection):
            scenes = LAYOUTS[section.form](section.body)
            if isinstance(scenes, list):
                found.extend(Diagnostic(FIGURE_LAYOUT_VIOLATION, message, f"figure[{section.id}]") for message in scenes)
        elif isinstance(section, AskSection):
            for number, option in enumerate(section.options, start=1):
                scene = grid_scene(option.figure, thumb=True) if isinstance(option.figure, GridFigure) else None
                if isinstance(scene, list):
                    found.extend(Diagnostic(FIGURE_LAYOUT_VIOLATION, message, f"ask[{section.id}].options[{number}]")
                                 for message in scene)
    return found


def _drawing(svgs: str, items: Iterable[str]) -> str:
    """The pictures in their scroll frame, and the same content as a list for screen readers."""
    twin = "".join(f"<li>{_esc(item)}</li>" for item in items)
    return f'<div class="ve-fig-scroll">{svgs}</div>\n<ul class="visually-hidden">{twin}</ul>'


def render_thumb(figure: GridFigure, *, id_base: str, label: str) -> str:
    """The small picture inside one option of a decision, or every reason it cannot be drawn."""
    scene = grid_scene(figure, thumb=True)
    if isinstance(scene, list):
        raise ContractError([Diagnostic(FIGURE_LAYOUT_VIOLATION, message, id_base) for message in scene])
    return (f'<figure data-ve-figure="grid-diagram" data-ve-thumb aria-label="{_esc(label)}">'
            f"{_drawing(draw_svg(scene, id_base, label), _grid_items(figure))}</figure>")


def _case_list(figure: FlowFigure) -> str:
    """The cases as a list that says everything without a script."""
    items = "".join(f'<li data-ve-case="{number}" data-ve-way="{_esc(" ".join(case.way))}"><b>{_esc(case.name)}</b>'
                    f" <span>{_esc(case.outcome)}</span></li>" for number, case in enumerate(figure.cases, start=1))
    return f'<ol class="ve-cases" aria-label="場合ごとの道">{items}</ol>'


def render_figure(section: FigureSection, registry: Registry, *, marker: int | None = None) -> RenderedFigure:
    """Lay out and draw one figure section, or raise every reason it cannot be drawn."""
    scenes = LAYOUTS[section.form](section.body)
    if isinstance(scenes, list):
        raise ContractError([Diagnostic(FIGURE_LAYOUT_VIOLATION, message, f"figure[{section.id}]") for message in scenes])
    number = f' data-ve-marker="{marker}"' if marker is not None else ""
    chip = f'<span class="certainty {section.certainty}">{CERTAINTY_WORDS[section.certainty]}</span>'
    svgs = "".join(draw_svg(scene, section.id, section.claim) for scene in scenes)
    # A flow that parts ways says how many cases it has, so a lost list shows.
    count = f' data-ve-cases="{len(section.body.cases)}"' if isinstance(section.body, FlowFigure) and (
        section.body.parts_ways or section.body.cases) else ""
    parts = [
        f"<h2{number}>{glue_certainty_chips(f'{_esc(section.claim)} {chip}')}</h2>",
        f'<figure data-ve-figure="{section.form}"{count}>{_drawing(svgs, _TEXT_ITEMS[section.form](section.body))}</figure>',
    ]
    if isinstance(section.body, FlowFigure) and section.body.cases:
        parts.append(_case_list(section.body))
    if section.sources:
        parts.append(f'<p class="evidence">出典: {_esc(" / ".join(section.sources))}</p>')
    for detail in section.details:
        body = glue_certainty_chips(insert_link_domain_markers(detail.body))
        parts.append(f'<details class="deep-dive"><summary>{_esc(detail.heading)}</summary>{body}</details>')
    markup = (f'<section data-ve-section-kind="figure" data-ve-component="{section.form}"'
              f' data-ve-contract-version="{FIGURE_VERSION}" data-ve-instance="{_esc(section.id)}" id="{_esc(section.id)}">\n'
              + "\n".join(parts) + "\n</section>")
    return RenderedFigure(instance_id=section.id, markup=markup, style_assets=style_assets(registry, section.form))
