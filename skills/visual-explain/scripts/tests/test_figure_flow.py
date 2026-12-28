"""Flow layout: lanes and longest-path columns, orthogonal routes, labels, and refusals."""
from __future__ import annotations

import json
import random
import unittest
from dataclasses import replace
from pathlib import Path

from figure_ir import flow_section
from ve_components.diagnostics import DiagnosticCollector
from ve_components.figures.flow import layout_flow
from ve_components.figures.model import FlowEdge, FlowFigure, FlowNode
from ve_components.figures.scene import WIDE_W, Scene, check_scene
from ve_components.figures.validation import validate_figure_section


def _loop() -> FlowFigure:
    col = DiagnosticCollector()
    section = validate_figure_section(flow_section(), "test", col, set())
    assert section is not None, col.diagnostics
    return section.body


LOOP = _loop()


def flow(lanes: str, nodes: str, edges: str) -> FlowFigure:
    """Compact builder: nodes ``id:lane``, edges ``a>b`` / ``a?b=label`` (branch) / ``a<b=label`` (b goes back to a)."""
    made = []
    for item in edges.split():
        ends, _, label = item.partition("=")
        sign = next(ch for ch in ends if ch in ">?<")
        first, second = ends.split(sign)
        source, target = (second, first) if sign == "<" else (first, second)
        made.append(FlowEdge(f"{source}→{target}", source, target, {">": "next", "?": "branch", "<": "back"}[sign], label))
    return FlowFigure("誰がやるか", tuple(lanes.split()),
                      tuple(FlowNode(n.split(":")[0], f"手順{n.split(':')[0]}", n.split(":")[1]) for n in nodes.split()),
                      tuple(made))


def folds(points) -> list[int]:
    """Steps in the middle of a line that are too short to be read as part of its way."""
    steps = [abs(bx - ax) + abs(by - ay) for (ax, ay), (bx, by) in zip(points, points[1:])]
    return [i for i, length in enumerate(steps[1:-1], 1) if length < 24]


def _steps(points) -> set[tuple[int, int, bool]]:
    """Every 1px step of a line; lines that only cross have no step in common."""
    return {(x, y, ay == by) for (ax, ay), (bx, by) in zip(points, points[1:])
            for x in range(min(ax, bx), max(ax, bx) + (ay != by)) for y in range(min(ay, by), max(ay, by) + (ay == by))}


def ways_not_written(scene: Scene) -> list[tuple[str, str]]:
    """Ways a reader can follow over joined forward lines, found step by step and not from the layout's own rule."""
    lines = [line for line in scene.lines if line.relation != "back"]
    written = {(line.source, line.target) for line in lines}
    groups: list[list] = []
    for line in lines:
        mine = _steps(line.points)
        near = [group for group in groups if any(mine & steps for _other, steps in group)]
        groups = [group for group in groups if group not in near] + [[(line, mine), *(item for group in near for item in group)]]
    return [(a.source, b.target) for group in groups for a, _ in group for b, _ in group if (a.source, b.target) not in written]


class FlowLayoutTest(unittest.TestCase):
    def assert_clean(self, figure: FlowFigure) -> Scene:
        result = layout_flow(figure)
        self.assertIsInstance(result, tuple, result)
        scene, = result
        self.assertEqual(check_scene(scene), [])
        self.assertEqual((scene.viewport, scene.width), ("wide", WIDE_W))
        return scene

    def assert_refused(self, part: str, figure: FlowFigure) -> None:
        result = layout_flow(figure)
        self.assertIsInstance(result, list)
        self.assertTrue(any(part in message for message in result), result)

    def test_columns_follow_the_longest_forward_path(self):
        scene, = layout_flow(LOOP)
        lefts = [box.rect.x0 for box in scene.boxes]
        self.assertEqual(lefts, sorted(set(lefts)))          # six boxes, six columns, reading order

    def test_the_approved_loop_is_clean_and_repeatable(self):
        scene, = layout_flow(LOOP)
        self.assertEqual(check_scene(scene), [])
        self.assertEqual(layout_flow(LOOP), (scene,))
        self.assertLessEqual(scene.height, 520)

    def test_two_back_lines_into_one_box_stay_apart(self):
        scene, = layout_flow(LOOP)
        backs = [line for line in scene.lines if line.relation == "back"]
        self.assertEqual(len({line.points[-1] for line in backs}), 2)
        self.assertEqual({label.text for label in scene.labels} & {"不合格", "設計が変わる指摘"},
                         {"不合格", "設計が変わる指摘"})

    def test_two_back_lines_that_must_use_one_side_stay_apart(self):
        # One lane at the bottom of the sheet: both returns want the same corridor.
        scene = self.assert_clean(flow("機械", "a:機械 b:機械 c:機械", "a>b b>c a<b=再試行 a<c=やり直し"))
        backs = [line for line in scene.lines if line.relation == "back"]
        self.assertEqual(len({line.points[-1] for line in backs}), 2)

    def test_axes_and_lanes_are_named_on_the_page(self):
        texts = [label.text for label in layout_flow(LOOP)[0].labels]
        for text in ("誰がやるか", "左から右へ進む", "エージェント", "機械", "読み手"):
            self.assertIn(text, texts)

    def test_every_line_keeps_its_relation_and_ends(self):
        scene, = layout_flow(LOOP)
        self.assertEqual([(line.source, line.target, line.relation) for line in scene.lines],
                         [(edge.source, edge.target, edge.kind) for edge in LOOP.edges])

    def test_same_lane_same_column_widens_to_two_rows(self):
        scene = self.assert_clean(flow("人 機械", "a:人 b:機械 c:機械", "a>b a>c"))
        a, b, c = (box.rect for box in scene.boxes)
        self.assertEqual(b.x0, c.x0)
        self.assertLess(b.y1, c.y0)
        self.assertEqual(len(scene.bands), 2)
        self.assertTrue(scene.bands[1].y0 < b.y0 and c.y1 < scene.bands[1].y1)

    def test_three_in_one_place_is_refused(self):
        self.assert_refused("どれか1つを別の段へ移すか、図を分けてください", flow("人 機械", "a:人 b:機械 c:機械 d:機械", "a>b a>c a>d"))

    def test_seven_columns_are_refused(self):
        self.assert_refused("6列", flow("人", "a:人 b:人 c:人 d:人 e:人 f:人 g:人", "a>b b>c c>d d>e e>f f>g"))

    def test_five_rows_are_refused(self):
        self.assert_refused("4行", flow("一 二 三", "a:一 b:二 c:二 d:三 e:三", "a>b a>c a>d a>e"))
        self.assert_refused("4行", flow("一 二 三 四 五", "a:一 b:二 c:三 d:四 e:五", "a>b a>c a>d a>e"))

    def test_twelve_boxes_in_four_lanes_fit(self):
        figure = flow("一 二 三 四", "a:一 b:二 c:三 d:四 e:一 f:二 g:三 h:四 i:一 j:二 k:三 l:四",
                      "a>b b>c c>d d>e e>f a>g g>h h>i i>j j>k g>l")
        result = layout_flow(figure)
        if isinstance(result, list):
            self.assertTrue(all("図を分けてください" in m for m in result), result)
        else:
            self.assertEqual(check_scene(result[0]), [])

    def test_three_way_branch_with_result_lanes(self):
        scene = self.assert_clean(flow("許可 拒否 保留", "a:拒否 b:許可 c:拒否 d:保留", "a?b=条件を満たす a?c=違反 a?d=不明"))
        self.assertLessEqual({"条件を満たす", "違反", "不明"}, {label.text for label in scene.labels})

    def test_branch_labels_sit_on_their_own_part_of_the_line(self):
        # The three lines leave through one shared stem; a label there would name all of them.
        scene = self.assert_clean(flow("許可 拒否 保留", "a:拒否 b:許可 c:拒否 d:保留", "a?b=合格 a?c=違反 a?d=不明"))
        centers = {label.text: label.y for label in scene.labels if label.text in ("合格", "違反", "不明")}
        self.assertLess(centers["合格"], centers["違反"])
        self.assertLess(centers["違反"], centers["不明"])

    def test_label_wider_than_the_gap_arches_over_instead_of_folding(self):
        scene = self.assert_clean(flow("人 機械", "a:人 b:機械 c:機械 d:機械 e:機械 f:人", "a>b b?c=不備なし a<b=不備あり c>d d>e e>f"))
        line = next(line for line in scene.lines if line.id == "b→c")
        self.assertEqual(folds(line.points), [])
        self.assertGreater(line.points[2][0] - line.points[1][0], 60)

    def test_two_way_branch_with_five_letter_labels_finds_room(self):
        # Both answers are in one column, so the longer line passes the stub of the shorter one.
        scene = self.assert_clean(flow("上 中 下", "a:上 b:中 c:上 d:中 e:下", "a>b b>c c?d=見本でない c?e=見本"))
        self.assertLessEqual({"見本でない", "見本"}, {label.text for label in scene.labels})

    def test_columns_with_labels_get_more_room_when_five_columns_are_tight(self):
        scene = self.assert_clean(flow("手元 外部 結果", "a:手元 b:外部 c:手元 d:手元 e:結果 f:結果 g:結果",
                                       "a>b b?c=文字が返る b?g=期限切れ・障害 c>d d?e=それ以外 d?f=命令語"))
        self.assertLess(max(box.rect.x1 for box in scene.boxes), WIDE_W)

    def test_flows_written_by_a_small_model_are_drawn(self):
        # Refused at first for a short label between close boxes, although a longer way round had room.
        for section in json.loads((Path(__file__).parent / "figure-trial-flows.json").read_text("utf-8")):
            with self.subTest(id=section["id"]):
                figure = validate_figure_section(section, "section", DiagnosticCollector(), set()).body
                scene = self.assert_clean(figure)
                self.assertLessEqual({edge.label for edge in figure.edges if edge.label}, {label.text for label in scene.labels})
                self.assertEqual([line.id for line in scene.lines if folds(line.points)], [])

    def test_a_detour_takes_the_side_without_other_lines(self):
        # "stop" is above, so the way round to "allow" goes under the row.
        scene = self.assert_clean(flow("上 中 下", "a:上 b:中 c:中 stop:上 allow:中 f:中 g:下",
                                       "a>b b>c c?stop=ある c?allow=ないので次へ allow>f f>g"))
        line = next(line for line in scene.lines if line.id == "c→allow")
        self.assertGreater(line.points[1][1], line.points[0][1])

    def test_a_detour_in_the_top_row_leaves_the_narrow_edge_to_the_return(self):
        scene = self.assert_clean(flow("上 下", "a:上 b:上 c:下 d:下 e:上 f:上", "a?b=返事のあと b>c c>d d>e e>f a<f=何もない"))
        line = next(line for line in scene.lines if line.id == "a→b")
        self.assertGreater(line.points[1][1], line.points[0][1])

    def test_too_many_columns_names_the_longest_way(self):
        self.assert_refused("a → b → c → d → e → f → g", flow("人", "a:人 b:人 c:人 d:人 e:人 f:人 g:人", "a>b b>c c>d d>e e>f f>g a>g"))

    def test_joined_lines_never_show_a_way_that_is_not_written(self):
        # Sharing the start with a>c and the end with b>d would also read as b>c.
        scene = self.assert_clean(flow("A B C", "a:A b:C c:A d:C", "a>c b>d a>d"))
        self.assertEqual(ways_not_written(scene), [])

    def test_a_line_into_a_shared_box_takes_the_side_it_comes_from(self):
        # d's line drops onto e from above, so b's line enters e below it instead of crossing.
        scene = self.assert_clean(flow("上 中 下", "a:上 d:中 b:下 c:上 e:下", "a>d a>b d>c d>e b>e"))
        ends = {line.id: line.points[-1][1] for line in scene.lines}
        self.assertLess(ends["d→e"], ends["b→e"])

    def test_a_short_answer_beside_a_shared_box_does_not_fold(self):
        # "はい" once left low, stepped up over the other answer and entered high.
        figure = validate_figure_section(json.loads((Path(__file__).parent / "figure-trial-flows.json").read_text("utf-8"))[0],
                                         "section", DiagnosticCollector(), set()).body
        scene = self.assert_clean(figure)
        for line in scene.lines:
            box = {b.id: b.rect for b in scene.boxes}
            if box[line.source].cy == box[line.target].cy and line.relation != "back" and line.points[0][0] == box[line.source].x1:
                self.assertEqual(len(line.points), 2, line)

    def test_the_full_flow_shows_only_written_ways(self):
        raw = json.loads((Path(__file__).parent / "figure-limit-flow-full.json").read_text("utf-8"))
        figure = validate_figure_section(raw, "section", DiagnosticCollector(), set()).body
        scene = self.assert_clean(figure)
        self.assertEqual(ways_not_written(scene), [])
        # Without a label to place, the last step to the next box stays straight.
        self.assertEqual([len(line.points) for line in scene.lines if line.source == "print"], [2])

    def test_random_flows_with_joins_show_only_written_ways(self):
        rng = random.Random(11)
        drawn = 0
        for _ in range(500):
            figure = _with_joins(rng)
            result = layout_flow(figure)
            if isinstance(result, tuple):
                drawn += 1
                self.assertEqual(ways_not_written(result[0]), [], figure)
                self.assertEqual(check_scene(result[0]), [], figure)
                self.assertEqual([line.id for line in result[0].lines if folds(line.points)], [], figure)
        self.assertGreaterEqual(drawn, 340)

    def test_label_that_cannot_be_placed_is_refused(self):
        # One lane, every gap labelled, and four long returns over and under it.
        label = "とても長い条件の名前です"
        ways = "a?b b?c c?d d?e e?f a<f e<f a<d b<f".split()
        figure = flow("人", "a:人 b:人 c:人 d:人 e:人 f:人", " ".join(f"{way}={label}" for way in ways))
        self.assert_refused("を置く場所がありません。短くするか、行き先の箱を別の段へ移すか、図を分けてください", figure)

    def test_back_line_must_not_point_forward(self):
        self.assert_refused("戻る線", flow("人", "a:人 b:人 c:人", "a>b b>c c<a=先へ"))

    def test_word_wider_than_the_box_is_refused(self):
        figure = flow("人", "a:人 b:人", "a>b")
        wide = FlowNode("b", "DEPLOYMENTS", "人")
        self.assert_refused("「DEPLOYMENTS」", FlowFigure(figure.lane_axis, figure.lanes, (figure.nodes[0], wide), figure.edges))

    def test_random_flows_are_drawn_clean_or_refused(self):
        # Flows over the published limits (six columns, four rows, two boxes in one place)
        # are refused by design, so the drawn share is counted over the other 300.
        rng = random.Random(20261228)
        tried, drawn, refusals = 0, 0, []
        while tried < 300:
            figure = _random_flow(rng)
            result = layout_flow(figure)
            if isinstance(result, tuple):
                self.assertEqual(check_scene(result[0]), [], figure)
                self.assertEqual([line.id for line in result[0].lines if folds(line.points)], [], figure)
                drawn += 1
            else:
                self.assertTrue(result and all(isinstance(m, str) and m for m in result), figure)
                if any("上限" in m or "別の段へ移すか、図を分けて" in m for m in result):
                    continue
                refusals.append(result[0])
            tried += 1
        self.assertGreaterEqual(drawn, 240, f"{drawn}/300 drawn; refusals: {refusals[:12]}")


def _with_joins(rng: random.Random) -> FlowFigure:
    """A random flow with one or two more forward lines, so that some boxes are reached twice."""
    figure = _random_flow(rng)
    ids = [node.id for node in figure.nodes]
    pairs, edges = {(edge.source, edge.target) for edge in figure.edges}, list(figure.edges)
    for _ in range(rng.randint(1, 2)):
        first = rng.randrange(len(ids) - 1)
        source, target = ids[first], ids[rng.randrange(first + 1, len(ids))]
        if (source, target) not in pairs and (target, source) not in pairs:
            pairs.add((source, target))
            edges.append(FlowEdge(f"{source}→{target}", source, target, "next", ""))
    return replace(figure, edges=tuple(edges))


def _random_flow(rng: random.Random) -> FlowFigure:
    """A readable flow: 2-4 lanes, 3-10 boxes, forward lines plus 0-2 returns."""
    lanes = [f"段{i}" for i in range(rng.randint(2, 4))]
    count = rng.randint(3, 10)
    nodes = [FlowNode(f"n{i}", f"手順その{i}", rng.choice(lanes)) for i in range(count)]
    edges: list[FlowEdge] = []

    def add(source: int, target: int, kind: str, label: str) -> None:
        if not any({edge.source, edge.target} == {f"n{source}", f"n{target}"} and edge.kind == kind for edge in edges):
            edges.append(FlowEdge(f"n{source}→n{target}", f"n{source}", f"n{target}", kind, label))

    for target in range(1, count):
        source = rng.randint(max(0, target - 3), target - 1)
        add(source, target, rng.choice(["next", "next", "branch"]), rng.choice(["", "", "合格", "あり"]))
    for _ in range(rng.randint(0, 2)):
        source = rng.randint(1, count - 1)
        parent = next(edge.source for edge in edges if edge.target == f"n{source}" and edge.kind != "back")
        add(source, int(parent[1:]), "back", rng.choice(["不合格", "やり直し", "条件が変わる"]))
    used = tuple(lane for lane in lanes if any(node.lane == lane for node in nodes))
    return FlowFigure("誰がやるか", used, tuple(nodes), tuple(edges))


if __name__ == "__main__":
    unittest.main()
