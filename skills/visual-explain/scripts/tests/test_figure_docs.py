"""The documents an author reads must hold examples that build today."""
from __future__ import annotations

import json
import re
import unittest
from decimal import Decimal

from build_explainer import build_document
from figure_doc import COMPONENTS, REGISTRY, SKELETON, SKILL, document
from test_figure_thumbs import assembly as thumbs
from ve_components.figures.model import FORMS
from ve_components.renderers import TRUSTED_RENDERERS
from ve_components.skeletons import LATEST_SKELETON_VERSION

PATTERNS = (SKILL / "references" / "patterns.md").read_text("utf-8")
SKILL_TEXT = (SKILL / "SKILL.md").read_text("utf-8")
# Whole documents and whole sections; the shorter snippets show single fields.
BLOCKS = [json.loads(block, parse_float=Decimal) for block in re.findall(r"```json\n(.*?)\n```", PATTERNS, re.S)
          if re.match(r'\{\s*"(schemaVersion|kind)"', block)]


def build_new(raw: dict) -> str:
    return build_document(raw, REGISTRY, TRUSTED_RENDERERS, SKELETON, COMPONENTS, document_path="x.html",
                          new_document=True)


def uses_old_form(raw: dict) -> bool:
    return any(s.get("kind") == "canonical" and s["ir"]["selection"]["component"] in FORMS for s in raw["sections"])


class FigureDocsTest(unittest.TestCase):
    def test_every_figure_and_points_example_builds(self):
        examples = [b for b in BLOCKS if b.get("kind") in ("figure", "points")]
        self.assertEqual({b.get("form", "points") for b in examples}, {*FORMS, "points"})
        for example in examples:
            with self.subTest(id=example["id"]):
                build_new(document(example))

    def test_the_option_picture_example_builds(self):
        (option,) = [json.loads(b) for b in re.findall(r"```json\n(\{\s*\"id\": \"limited\".*?)\n```", PATTERNS, re.S)]
        raw = thumbs()
        raw["sections"][1]["options"][0] = option
        build_new(raw)

    def test_every_whole_document_builds_as_a_new_one(self):
        for raw in (b for b in BLOCKS if "schemaVersion" in b):
            with self.subTest(id=raw["document"]["id"]):
                if uses_old_form(raw):
                    # Only kept under a heading that says so.
                    before = PATTERNS[:PATTERNS.index(f'"id": "{raw["document"]["id"]}"')]
                    self.assertIn("> **古い書き方。**", before[before.rindex("\n### "):])
                else:
                    build_new(raw)

    def test_guide_comes_first_and_names_every_form(self):
        guide = PATTERNS[:PATTERNS.index("## 共通契約")]
        for name in (*(c.id for c in REGISTRY.components), "points"):
            self.assertIn(f"`{name}`", guide, name)

    def test_authors_meet_one_notation_before_the_old_one(self):
        current, old = PATTERNS.split('## 古い書き方（`kind: "canonical"`）')
        self.assertNotIn('"kind": "canonical"', current)
        self.assertIn('"kind": "canonical"', old)
        rows = re.findall(r'^\| .* \| `([a-z-]+)` \| `kind: "([a-z]+)"` \|$', current, re.M)
        self.assertEqual({form: kind for form, kind in rows}, {"points": "points", **dict.fromkeys(FORMS, "figure")})

    def test_figures_are_the_default(self):
        for old in ("図は義務ではない", "見た目は未確認"):
            self.assertNotIn(old, SKILL_TEXT + PATTERNS)
        for word in ("textReason", "`points`", "40字", "520px"):
            self.assertIn(word, SKILL_TEXT)

    def test_motion_is_described_as_it_works(self):
        for word in ("`cases` を書く", "casesReason", "「見せる」", "再生ボタン"):
            self.assertIn(word, SKILL_TEXT)
        self.assertNotIn("には動きが無い", SKILL_TEXT)

    def test_repository_guide_names_the_latest_skeleton(self):
        guide = SKILL.parents[1] / "CLAUDE.md"
        self.assertIn(f"v{LATEST_SKELETON_VERSION} は", guide.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
