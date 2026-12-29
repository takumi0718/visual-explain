"""Two hundred random figures of every phase 3 form: each is drawn clean, or refused with a way to go on."""
from __future__ import annotations

import random
import unittest
from decimal import Decimal

from figure_doc import REGISTRY
from ve_components.diagnostics import ContractError, DiagnosticCollector
from ve_components.figures.checks import check_figures
from ve_components.figures.model import FigureSection
from ve_components.figures.render import LAYOUTS, render_figure
from ve_components.figures.scene import check_scene
from ve_components.figures.validation import validate_figure_section

COUNT = 200
# How a refusal may end: every one names what to change.
ADVICE = ("のどれかで直してください", "短くするか、言い換えてください", "大きい単位に変えてください", "単位を短くしてください")
WORDS = ("記録", "確認", "窓口", "担当", "毎週の", "まとめて", "見直す", "渡す", "review", "API", "CI ", "を", "の", "と", "3回", "受付")
UNITS = ("件", "秒", "%", "万円", "ms", "人", "回/日", "分・週あたり")


def words(rng: random.Random, limit: int) -> str:
    text = ""
    for _ in range(rng.randint(1, limit)):
        word = rng.choice(WORDS)
        if len(text + word) > limit:
            break
        text += word
    return text.strip() or "項目"


def names(rng: random.Random, count: int, limit: int = 12) -> list[str]:
    found: list[str] = []
    while len(found) < count:
        name = words(rng, limit - 1) + str(len(found))
        if name not in found:
            found.append(name)
    return found


def amounts(rng: random.Random, count: int) -> list[Decimal]:
    """Amounts of one figure: alike or far apart, whole or with decimals, sometimes 0."""
    size, places = 10 ** rng.randint(0, 5), rng.choice((0, 0, 1, 2))
    center = rng.randint(1, 9) * size
    close = rng.random() < 0.3
    values = [center + rng.randint(-size, size) // 10 if close else rng.randint(0, 10 * size) for _ in range(count)]
    return [Decimal(max(value, 0) * 10 ** places + rng.randint(0, 10 ** places - 1)).scaleb(-places) if value else Decimal(0)
            for value in values]


def one_or_none(rng: random.Random, found: list[str]) -> str:
    return rng.choice([*found, "none"])


def bars(rng: random.Random) -> dict:
    count = rng.randint(2, 10)
    found = names(rng, count)
    base, main = rng.sample(found, 2)
    return {"unit": rng.choice(UNITS), "items": [{"name": n, "value": v} for n, v in zip(found, amounts(rng, count))],
            "compare": rng.choice(({"base": base, "main": main}, {"base": base, "main": main}, "none"))}


def kpi(rng: random.Random) -> dict:
    items = []
    for name in names(rng, rng.randint(1, 4)):
        value, reference = amounts(rng, 2)
        items.append({"name": name, "value": value, "unit": rng.choice(UNITS), rng.choice(("target", "previous")): reference,
                      "better": rng.choice(("up", "down"))})
    return {"items": items}


def slope(rng: random.Random) -> dict:
    count = rng.randint(1, 5)
    found, values = names(rng, count), amounts(rng, 2 * count)
    return {"from": words(rng, 11) + "前", "to": words(rng, 11) + "後", "unit": rng.choice(UNITS), "highlight": one_or_none(rng, found),
            "items": [{"name": n, "from": a, "to": b} for n, a, b in zip(found, values, values[count:])]}


def waterfall(rng: random.Random) -> dict:
    count = rng.randint(2, 5)
    totals = amounts(rng, count + 1)
    for at in range(1, count + 1):
        if totals[at] == totals[at - 1]:
            totals[at] += 1
    deltas = [after - before for before, after in zip(totals, totals[1:])]
    start, end, *found = names(rng, count + 2)
    steps = [{"name": n, "delta": delta} for n, delta in zip(found, deltas)]
    max(steps, key=lambda step: abs(step["delta"]))["reason"] = words(rng, 30)
    return {"unit": rng.choice(UNITS), "start": {"name": start, "value": totals[0]}, "steps": steps,
            "end": {"name": end, "value": totals[-1]}}


def stairs(rng: random.Random) -> dict:
    found = names(rng, rng.randint(3, 5))
    return {"now": one_or_none(rng, found),
            "steps": [{"name": n, "toNext": words(rng, 20)} for n in found[:-1]] + [{"name": found[-1]}]}


def pyramid(rng: random.Random) -> dict:
    return {"axis": words(rng, 8), "tiers": [{"name": n, "why": words(rng, 20)} for n in names(rng, rng.randint(3, 4))]}


FORMS = {"bars": bars, "kpi": kpi, "slope": slope, "waterfall": waterfall, "stairs": stairs, "pyramid": pyramid}


def random_section(form: str, rng: random.Random) -> dict:
    return {"kind": "figure", "id": "sec-random", "form": form, "claim": "乱数で作った図", "certainty": "unverified",
            form: FORMS[form](rng)}


class RandomFigureTest(unittest.TestCase):
    def read(self, raw: dict) -> FigureSection:
        found = DiagnosticCollector()
        section = validate_figure_section(raw, "section", found, set())
        self.assertEqual([d.message for d in found.diagnostics], [], raw)
        return section

    def test_random_figures_are_drawn_clean_or_refused(self):
        for form in FORMS:
            rng, drawn = random.Random(f"phase3-{form}"), 0
            for number in range(COUNT):
                raw = random_section(form, rng)
                with self.subTest(form=form, number=number):
                    section = self.read(raw)
                    try:
                        page = render_figure(section, REGISTRY).markup
                    except ContractError as refused:
                        for diagnostic in refused.diagnostics:
                            self.assertTrue(diagnostic.message.endswith(ADVICE), (diagnostic.message, raw))
                        continue
                    drawn += 1
                    self.assertEqual([check_scene(scene) for scene in LAYOUTS[form](section.body)], [[], []], raw)
                    self.assertEqual([d.message for d in check_figures(page, motion=True)], [], raw)
            # Only numbers of eight and more digits beside a long unit find no room.
            self.assertGreaterEqual(drawn, COUNT * 4 // 5, form)


if __name__ == "__main__":
    unittest.main()
