"""Grid diagrams: the author's places, lines on the shared router, regions, numbers, and refusals."""
from __future__ import annotations

import random
import re
import unittest
from dataclasses import replace
from unittest import mock

from figure_doc import COMPONENTS, build, check, document
from figure_ir import evidence_section, flow_section, grid_section
from first_screen_ir import assembly, messages
from test_figure_flow import folds, ways_not_written
from test_figure_validation import FIRST, parsed
from ve_components.figures import grid as grid_module
from ve_components.figures.grid import grid_scene, layout_grid
from ve_components.figures.model import FlowEdge, GridFigure
from ve_components.figures.scene import WIDE_W, Scene, check_scene, disc_rect, label_rect, segment_hits, segments
from ve_components.model import GridMarker, GridNode, GridRegion


def grid(nodes: str, edges: str = "", regions: str = "") -> GridFigure:
    """Compact builder: ``id@col,row`` boxes, ``a>b`` / ``b<a=label`` (a goes back to b) lines, ``name@c,r-c,r`` regions."""
    made = []
    for item in nodes.split():
        node_id, place = item.split("@")
        col, row = map(int, place.split(","))
        made.append(GridNode(node_id, f"要素{node_id}", col, row))
    lines = []
    for item in edges.split():
        ends, _, label = item.partition("=")
        back = "<" in ends
        first, second = ends.split("<" if back else ">")
        source, target = (second, first) if back else (first, second)
        lines.append(FlowEdge(f"{source}→{target}", source, target, "back" if back else "next", label))
    areas = []
    for number, item in enumerate(regions.split(), start=1):
        name, place = item.split("@")
        (c0, r0), (c1, r1) = (map(int, corner.split(",")) for corner in place.split("-"))
        areas.append(GridRegion(f"region-{number}", name, c0, r0, c1, r1))
    cols = max([n.col for n in made] + [a.to_col for a in areas])
    rows = max([n.row for n in made] + [a.to_row for a in areas])
    return GridFigure(cols, rows, tuple(made), tuple(areas), tuple(lines), ())


EAR_MAP = replace(parsed(grid_section()).body, markers=(GridMarker(1, "ear"), GridMarker(2, "brain"), GridMarker(3, "gate"),
                                                        GridMarker(4, "mouth")))
AND_CHECK = replace(grid("a@1,1 b@2,1", "a>b"), nodes=(GridNode("a", "3条件のAND確認", 1, 1), GridNode("b", "資料にする", 2, 1)))


class GridContractTest(unittest.TestCase):
    def refuses(self, part: str, change) -> None:
        section = grid_section()
        change(section["grid-diagram"])
        found = messages(assembly(FIRST, section))
        self.assertTrue(any(part in message for message in found), found)

    def test_the_grid_is_as_large_as_its_places(self):
        body = parsed(grid_section()).body
        self.assertEqual((body.cols, body.rows, len(body.nodes), len(body.edges)), (5, 3, 9, 9))
        self.assertEqual(body.nodes[1], GridNode("ear", "耳", 2, 1, tone="primary"))
        self.assertEqual(body.edges[-1], FlowEdge("mouth→ear", "mouth", "ear", "back", "声が割り込んだ"))
        self.assertEqual(body.regions[0], GridRegion("region-1", "手元の端末", 1, 1, 2, 3))
        section = grid_section()
        section["grid-diagram"]["nodes"][8]["span"] = [1, 3]
        section["grid-diagram"]["regions"] = []
        self.assertEqual(parsed(section).body.rows, 5)

    def test_the_grid_size_is_not_written(self):
        self.refuses("grid は書けません。大きさは箱と囲みの位置から決まります", lambda g: g.update(grid={"cols": 5, "rows": 3}))

    def test_the_old_names_say_what_to_write_now(self):
        def change(g):
            g["nodes"][0]["label"] = g["nodes"][0].pop("name")
        self.refuses("label ではなく name", change)

    def test_limits(self):
        self.refuses("格子は6列×5行までです（7列×3行）", lambda g: g["nodes"][3].update(cell=[7, 1]))
        self.refuses("格子は6列×5行までです（5列×6行）", lambda g: g["nodes"][8].update(cell=[1, 6]))
        self.refuses("箱は2〜12個です（1個）", lambda g: g.update(nodes=g["nodes"][:1], edges=[]))
        self.refuses("線は16本までです（18本）", lambda g: g.update(edges=g["edges"] * 2))
        self.refuses("囲みは4つまでです（6つ）", lambda g: g.update(regions=g["regions"] * 2))
        self.refuses("は12字以内です（13字）", lambda g: g["nodes"][0].update(name="あ" * 13))
        self.refuses("は12字以内です（13字）", lambda g: g["edges"][1].update(label="あ" * 13))

    def test_places_are_whole_cells(self):
        for wrong in ([0, 1], [1], [1.5, 1], "1,1", None, [True, 1]):
            self.refuses("箱 'mic' の cell は [列, 行] です（1から数える整数2つ）", lambda g: g["nodes"][0].update(cell=wrong))
        self.refuses("箱 'mic' の span は [幅, 高さ] です", lambda g: g["nodes"][0].update(span=[0, 1]))
        self.refuses("囲み '本体' の from は to の左上に書いてください", lambda g: g["regions"][1].update({"from": [4, 1], "to": [3, 3]}))
        self.refuses("箱 'mic' の tone は base / primary / warning のどれかです", lambda g: g["nodes"][0].update(tone="red"))

    def test_two_boxes_in_one_place_are_refused(self):
        self.refuses("箱 'mic' と 'ear' が同じマスにあります", lambda g: g["nodes"][1].update(cell=[1, 1]))

    def test_a_node_across_a_region_border_is_refused(self):
        self.refuses("箱 'ear' が囲み '手元の端末' の境をまたいでいます", lambda g: (g["nodes"][1].update(span=[2, 1]), g["nodes"].pop(2), g.update(edges=[])))

    def test_overlapping_regions_are_refused(self):
        self.refuses("囲み '手元の端末' と '本体' が重なっています", lambda g: g["regions"][1].update({"from": [2, 1]}))

    def test_a_way_back_needs_its_condition(self):
        self.refuses("戻る線には条件のラベルが必要です: 'mouth→ear'", lambda g: g["edges"][-1].pop("label"))
        self.refuses("kind は next / back のどれかです", lambda g: g["edges"][0].update(kind="branch"))

    def test_there_and_back_needs_a_way_back(self):
        back = {"from": "ear", "to": "mic"}
        self.refuses("'mic' と 'ear' の間に逆向きの線があります。戻る線なら kind を back にして、label に条件を書いてください",
                     lambda g: g["edges"].append(back))
        section = grid_section()
        section["grid-diagram"]["edges"].append({**back, "kind": "back", "label": "切断"})
        self.assertEqual(len(parsed(section).body.edges), 10)

    def test_line_ends_must_exist(self):
        self.refuses("線 'mic→x' の端の箱 'x' がありません", lambda g: g["edges"][0].update(to="x"))
        self.refuses("同じ線が2回書かれています: 'mic→ear'", lambda g: g["edges"].append({"from": "mic", "to": "ear"}))
        self.refuses("同じ箱に戻る線は書けません", lambda g: g["edges"][0].update(to="mic"))


class GridMarkerTest(unittest.TestCase):
    MARKERS = [{"n": 1, "target": "ear"}, {"n": 2, "target": "brain"}]
    OVERVIEW = {"section": "sec-map", "markers": [{"n": 1, "label": "根拠", "target": "sec-why"},
                                                 {"n": 2, "label": "限界", "target": "sec-closing"}]}

    def found(self, markers, *, overview: bool = True) -> list[str]:
        section = grid_section()
        section["grid-diagram"]["markers"] = markers
        raw = assembly({**FIRST, "overview": self.OVERVIEW} if overview else FIRST, section, evidence_section())
        return messages(raw)

    def test_the_overview_map_carries_the_numbers(self):
        self.assertEqual(self.found(self.MARKERS), [])

    def test_markers_outside_the_overview_are_refused(self):
        self.assertIn("grid-diagram の markers は first-screen.overview の図にだけ付けられます", self.found(self.MARKERS, overview=False))

    def test_overview_markers_must_match(self):
        expected = "全体図の grid-diagram の markers は first-screen.overview.markers と同じ番号を持つ必要があります"
        self.assertIn(expected, self.found(self.MARKERS[:1]))
        section = grid_section()
        self.assertIn(expected, messages(assembly({**FIRST, "overview": self.OVERVIEW}, section, evidence_section())))

    def test_markers_name_a_box_once(self):
        for markers, part in (([{"n": 1, "target": "x"}], "番号 1 の箱 'x' がありません"),
                              ([{"n": 1, "target": "ear"}, {"n": 2, "target": "ear"}], "箱 'ear' に番号が2つあります"),
                              ([{"n": 1, "target": "ear"}, {"n": 1, "target": "mic"}], "番号 1 が重複しています"),
                              ([{"n": 6, "target": "ear"}], "markers の n は1〜5の整数です")):
            found = self.found(markers)
            self.assertTrue(any(part in m for m in found), (part, found))


class GridLayoutTest(unittest.TestCase):
    def assert_clean(self, figure: GridFigure) -> Scene:
        result = layout_grid(figure)
        self.assertIsInstance(result, tuple, result)
        (scene,) = result
        self.assertEqual((scene.viewport, scene.width), ("wide", min(216 * figure.cols, WIDE_W)))
        self.assertEqual(check_scene(scene), [])
        self.assertEqual(ways_not_written(scene), [])
        self.assertEqual({line.id for line in scene.lines}, {edge.id for edge in figure.edges})
        self.assertLessEqual({edge.label for edge in figure.edges if edge.label}, {label.text for label in scene.labels})
        return scene

    def test_the_map_from_the_sample_is_clean(self):
        scene = self.assert_clean(EAR_MAP)
        # Drawn as approved: every line of the sample is straight.
        self.assertEqual({len(line.points) for line in scene.lines}, {2})
        self.assertEqual([(disc.n, disc.x, disc.y) for disc in scene.discs][0], (1, 246, 34))
        self.assertEqual((scene.height, len(scene.shades)), (3 * 104, 3))
        self.assertEqual({box.id: box.role for box in scene.boxes}["gate"], "caution")

    def test_same_input_draws_the_same_scene(self):
        self.assertEqual(layout_grid(EAR_MAP), layout_grid(EAR_MAP))

    def test_a_latin_word_is_never_cut(self):
        scene = self.assert_clean(AND_CHECK)
        self.assertTrue(any("AND" in line for box in scene.boxes for line in box.lines))

    def test_a_long_label_between_neighbours_is_routed_or_refused(self):
        figure = grid("a@1,1 b@2,1 c@1,2 d@2,2", "a>b=とても長い条件の名前です c>d")
        scene = self.assert_clean(figure)
        line = next(line for line in scene.lines if line.id == "a→b")
        self.assertGreater(len(line.points), 2)
        crowded = layout_grid(grid("a@1,1 b@2,1", "a>b=とても長い条件の名前です"))
        if isinstance(crowded, list):
            self.assertTrue(all("短くするか、箱の間をあけるか、図を分けてください" in m for m in crowded), crowded)
        else:
            self.assertEqual(check_scene(crowded[0]), [])

    def test_a_way_back_beside_its_way_out_is_not_merged(self):
        for nodes in ("a@1,1 b@2,1", "a@1,1 b@1,2", "a@1,1 b@3,1"):
            scene = self.assert_clean(grid(nodes, "a>b=送る a<b=切断"))
            self.assertEqual(len({line.points[0] for line in scene.lines} | {line.points[-1] for line in scene.lines}), 4)

    def test_a_line_goes_around_a_box_in_its_way(self):
        scene = self.assert_clean(grid("a@1,1 b@2,1 c@3,1", "a>c"))
        self.assertGreater(len(scene.lines[0].points), 2)

    def test_six_by_five_fits_in_520px(self):
        ids = [f"n{i}@{1 + i % 6},{1 + 4 * (i // 6)}" for i in range(12)]
        scene = self.assert_clean(grid(" ".join(ids), " ".join(f"n{i}>n{i + 6}" for i in range(6)), "上@1,1-6,2 下@1,3-6,5"))
        self.assertEqual(scene.height, 520)
        self.assertEqual({box.rect.width for box in scene.boxes}, {120})

    def test_a_small_grid_is_no_wider_than_its_columns(self):
        # A phone shows the left end first; a grid centred in 1080px would start with an empty frame.
        scene = self.assert_clean(grid("a@1,1 b@2,1", "a>b"))
        self.assertEqual((scene.width, scene.boxes[0].rect.x0, scene.boxes[1].rect.x1), (432, 30, 402))

    def test_a_span_covers_its_cells(self):
        figure = grid("a@1,1 b@1,2 c@2,2", "a>b a>c")
        scene = self.assert_clean(replace(figure, nodes=(replace(figure.nodes[0], span_cols=2), *figure.nodes[1:])))
        boxes = {box.id: box.rect for box in scene.boxes}
        self.assertEqual((boxes["a"].x0, boxes["a"].x1), (boxes["b"].x0, boxes["c"].x1))
        self.assertEqual({len(line.points) for line in scene.lines}, {2})

    def test_lines_and_labels_keep_off_region_names_and_numbers(self):
        scene = self.assert_clean(EAR_MAP)
        names = [label_rect(label) for label in scene.labels if label.role == "region"]
        self.assertEqual(len(names), 3)
        for rect in [*names, *(disc_rect(disc) for disc in scene.discs)]:
            self.assertFalse(any(segment_hits(a, b, rect) for line in scene.lines for a, b in segments(line.points)))

    def test_a_region_name_wider_than_its_region_is_refused(self):
        found = layout_grid(grid("a@1,1 b@6,1", "a>b", "ああああああああああああ@1,1-1,1"))
        self.assertIn("囲みの名前「ああああああああああああ」が囲みに収まりません。短くするか、囲みを広げてください", found)

    def test_a_word_wider_than_its_box_is_refused(self):
        figure = grid("a@1,1 b@6,1", "a>b")
        found = layout_grid(replace(figure, nodes=(replace(figure.nodes[0], label="DEPLOYMENTS"), figure.nodes[1])))
        self.assertTrue(any("名前「DEPLOYMENTS」が箱に入りません" in m for m in found), found)

    def test_random_grids_are_drawn_clean_or_refused(self):
        rng = random.Random(20261229)
        drawn, refusals = 0, []
        for _ in range(300):
            figure = _random_grid(rng)
            result = layout_grid(figure)
            if isinstance(result, tuple):
                drawn += 1
                (scene,) = result
                self.assertEqual(check_scene(scene), [], figure)
                self.assertEqual(ways_not_written(scene), [], figure)
                self.assertEqual([line.id for line in scene.lines if folds(line.points)], [], figure)
            else:
                self.assertTrue(result and all("図を分けてください" in m for m in result), result)
                refusals.append(result[0])
        self.assertGreaterEqual(drawn, 240, f"{drawn}/300 drawn; refusals: {refusals[:12]}")


def _random_grid(rng: random.Random) -> GridFigure:
    """3-12 boxes anywhere on the grid, lines to one of the next few boxes, one or two joins and ways back."""
    cols, rows = rng.randint(3, 6), rng.randint(2, 5)
    places = [(c, r) for c in range(1, cols + 1) for r in range(1, rows + 1)]
    cells = sorted(rng.sample(places, rng.randint(3, min(12, len(places)))))
    edges: list[FlowEdge] = []

    def add(source: int, target: int, kind: str, label: str) -> None:
        if not any({edge.source, edge.target} == {f"n{source}", f"n{target}"} and "back" not in (kind, edge.kind)
                   or (edge.source, edge.target) == (f"n{source}", f"n{target}") for edge in edges):
            edges.append(FlowEdge(f"n{source}→n{target}", f"n{source}", f"n{target}", kind, label))

    for target in range(1, len(cells)):
        add(rng.randint(max(0, target - 3), target - 1), target, "next", rng.choice(["", "", "合格", "あり"]))
    for _ in range(rng.randint(1, 2)):
        first = rng.randrange(len(cells) - 1)
        add(first, rng.randrange(first + 1, len(cells)), "next", "")
    for _ in range(rng.randint(1, 2)):
        edge = rng.choice([edge for edge in edges if edge.kind != "back"])
        add(int(edge.target[1:]), int(edge.source[1:]), "back", rng.choice(["不合格", "やり直し", "条件が変わる"]))
    nodes = tuple(GridNode(f"n{i}", f"要素その{i}", c, r) for i, (c, r) in enumerate(cells))
    return GridFigure(max(c for c, _ in cells), max(r for _, r in cells), nodes, (), tuple(edges), ())


class GridPageTest(unittest.TestCase):
    def test_every_width_is_drawn_at_its_own_size(self):
        css = (COMPONENTS / "figure-v3-2.css").read_text("utf-8")
        rules = dict(re.findall(r'\.ve-fig-wide\[viewBox\^="0 0 (\d+) "\] \{ width: ([\d.]+)rem; min-width: \2rem; margin-inline: auto; \}', css))
        self.assertEqual({int(width): float(rem) * 16 for width, rem in rules.items()}, {216: 216, 432: 432, 648: 648, 864: 864})
        self.assertLess(css.index("@media"), css.index('.ve-fig-wide[viewBox^="0 0 216 "]'))

    def test_only_a_grid_may_be_narrower_than_the_page(self):
        section = grid_section()
        section["grid-diagram"].update(nodes=section["grid-diagram"]["nodes"][:2], edges=[{"from": "mic", "to": "ear"}], regions=[])
        html = build(document(section))
        self.assertIn('viewBox="0 0 432 104"', html)
        self.assertEqual(check(html), [])
        wrong = "許可されていない <svg> の id か大きさです"
        self.assertIn(wrong, check(html.replace('viewBox="0 0 432 104"', 'viewBox="0 0 440 104"')))
        flow = build(document(flow_section()))
        self.assertIn(wrong, check(re.sub(r'viewBox="0 0 1080 ', 'viewBox="0 0 864 ', flow, count=1)))

    def test_the_page_passes_and_reads_aloud(self):
        html = build(document(grid_section()))
        self.assertEqual(check(html), [])
        self.assertEqual(html.count("<svg class=\"ve-fig-"), 1)
        items = re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="visually-hidden">(.*?)</ul>', html, re.S).group(1))
        self.assertEqual(len(items), 9 + 9)
        self.assertEqual(items[1], "耳（2列目・1行目、囲み: 手元の端末）")
        self.assertIn("耳 → 文字起こし窓口（録音）", items)
        self.assertIn("読み上げ から 耳 へ戻る（声が割り込んだ）", items)

    def test_a_grid_is_laid_out_once_per_build(self):
        def searches(run) -> int:
            grid_scene.cache_clear()
            with mock.patch.object(grid_module, "_ways", side_effect=grid_module._ways) as ways:
                run()
            return ways.call_count

        section = grid_section()
        once = searches(lambda: layout_grid(parsed(section).body))
        self.assertGreater(once, 0)
        self.assertEqual(searches(lambda: build(document(section))), once)


if __name__ == "__main__":
    unittest.main()
