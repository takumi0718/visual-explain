"""Build and check whole documents that contain @3 figures (shared by the figure tests)."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from build_explainer import build_document
from ve_components.checker import check_final_document
from ve_components.registry import load_registry
from ve_components.renderers import TRUSTED_RENDERERS

SKILL = Path(__file__).resolve().parents[2]
TESTS = SKILL / "scripts" / "tests"
COMPONENTS = SKILL / "assets" / "components"
SKELETON = (SKILL / "assets" / "skeleton.html").read_text("utf-8")
REGISTRY = load_registry(COMPONENTS / "registry.json")


def mixed() -> dict:
    return json.loads((TESTS / "figure-valid-mixed.json").read_text("utf-8"), parse_float=Decimal)


def document(*figures: dict) -> dict:
    """A small document holding only the given sections between first-screen and closing."""
    raw = mixed()
    first = dict(raw["sections"][0])
    first.pop("overview")
    raw["sections"] = [first, *figures, raw["sections"][-1]]
    return raw


def build(raw: dict, *, document_path: str = "figure-doc.html") -> str:
    return build_document(raw, REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS, document_path=document_path)


def build_old_document(name: str) -> str:
    """A fixture in the older notation, drawn as before; the command line takes only new documents."""
    return build(json.loads((TESTS / name).read_text("utf-8"), parse_float=Decimal), document_path=name)


def check(html: str) -> list[str]:
    return [d.message for d in check_final_document(html, SKELETON, REGISTRY, components_dir=COMPONENTS)]
