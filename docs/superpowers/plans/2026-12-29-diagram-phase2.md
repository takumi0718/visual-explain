# よく使う4つの図（段階2）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** matrix / chevron / logic-tree / grid-diagram と問いカードの小図を、段階1の共通の土台（`kind: "figure"`、契約 @3）で描き、線の途切れと届かない矢印をなくし、図だけで結論が分かるようにする。

**Architecture:** 段階1の一方向の流れ（IR → 場面 → `check_scene` → SVG → 完成 HTML の検査）に、図を4つ足す。流れ図の経路探しを `figures/routing.py` へ取り出し、格子の図と共有する。新しい見た目は2つ目の CSS に置き、段階1の CSS は凍結する。

**Tech Stack:** Python 3 標準ライブラリのみ、bash。pytest は開発時だけ。Chrome は「あれば使う」。

**Spec:** `docs/superpowers/specs/2026-12-28-diagram-foundation-design.md`（§5〜§8、§10、§11 段階2、§12〜§14、§17）。食い違ったら spec が正。見た目の基準は承認済みの見本 `.visual-explain/mocks/2026-12-29-phase2-figures.html`（git 管理外。コードは流用しない）。

## Global Constraints

- 外部依存を足さない。Chrome がない・起動しない・時間切れなら、何も表示せずに飛ばす。自動テストは Chrome なしで通る。
- **`assets/components/` の既存 CSS（`figure-v3.css` を含む）と digest、`skeleton.html`、`skeleton-v1〜v4` は1バイトも変えない。** 段階1で作った @3 の資料も含め、生成済みの資料は `check.sh` に合格し続ける。
- 配色は既存トークンと、それを薄めた色だけ。
- 上限: `claim` 40字、箱と見出しの名前 12字、説明・セルの文・葉の文 30字（1文）、図の高さ 520px（幅 1080px のとき）、`details` 2件。matrix は 2〜7行・2〜4列、chevron は 2〜6段、logic-tree は枝 2〜4・葉 各1〜2、grid-diagram は 6列×5行・箱 2〜12・線 16・囲み 4・番号 5（小図は 3×3・箱 1〜9・番号なし）。超えたら切り詰めず、縮めず、止めて直し方を返す。
- 線は直角。戻る線は `--dg-negative` の破線で、条件のラベル（12字以内）が必須。座標は整数。JavaScript なしで全体が読める。動きは入れない。
- 関係を散文から推測しない。`visual-stage` profile は @2 のまま変えない。
- コードのコメントと docstring は英語、診断とスキル文書は日本語。コミットは conventional commits ＋ `(ve)`。
- 未追跡の `docs/investigations/2026-10-07-akapen-reverse-engineering/` と `scripts/_jarvis-voice-settings.assembly.json` には触れず、`git add` は必ずファイル名を指定する。
- このリポジトリは公開。`../my-jarvis` は読むだけで、中身をテスト入力・文書・コミット・PR 本文に写さない。

**テストの走らせ方**（以下 `T`）:

```bash
cd skills/visual-explain/scripts
T() { uv run --no-project --python /usr/bin/python3 --with pytest --with pytest-xdist python -m pytest -q "$@"; }
T tests -n auto & bash check.sh --selftest & wait
```

着手時の基準値: `1704 passed, 230 subtests passed` / `selftest: 38 passed, 0 failed`。各タスクの終わりに、全テストと selftest が失敗0であることを確かめてからコミットする。

## Review Focus

1. **段階1で作った資料が、段階2のあと `check.sh` に落ちる** → 落ちない。Task 1。
2. **箱の間が狭い所に、長い線のラベルを置く**（隣どうしの箱の間は 60px）→ 線や箱に重ねず、別の道を通すか、短くするよう返す。Task 6。
3. **行と列が同じ名前、同じ名前の行が2つ** → 強調の行き先が曖昧にならず、重複として止まる。Task 3。
4. **6段の chevron に、12字の「次へ渡すもの」が並ぶ** → 隣と重ならない。Task 4。
5. **問いカードの小図をスマホで開く** → 文字が縮まず、枠の中だけが横に動く。Task 7。

## File Structure

| ファイル（`skills/visual-explain/` から） | 責任 |
|---|---|
| `assets/components/figure-v3-2.css`（新規） | 段階2の図と小図の見た目 |
| `scripts/ve_components/figures/routing.py`（新規） | 経路の候補を選び、ラベルを置き、やり直す（flow と grid が共有） |
| `scripts/ve_components/figures/reader.py`（新規） | `validation.py` から取り出す `_Reader` と上限の定数 |
| `scripts/ve_components/figures/forms.py`（新規） | 段階2の4図の IR の契約 |
| `scripts/ve_components/figures/matrix.py` / `chevron.py` / `tree.py` / `grid.py`（新規） | IR → 場面 |
| `figures/model.py` / `scene.py` / `render.py` / `checks.py` / `flow.py`（変更） | 部品の追加と共有 |
| `registry.py` / `validation.py` / `checker.py` / `assembly.py` / `document_sections.py` / `repetition.py` / `text_gate.py`（変更） | 既存の流れへの接続 |

---

### Task 1: 部品と見た目の土台

**Files:**
- Create: `assets/components/figure-v3-2.css`
- Modify: `assets/components/registry.json`, `registry.py`, `checker.py:1069`, `figures/scene.py`, `figures/render.py`, `figures/checks.py`
- Test: `scripts/tests/test_figure_scene.py`, `test_figure_render.py`, `test_figure_checks.py`, `figure-phase1-doc.html`（新規。着手時のコードで `figure-valid-mixed.json` から作った完成 HTML）

**Interfaces（Produces）:**
- `Box` に `shape: str = "rect"`（`rect` / `arrow` / `arrow-first`）。`arrow` は左に20pxの切れ込み、右に20pxの先を持つ `<polygon class="ve-fig-box">` で描き、`rect` は外接する四角のまま。
- `Line` に `key: bool = False`（太さ4px。`data-ve-key="true"`）。`RELATIONS` に `"split"`（分かれる。実線、矢じりなし）。
- `Scene` に `shades: tuple[Bar, ...] = ()`（文字を上に載せてよい面。役割は `highlight` / `region`。`ve-fig-shade-<役割>`）と `discs: tuple[Disc, ...] = ()`。`Disc(n: int, x: int, y: int)` は半径11の番号の丸で、`<g data-ve-disc="n"><circle class="ve-fig-disc" …><text …></g>`。
- `Registry.figure_styles: tuple[AssetDefinition, ...]`（`registry.json` の `figureStyles` 配列。先頭が段階1の CSS）。`figureStyle` は廃止する。`checker` は、どれかの id と digest に合えば受け入れる。
- `render.style_assets(registry: Registry, form: str) -> tuple[AssetRef, ...]`: 段階1の3図は先頭の1つだけ、段階2の図と小図は2つとも。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_a_phase_1_document_still_passes(self):
    self.assertEqual(check((TESTS / "figure-phase1-doc.html").read_text("utf-8")), [])

def test_phase_1_forms_do_not_carry_the_new_stylesheet(self):
    self.assertEqual([ref.asset.id for ref in style_assets(REGISTRY, "flow")], ["figure-v3.css"])
    self.assertEqual([ref.asset.id for ref in style_assets(REGISTRY, "matrix")], ["figure-v3.css", "figure-v3-2.css"])

def test_the_phase_1_stylesheet_is_frozen(self):
    self.assertEqual(sha256((COMPONENTS / "figure-v3.css").read_bytes()).hexdigest(),
                     "025efde7d7737bf6ace06d46cd2e37911f2d49199152b471743dd994ab1b14a2")
```

ほかに、`test_a_line_may_end_on_an_arrow_shaped_box`（外接する四角の上辺に届く線が、描画後の `check_figures` でも合格）、`test_a_split_line_needs_no_arrowhead`、`test_a_disc_may_not_cover_text_or_a_line`（`番号 1 の丸が` で始まる診断）、`test_text_may_stand_on_a_shade`、`test_a_shade_outside_the_scene_is_refused`、`test_an_unknown_circle_attribute_is_refused`。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_scene.py tests/test_figure_render.py tests/test_figure_checks.py`
- [ ] **Step 3: 実装する。** `checks.py` は `circle` と箱の中の `polygon` を読めるようにし、`polygon` の箱は外接する四角として扱う。矢じりを求めないのは `support` と `split`。CSS の値は見本に合わせる: 強調の面は `--dg-primary-light` の38%、`soft` の箱は `--dg-primary-light` の面に `--text`、番号の丸は `--accent-strong` の面に `--bg`、囲みは `--dg-line` の点線、線のラベルと囲みの名前には `paint-order: stroke` で `--bg` の縁を5px付ける
- [ ] **Step 4: 通ることを確かめる**（全テストと selftest も）
- [ ] **Step 5: コミット** — `feat(ve): add the shared parts for the phase 2 figures`

---

### Task 2: 経路探しを流れ図から取り出す

**Files:**
- Create: `figures/routing.py`, `scripts/tests/test_figure_routing.py`
- Modify: `figures/flow.py`

**Interfaces（Produces）:**

```python
@dataclass(frozen=True)
class Wire:                      # one line to draw
    id: str; source: str; target: str; relation: str; label: str
    span: int                    # shorter wires are routed first

@dataclass(frozen=True)
class Board:                     # what routes must respect
    rects: dict[str, Rect]
    width: int
    height: int
    written: frozenset[tuple[str, str]]
    blocked: tuple[Rect, ...] = ()       # lines and labels stay out (number discs)

Candidates = Callable[[Wire, Sequence[Line]], Iterator[Sequence[Point]]]

def connect(wires: Sequence[Wire], board: Board, fixed: Sequence[Label],
            candidates: Candidates, advice: str) -> tuple[list[Line], list[Label]] | list[str]
```

`connect` は今の `_connect` / `_connect_once` / `_route` / `_fits` / `_place_label` / `_in_the_way` のふるまいをそのまま持つ。`flow.py` に残すのは、列・行・通り道の計算と候補の順番だけ。

- [ ] **Step 1: 今の結果を固定するテストを書き、変更前のコードで通す。** `test_flow_scenes_do_not_change`: `figure-trial-flows.json` の4件、`figure-limit-flow-*.json` の3件、合流つきランダム500件（既存テストの生成器と seed 11）について、`repr(layout_flow(figure))` をつないだ SHA-256 を定数と比べる
- [ ] **Step 2: `routing.py` へ移し、同じテストが通ることを確かめる**（定数は変えない）
- [ ] **Step 3: `test_wires_stay_out_of_blocked_places`** — 2つの箱の間に `blocked` を置くと、線もラベルもそこを通らない
- [ ] **Step 4: コミット** — `refactor(ve): share the line router between figures`

---

### Task 3: matrix

**Files:**
- Create: `figures/reader.py`, `figures/forms.py`, `figures/matrix.py`, `scripts/tests/test_figure_matrix.py`
- Modify: `figures/model.py`（`FORMS` に `"matrix"`）, `figures/validation.py`, `figures/render.py`, `repetition.py:113`, `references/assembly.schema.json`, `tests/figure_ir.py`（`matrix_section()`）

**IR:**

```json
{ "kind": "figure", "form": "matrix", "id": "sec-modes", "certainty": "confirmed",
  "claim": "「危険を許す」だけが、取り消しにくい操作も聞かずに進める",
  "matrix": {
    "rowAxis": "操作",
    "columns": ["ふだん", "危険を許す"],
    "rows": [
      {"name": "読むだけ", "cells": [{"mark": "yes", "text": "通す"}, {"mark": "yes", "text": "通す"}]},
      {"name": "取り消しにくい操作", "cells": [{"mark": "partial", "text": "毎回聞く", "note": "覚えない"}, {"mark": "yes", "text": "通す"}]}
    ],
    "highlight": {"column": "危険を許す"} } }
```

- セルは次の3つのどれか。文字列（30字以内）／ `{"mark": "yes"|"partial"|"no", "text": 12字以内, "note"?: 20字以内}` ／ `{"level": 1|2|3, "text": 12字以内, "note"?: 20字以内}`（大小）。`text` は必須で、記号だけのセルは書けない。
- `rowAxis`（8字以内）は必須で、左上に出す。
- `highlight` は必須。`{"column": 列名}` / `{"row": 行名}` / `"none"` のどれか。ないときの診断: `結論に当たる行か列を highlight に書いてください。どれも同じ重さなら "none" と書いてください`。
- 行名どうし・列名どうしの重複は止める。

**Interfaces（Produces）:** `MatrixCell(text, note, mark, level)`、`MatrixRow(name, cells)`、`MatrixFigure(row_axis, columns, rows, highlight: tuple[str, int] | None)`（`("row", 0)` など）、`forms.read_matrix(raw: dict, read: Reader) -> MatrixFigure`、`layout_matrix(figure) -> tuple[Scene, ...] | list[str]`（`(wide, narrow)`）。

**配置（wide）:** 行名の欄 230px、残りを列で等分。見出し行 56px、本文の行は `max(64, 文字の行数 × 19 + 24)`。セルの文字は左から20px、15px、3行まで。記号は ○ / △ / ×（26px、`mark-yes` / `mark-partial` / `mark-no`）で、その右36pxから `text`（16px 太字）、下に `note`（13px、2行まで）。大小は幅6pxの棒3本（高さ 8 / 14 / 20）のうち `level` 本を濃く、残りを薄く塗る（`Bar`、役割 `level-on` / `level-off`）。強調する列は見出しを濃紺の箱、列全体を `highlight` の面にする。行も同じで、行名が濃紺の箱になる。
**（narrow）:** 行ごとに、行名、続いて列ごとに列名（13px）と中身を縦に積む。強調は wide と同じ相手に付ける。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_highlighted_column_is_one_shade_from_top_to_bottom(self):
    wide, _ = layout_matrix(COLUMN_HIGHLIGHT)
    (shade,) = wide.shades
    self.assertEqual((shade.role, shade.rect.y0, shade.rect.y1), ("highlight", 0, wide.height))

def test_highlight_none_draws_no_shade(self): ...            # shades == () and no box
def test_seven_rows_of_short_cells_fit_in_520px(self): ...
def test_four_columns_of_30_characters_wrap_and_stay_apart(self): ...   # check_scene == [] in both scenes
```

IR の側: `test_highlight_is_required`、`test_highlight_must_name_a_row_or_a_column`、`test_duplicate_names_are_refused`、`test_a_mark_without_words_is_refused`、`test_a_row_with_a_missing_cell_is_refused`（`行 '…' のセルが2個です（列は3つ）`）、`test_one_column_is_sent_to_points`（1列なら `points` を勧める）、`test_level_must_be_1_to_3`、`test_a_list_cell_is_sent_to_details`（配列のセル）。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_matrix.py`
- [ ] **Step 3: 実装する。** 読み上げ用の一覧は `取り消しにくい操作 / ふだん: 毎回聞く（一部・覚えない）` の形。記号は 可 / 一部 / 不可、大小は 小 / 中 / 大 の言葉にする
- [ ] **Step 4: @2 の matrix を CLI で作っていた既存テストを直す。** `FORMS` に入ると新しい資料では断られるので、`test_flow_renderer.py` の `build_old_document` を `tests/figure_doc.py` へ移して使う。テストが守っている内容は減らさない
- [ ] **Step 5: 全テストと selftest を通し、コミット** — `feat(ve): draw matrix figures with a highlighted conclusion`

---

### Task 4: chevron

**Files:**
- Create: `figures/chevron.py`, `scripts/tests/test_figure_chevron.py`
- Modify: Task 3 と同じ接続先

**IR:** `"chevron": {"steps": [{"name": 12字, "note": 1文30字, "handsOver"?: 12字}], "loop"?: "戻る条件（12字以内）"}`。`loop` は最後の段から最初の段へ戻る線になる。最後の段の `handsOver` は断る（`最後の段には次がないので、handsOver は書けません`）。

**Interfaces（Produces）:** `ChevronStep(id, name, note, hands_over)`、`ChevronFigure(steps, loop: str)`、`forms.read_chevron`、`layout_chevron -> (wide, narrow)`。

**配置（wide）:** 1段の幅は `1080 // 段数`、隣との間は6px、高さ64px。名前は切れ込みと先を除いた幅に2行まで。矢羽の下に、継ぎ目から16pxの短い縦線と「渡す: …」（13px）、その下に説明（15px、3行まで）。「渡す: …」が1段の幅より広いものが1つでもあれば、すべて「渡す」と中身の2行にする。戻る線は最後の段の上辺の中央から上へ出て、最初の段の上辺の中央へ矢じりで入り、条件を線の上に置く（`relation="back"`）。
**（narrow）:** 段を縦に積む。箱は四角で全幅、下に説明、段の間は `next` の下向きの線と「渡す: …」。戻る線は左の端を通って最初の箱の左辺へ入り、条件は最後の説明の下に「戻る: …」と書く。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_the_loop_reaches_both_boxes(self):
    for scene in layout_chevron(LOOP):
        (back,) = [line for line in scene.lines if line.relation == "back"]
        self.assertEqual((back.source, back.target), ("step-5", "step-1"))
        self.assertEqual(check_scene(scene), [])

def test_six_steps_with_full_length_handovers_do_not_touch(self):
    self.assertEqual([check_scene(scene) for scene in layout_chevron(SIX_FULL)], [[], []])
```

ほかに `test_no_loop_leaves_no_room_above`、`test_last_step_cannot_hand_over`、`test_seven_steps_are_refused`、`test_a_long_latin_name_is_refused`。

- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、@2 の chevron を CLI で作る既存テストを Task 3 と同じ方法で直す**
- [ ] **Step 4: 全テストと selftest を通し、コミット** — `feat(ve): draw chevron figures with a loop that arrives`

---

### Task 5: logic-tree

**Files:**
- Create: `figures/tree.py`, `scripts/tests/test_figure_tree.py`
- Modify: Task 3 と同じ接続先

**IR:** `"logic-tree": {"root": 12字, "branches": [{"name": 12字, "leaves": [30字以内の文を1〜2件], "key"?: 12字}]}`。`key` は強調する枝にだけ書き、値が枝の上に出る（例 `いちばん効く`）。2つ以上の枝に書いたら止める。

**Interfaces（Produces）:** `TreeBranch(id, name, leaves, key)`、`TreeFigure(root, branches)`、`forms.read_tree`、`layout_tree -> (wide, narrow)`。

**配置（wide）:** 根の箱 x 0〜220、枝の箱 x 300〜530（高さ56px）、葉の箱（役割 `leaf`、塗りなし）x 600〜1080。枝1つに100px。葉が2件なら上下22pxずつ離す。線は `relation="split"` で、根の右辺の中央から x 260 の幹を通って枝の左辺へ、枝の右辺から x 565 を通って葉の左辺へ。強調する枝は箱が `item`、線と葉までの線が `key=True`。ほかの枝は `soft`。`key` がどこにもなければ、すべて `item`。
**（narrow）:** 段階1の evidence-map と同じ形。根を上に全幅、x 12 の幹から各枝へ入れ、葉は枝の下に文字で置く。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_every_branch_and_leaf_is_joined(self):
    wide, _ = layout_tree(FOUR_BY_TWO)
    self.assertEqual({line.target for line in wide.lines}, {box.id for box in wide.boxes} - {"root"})
    self.assertEqual(check_scene(wide), [])

def test_only_the_key_branch_stands_out(self):
    wide, _ = layout_tree(KEY_ON_SECOND)
    self.assertEqual({line.target for line in wide.lines if line.key}, {"branch-2", "branch-2-leaf-1", "branch-2-leaf-2"})
```

ほかに `test_two_keys_are_refused`、`test_a_branch_without_a_leaf_is_refused`、`test_five_branches_are_refused`、`test_the_key_label_does_not_touch_the_row_above`。

- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、@2 の logic-tree を CLI で作る既存テストを直す**
- [ ] **Step 4: 全テストと selftest を通し、コミット** — `feat(ve): draw logic trees whose lines all connect`

---

### Task 6: grid-diagram と全体図の番号

**Files:**
- Create: `figures/grid.py`, `scripts/tests/test_figure_grid.py`
- Modify: Task 3 と同じ接続先、`validation.py:3162`（`_validate_grid_markers`）

**IR:**

```json
"grid-diagram": {
  "nodes": [{"id": "ear", "name": "耳", "cell": [2, 1], "tone": "primary"}, {"id": "stt", "name": "文字起こし", "cell": [3, 1]}],
  "edges": [{"from": "ear", "to": "stt", "label": "録音"}],
  "regions": [{"name": "手元の端末", "from": [1, 1], "to": [2, 3]}],
  "markers": [{"n": 1, "target": "ear"}] }
```

- 格子の大きさは書かせない。箱と囲みの最大の列・行から決める。`span` は `[幅, 高さ]`、`tone` は `base`（既定）/ `primary` / `warning`。
- 線の `kind` は `next`（既定）/ `back`。`back` は `label` 必須。同じ2つの箱の間では、逆向きが `back` のときだけ往復を許す。
- 囲みどうしの重なり、箱が囲みの境をまたぐこと、同じマスの取り合いは止める。判定は `grid_layout.node_cells` / `region_cells` を使う。
- `markers` は全体図にだけ書け、`first-screen.overview.markers` と同じ番号をすべて持つ。診断文は @2 と同じ。

**Interfaces（Produces）:** `GridFigure(cols, rows, nodes: tuple[GridNode, ...], regions: tuple[GridRegion, ...], edges: tuple[FlowEdge, ...], markers: tuple[GridMarker, ...])`（`GridNode` / `GridRegion` / `GridMarker` は `ve_components.model` の型）、`forms.read_grid(raw, read, *, thumb: bool = False) -> GridFigure`、`layout_grid(figure) -> tuple[Scene] | list[str]`（wide だけ。狭い画面は flow と同じく枠の中で横に動かす）、`grid_scene(figure, *, thumb: bool = False) -> Scene | list[str]`。

**配置:** 列の幅は `min(216, 1080 // 列数)` で、全体を中央に寄せる。行の高さ104px。箱は幅が列の幅−60、高さ56px、文字15pxで2行まで。`span` があれば、またぐマスの分だけ広げる。囲みがある図では、箱を下へ10pxずらして囲みの名前（13px）の場所をあける。番号の丸は箱の左上の角に置き、`Board.blocked` に入れる。

**線の候補の順番:** まっすぐ → 1回曲がる → 行か列の間の通り道を使って2〜3回曲がる。それぞれ、箱の辺の中央、中央から±16pxの順に試す。同じ条件なら、横切る線が少ないものを先にする。選び方・ラベル・やり直しは `routing.connect` に任せる。線は囲みの枠を横切ってよいが、囲みの名前には重ねない。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_the_map_from_the_sample_is_clean(self):     # 5x3, 9 nodes, 9 edges, 3 regions, 4 markers, one back line
    (scene,) = layout_grid(EAR_MAP)
    self.assertEqual(check_scene(scene), [])
    self.assertEqual({line.id for line in scene.lines}, {edge.id for edge in EAR_MAP.edges})

def test_a_latin_word_is_never_cut(self):            # spec 1: 「3条件のAND確認」
    (scene,) = layout_grid(AND_CHECK)
    self.assertTrue(any("AND" in line for box in scene.boxes for line in box.lines))

def test_random_grids_are_drawn_clean_or_refused(self):
    # 300 grids within the limits, 3-12 nodes, joins and one or two back lines, seed 20261229
    ...  # every drawn scene: check_scene == [] and unwritten_ways == []; drawn >= 240
```

ほかに `test_a_long_label_between_neighbours_is_routed_or_refused`（60px の間に12字。重なる図を返さない）、`test_a_way_back_beside_its_way_out_is_not_merged`、`test_six_by_five_fits_in_520px`、`test_markers_outside_the_overview_are_refused`、`test_overview_markers_must_match`、`test_a_node_across_a_region_border_is_refused`。

- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、@2 の grid-diagram を CLI で作る既存テストを直す**
- [ ] **Step 4: 過去の図で確かめる。** このリポジトリと `../my-jarvis` の `.visual-explain/*.assembly.json` にある grid-diagram を、使い捨てのスクリプトで新しい形へ機械的に写し（`label` → `name`、名前は12字で切る）、描けた数を数える。24点のうち20点以上が描けること。描けないものは理由を分類し、経路の都合なら候補を足す。スクリプトも中身もコミットせず、PR には数だけを書く
- [ ] **Step 5: 全テストと selftest を通し、コミット** — `feat(ve): route grid diagrams on the shared foundation`

---

### Task 7: 問いカードの小図

**Files:**
- Modify: `validation.py:3286`, `model.py:563`, `document_sections.py:231`, `assembly.py:425`, `checker.py:2090`, `figures/checks.py`, `text_gate.py`, `references/assembly.schema.json`
- Test: `scripts/tests/test_figure_thumbs.py`

**Interfaces:**
- 選択肢の `figure` は Task 6 の IR から `markers` を除いた形（3×3 以内、箱 1〜9）。`nodes` に `label` を使う @2 の形も読めるままにし、`text_gate.check_new_document` が新しい資料でだけ断る（`visual-stage` は除く）。診断: `選択肢の図は新しい書き方に変わりました。grid と id 付きの線をやめ、nodes の label を name にしてください`。
- Produces: `render.render_thumb(figure: GridFigure, *, id_base: str, label: str) -> str`。`<figure data-ve-figure="grid-diagram" data-ve-thumb …>` の中に `ve-fig-scroll`、SVG（id `<id_base>-svg`、class `ve-fig-thumb`）、読み上げ用の一覧。大きさは 1マス 216×72px、箱の高さ52px。
- `checks.check_thumb(markup: str, id_prefix: str) -> list[Diagnostic]`: 節の図と同じ読み取りと線の検査を、小図の大きさ（幅 648px 以内、高さ 216px 以内）で行う。`_validate_ask_thumbnails` は `data-ve-figure` の有無で @2 と @3 を見分ける。

- [ ] **Step 1: 失敗するテストを書く** — `test_new_thumbs_pass_the_document_check`、`test_old_thumbs_in_a_new_document_are_refused`、`test_an_existing_document_with_old_thumbs_still_passes`、`test_a_thumb_with_a_broken_line_is_refused`（完成 HTML の座標を1つずらす）、`test_a_thumb_outside_a_decision_is_refused`、`test_all_options_or_none_carry_a_picture`、`test_thumb_text_is_not_counted_as_prose`、`test_thumbs_keep_their_size_on_a_phone`（CSS の `min-width` が SVG の幅と同じで、縮まない）
- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装する。** 回収パネルの digest と、コピーされる固定形は変えない（既存テストがそのまま通ること）
- [ ] **Step 4: 全テストと selftest を通し、コミット** — `feat(ve): draw option pictures on the shared foundation`

---

### Task 8: 関門の取りこぼし

**Files:** Modify `text_gate.py`（`_name_and_note`）、Test `test_text_gate.py`

- [ ] **Step 1: 失敗するテストを書く** — `手順2：3回確認する` と `案1：2週間で終える` は「名前：説明」と数える。`10:30 に開始`、`比率 3:1 で配る`、`10：30 に開始`、`会議は10：30に始まる`、`比率は3：1で配る`、`https://x.y` は数えない
- [ ] **Step 2: 実装する。** 半角 `:` は、今までどおり前後とも数字なら対象外。全角 `：` で前後とも数字のときは、「前の文字がすべて数字」か「後ろの数字の並びのすぐ次が、文末・空白・`に から まで の で 〜 、 。` のどれか」なら対象外、それ以外（`3回`、`2週間` など）は「名前：説明」
- [ ] **Step 3: 通ることを確かめ、コミット** — `fix(ve): catch names ending in a number before a number`

---

### Task 9: スキル文書と見本

**Files:** `SKILL.md`、`references/patterns.md`、`references/design-system.md`、リポジトリの `CLAUDE.md`、`examples/example-proposal.assembly.json` と `.html`

- [ ] **Step 1: `patterns.md`。** 先頭の表で4図の書き方を `kind: "figure"` に直し、4図の最小の例を Task 3〜6 の IR で足す。matrix の書き分け（可否は `mark`、大小は `level`、文章は文字列）、`highlight` の決め方、確度が混ざるときはセルの文に「（推論）」と書くことを示す。1項目に複数の内容があるときに勧めていた「見出しなしマトリックス」はやめ、`details` か図を分ける案内にする。古い書き方には、段階1と同じ注記を付ける
- [ ] **Step 2: `SKILL.md` / `design-system.md` / `CLAUDE.md`。** 上限の表、`kind` の説明、2つ目の CSS、`routing.py`、問いカードの小図を実装に合わせる
- [ ] **Step 3: 同梱の見本。** 全体図と選択肢の小図を新しい書き方に直して再ビルドし、`check.sh` に通す
- [ ] **Step 4: `patterns.md` の例がすべてビルドできることを確かめる既存のテストに、4図の例を含める**
- [ ] **Step 5: コミット** — `docs(ve): document the phase 2 figures`

---

### Task 10: 完了の確かめ（spec §14 のうち段階2の分）

- [ ] **Step 1: 崩れの再現入力。** spec §1 のうち chevron の循環、logic-tree の途切れ、grid-diagram の「A / ND」を `test_figure_limits.py` に足し、`check_scene` と描画測定が0件であることを確かめる
- [ ] **Step 2: 上限の入力。** 4図 × 最小・上限いっぱい・長い英単語の12件を足し、ビルドの成功か、直し方つきの診断に固定する。描けたものを幅 1280 と 390、明暗で撮り、すべて目で確認する。見本と並べて、違う所があれば直すか理由を書く
- [ ] **Step 3: 過去の資料3件を作り直す。** 段階1で作った `.visual-explain/2026-12-28-remake-*.assembly.json` の、残っている @2 の matrix / chevron / grid-diagram を新しい図に直し、`2026-12-29-phase2-<元の slug>.html` として出す。段階1の3件は上書きしない
- [ ] **Step 4: 性能の低いモデルでの確認。** Haiku のサブエージェント3つに、同じ元資料（4図のうち3つ以上が合う内容。my-jarvis 以外の一般的な題材で書き下ろす）と更新後の `SKILL.md` だけを渡す。3回とも、診断を受けた直しが3回以内で完成し、崩れがないこと。失敗したら診断か `patterns.md` を直して、3回ともやり直す。**このあと配置や診断を変えたら、もう一度3回やり直す**
- [ ] **Step 5: 最終確認。** 全テスト（Chrome なし・あり）、selftest。このリポジトリと `../my-jarvis` の生成済み HTML（段階1の3件を含む）の `check.sh` の結果が、着手前のコミットと今で同じこと
- [ ] **Step 6: コミット** — `test(ve): pin the phase 2 limits and past breakages`
- [ ] **Step 7: PR を作る。** `feat/diagram-phase2` を push し、`main` 向けの PR を作る。本文は、変わったこと、確かめた結果（件数、できなかったこと）、自分で決めたこと、作り直した3件の場所。**本人の納得を得るまで段階3へ進まない**

## 段階2に入れないもの

bars・kpi・slope・waterfall・stairs・pyramid の作り直し（段階3）、「場合を選ぶ」「順に現れる」「見せる」（段階4）。`points` / `enumeration` で一部の項目だけに数値があるときの空きは、承認された見た目のまま変えない。
