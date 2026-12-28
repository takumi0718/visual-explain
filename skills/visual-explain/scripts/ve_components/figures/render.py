"""Draw scenes as SVG and wrap them in the fixed figure section.

Every coordinate comes from the scene; colours and stroke styles live in the
one shared stylesheet, chosen by role, relation and certainty.
"""
from __future__ import annotations

import html
from typing import Callable, Iterable

from ..assembly import AssetRef, RenderedFigure, glue_certainty_chips, insert_link_domain_markers
from ..diagnostics import FIGURE_LAYOUT_VIOLATION, INVALID_CONTROLLED_ASSET, ContractError, Diagnostic
from ..registry import Registry
from .checks import FIGURE_ASSET_OWNER, FIGURE_VERSION
from .enumeration import layout_enumeration
from .evidence import layout_evidence
from .flow import layout_flow
from .model import EnumerationFigure, EvidenceFigure, FigureSection, FlowFigure
from .parts import CERTAINTY_WORDS, headline, number_text
from .scene import ARROW, Box, Label, Line, Point, Scene, line_height

LAYOUTS: dict[str, Callable] = {
    "flow": layout_flow,
    "evidence-map": layout_evidence,
    "enumeration": layout_enumeration,
}
_ARROW_HALF = 6
# Boxes whose text starts at the left edge; a step in a flow is centred instead.
_TEXT_INSET = {"conclusion": 18, "support": 12, "item": 18, "attention": 18}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _pairs(points) -> str:
    return " ".join(f"{x},{y}" for x, y in points)


def _text(text: str, x: int, y: int, anchor: str, font: int, role: str, bold: bool) -> str:
    weight = ' font-weight="700"' if bold else ""
    return (f'<text class="ve-fig-{role}" x="{x}" y="{y}" text-anchor="{anchor}" font-size="{font}"{weight}>'
            f"{_esc(text)}</text>")


def _rect(css: str, rect) -> str:
    return (f'<rect class="{css}" x="{rect.x0}" y="{rect.y0}" width="{rect.width}" height="{rect.height}"></rect>')


def _box(box: Box) -> str:
    inset = _TEXT_INSET.get(box.role)
    x, anchor = (box.rect.cx, "middle") if inset is None else (box.rect.x0 + inset, "start")
    step = line_height(box.font)
    # The first baseline of a block of lines centred in the box.
    first = box.rect.cy - len(box.lines) * step // 2 + (step + box.font * 7 // 10) // 2
    texts = "".join(_text(line, x, first + i * step, anchor, box.font, "name", True) for i, line in enumerate(box.lines))
    return f'<g data-ve-box="{_esc(box.id)}" class="ve-fig-{box.role}">{_rect("ve-fig-box", box.rect)}{texts}</g>'


def _arrowhead(tip: Point, before: Point) -> tuple[Point, str]:
    """Where the line stops, and the triangle from there to the tip."""
    dx, dy = ((tip[i] > before[i]) - (tip[i] < before[i]) for i in (0, 1))
    base = (tip[0] - ARROW * dx, tip[1] - ARROW * dy)
    corners = ((base[0] - _ARROW_HALF * dy, base[1] + _ARROW_HALF * dx),
               (base[0] + _ARROW_HALF * dy, base[1] - _ARROW_HALF * dx))
    return base, f'<polygon class="ve-fig-arrow" points="{_pairs((tip, *corners))}"></polygon>'


def _line(line: Line) -> str:
    points, head = list(line.points), ""
    if line.arrow:
        points[-1], head = _arrowhead(points[-1], points[-2])
    drawn = f'<polyline class="ve-fig-line" points="{_pairs(points[max(line.stem - 1, 0):])}"></polyline>'
    if line.stem > 1:
        drawn = f'<polyline class="ve-fig-stem" points="{_pairs(points[:line.stem])}"></polyline>{drawn}'
    certainty = f' data-ve-certainty="{line.certainty}"' if line.certainty else ""
    return (f'<g data-ve-line="{_esc(line.id)}" data-ve-from="{_esc(line.source)}" data-ve-to="{_esc(line.target)}"'
            f' data-ve-relation="{line.relation}"{certainty}>{drawn}{head}</g>')


def _label(label: Label) -> str:
    return _text(label.text, label.x, label.y, label.anchor, label.font, label.role, label.bold)


def _svg(scene: Scene, section: FigureSection) -> str:
    access = (f'role="img" aria-label="{_esc(section.claim)}"' if scene.viewport == "wide" else 'aria-hidden="true"')
    parts = [_rect("ve-fig-rule" if band.height == 1 else "ve-fig-band", band) for band in scene.bands]
    parts += [_line(line) for line in scene.lines]
    parts += [_box(box) for box in scene.boxes]
    parts += [_rect(f"ve-fig-bar-{bar.role}", bar.rect) for bar in scene.bars]
    parts += [_label(label) for label in scene.labels]
    return (f'<svg class="ve-fig-{scene.viewport}" id="{_esc(section.id)}-{scene.viewport}"'
            f' viewBox="0 0 {scene.width} {scene.height}" {access}>{"".join(parts)}</svg>')


def _flow_items(figure: FlowFigure) -> list[str]:
    names = {node.id: node.name for node in figure.nodes}
    items = [f"{node.name}（{figure.lane_axis}: {node.lane}）" for node in figure.nodes]
    for edge in figure.edges:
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


_TEXT_ITEMS = {"flow": _flow_items, "evidence-map": _evidence_items, "enumeration": _enumeration_items}


def _style(registry: Registry) -> AssetRef:
    if registry.figure_style is None:
        raise ContractError.single(INVALID_CONTROLLED_ASSET, "registry に figureStyle がありません", "registry.figureStyle")
    return AssetRef(FIGURE_ASSET_OWNER, FIGURE_VERSION, registry.figure_style)


def layout_findings(sections: Iterable[object]) -> list[Diagnostic]:
    """Everything that keeps the given figures from being drawn, for all of them at once."""
    found = []
    for section in sections:
        if isinstance(section, FigureSection):
            scenes = LAYOUTS[section.form](section.body)
            if isinstance(scenes, list):
                found.extend(Diagnostic(FIGURE_LAYOUT_VIOLATION, message, f"figure[{section.id}]") for message in scenes)
    return found


def render_figure(section: FigureSection, registry: Registry, *, marker: int | None = None) -> RenderedFigure:
    """Lay out and draw one figure section, or raise every reason it cannot be drawn."""
    scenes = LAYOUTS[section.form](section.body)
    if isinstance(scenes, list):
        raise ContractError([Diagnostic(FIGURE_LAYOUT_VIOLATION, message, f"figure[{section.id}]") for message in scenes])
    number = f' data-ve-marker="{marker}"' if marker is not None else ""
    chip = f'<span class="certainty {section.certainty}">{CERTAINTY_WORDS[section.certainty]}</span>'
    twin = "".join(f"<li>{_esc(item)}</li>" for item in _TEXT_ITEMS[section.form](section.body))
    parts = [
        f"<h2{number}>{glue_certainty_chips(f'{_esc(section.claim)} {chip}')}</h2>",
        f'<figure data-ve-figure="{section.form}"><div class="ve-fig-scroll">'
        f'{"".join(_svg(scene, section) for scene in scenes)}</div>\n<ul class="visually-hidden">{twin}</ul></figure>',
    ]
    if section.sources:
        parts.append(f'<p class="evidence">出典: {_esc(" / ".join(section.sources))}</p>')
    for detail in section.details:
        body = glue_certainty_chips(insert_link_domain_markers(detail.body))
        parts.append(f'<details class="deep-dive"><summary>{_esc(detail.heading)}</summary>{body}</details>')
    markup = (f'<section data-ve-section-kind="figure" data-ve-component="{section.form}"'
              f' data-ve-contract-version="{FIGURE_VERSION}" data-ve-instance="{_esc(section.id)}" id="{_esc(section.id)}">\n'
              + "\n".join(parts) + "\n</section>")
    return RenderedFigure(instance_id=section.id, markup=markup, style_assets=(_style(registry),))
