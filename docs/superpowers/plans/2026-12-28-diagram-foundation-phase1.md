# 作図の土台と最初の3つの図（段階1）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** flow / evidence-map / enumeration と `points` を、位置をビルドが計算する共通の土台で描き、崩れた図と「何となく文字のまま」の節を書き出し前に止める。

**Architecture:** 新しい図は `kind: "figure"` という別経路で受け、既存の canonical（@2）経路には手を入れない。`ve_components/figures/` が「意味（IR）→ 場面（箱・線・文字の整数座標）→ 計算の検査 → SVG」を一方向に行い、広い画面用と狭い画面用の2つの場面を同じ部品で作る。新しい資料だけに掛ける検査（文字のままの理由、@2 の廃止、Chrome での描画測定）は `build_to_path` に置き、`build_document` は今までどおり純粋な変換に保つ。

**Tech Stack:** Python 3 標準ライブラリのみ、bash、測定用の素の JavaScript。pytest は開発時だけ。Chrome は「あれば使う」。

**Spec:** `docs/superpowers/specs/2026-12-28-diagram-foundation-design.md`（§6〜§8、§10、§11 段階1、§12〜§14）。食い違ったら spec が正。

## Global Constraints

- 外部依存を足さない（Playwright / Selenium / Puppeteer / jsdom / npm / pip）。Chrome がない・起動しない・時間切れなら、**何も表示せずに飛ばす**。
- 自動テストは Chrome なしで通る。Chrome を使うテストは、Chrome があるときだけ走る。
- 配色は既存トークン（`--dg-*` など）と、それを薄めた色だけ。
- `assets/components/*.css` の既存ファイルと digest、`skeleton-v1〜v4` は1バイトも変えない。生成済みの v1〜v4 の資料は合格し続ける。
- 上限: `claim` 40字、箱の中 12字、説明 30字（1文）、項目 6、flow は 6列・12箱・4行、evidence-map の根拠 4件、`details` 2件、図の高さ 520px（幅 1080px のとき）。超えたら切り詰めず、縮めず、止めて直し方を返す。
- 線は直角。`next` / `branch` / `support` は実線、`back` は `--dg-negative` の破線で条件のラベル必須。根拠図の枝だけは確度に従う（confirmed 実線 / inferred 破線 / unverified 点線）。
- 座標は整数。JavaScript なしで図の全体が読める。段階1では動きを入れない。
- 関係を散文から推測しない。
- コードのコメントと docstring は英語、診断とスキル文書は日本語。コミットは conventional commits ＋ `(ve)`。push と PR の作成は Task 10 が終わってから1回だけ行い、マージは実装担当が行わない。
- 未追跡の `docs/investigations/2026-10-07-akapen-reverse-engineering/` と `scripts/_jarvis-voice-settings.assembly.json` には触れず、`git add` は必ずファイル名を指定する。

**テストの走らせ方**（この PC の `python3` には pytest がないため、使い捨ての環境で走らせる。以下 `T` と書く）:

```bash
cd skills/visual-explain/scripts
T() { uv run --no-project --python /usr/bin/python3 --with pytest --with pytest-xdist python -m pytest -q "$@"; }
T tests -n auto && bash check.sh --selftest
```

着手時の基準値: `1491 passed, 168 subtests passed` / `selftest: 38 passed, 0 failed`（HEAD `e14418a`）。各タスクの終わりに、全テストと selftest が失敗0であることを確かめてからコミットする。

## Review Focus

1. **長い英単語が箱に入らない**（`DEPLOYMENTS` は12字以内でも、箱の幅を超える）→ 単語の途中で折らず、「入らない」と返して止まる。Task 2。
2. **戻る線が2本、同じ箱へ向かう** → 線が重なって1本に見えることがなく、どちらのラベルも読める。Task 4。
3. **値が0の棒、前後とも0の比較** → ゼロ除算で落ちず、長さ0の棒と数値が出る。Task 5。
4. **コロンが「名前：説明」ではない箇条書き**（`10:30 に開始`、`https://…`）→ `points` を求めて止めない。Task 7。
5. **Chrome はあるが固まる、または壊れた出力を返す** → 時間切れ後に黙って飛ばし、一時ファイルも子プロセスも残さない。Task 8。

## File Structure

| ファイル（`skills/visual-explain/` から） | 責任 |
|---|---|
| `assets/skeleton.html`（v5）/ `assets/skeleton-v4.html`（凍結） | 1080px の幅、見出し、改行 |
| `assets/components/figure-v3.css`（新規） | 新しい図の見た目すべて |
| `scripts/ve_components/figures/model.py`（新規） | 図の IR の型 |
| `scripts/ve_components/figures/validation.py`（新規） | IR の契約（字数・件数・参照） |
| `scripts/ve_components/figures/text.py`（新規） | 文字幅の見積もりと改行 |
| `scripts/ve_components/figures/scene.py`（新規） | 場面の型と `check_scene` |
| `scripts/ve_components/figures/flow.py` / `evidence.py` / `enumeration.py`（新規） | IR → 場面 |
| `scripts/ve_components/figures/render.py`（新規） | 場面 → SVG、節の HTML |
| `scripts/ve_components/figures/checks.py`（新規） | 完成 HTML だけを見る検査 |
| `scripts/ve_components/text_gate.py`（新規） | 図にするか、理由を書く |
| `scripts/ve_components/render_probe.py` / `render_probe.js`（新規） | Chrome での描画測定 |
| `validation.py` / `model.py` / `assembly.py` / `registry.py` / `checker.py` / `metrics.py` / `repetition.py` / `build_explainer.py`（変更） | 新しい節を既存の流れにつなぐ |

---

### Task 1: skeleton v5（幅・見出し）と v4 の凍結

**Files:**
- Create: `assets/skeleton-v4.html`（現在の `skeleton.html` のバイト単位の複製）
- Modify: `assets/skeleton.html`, `scripts/ve_components/skeletons.py:13`
- Test: `scripts/tests/test_skeleton_versions.py`, `scripts/tests/test_skeleton_audit.py`

**Interfaces:**
- Produces: `LATEST_SKELETON_VERSION = 5`、CSS 変数 `--w-narrative: 67.5rem`（root 16px で 1080px）

- [ ] **Step 1: 失敗するテストを書く**

`test_skeleton_versions.py` の版の期待値を 5 にし、`FROZEN_SHA256` に `skeleton-v4.html` を足す（値は着手時の `sha256sum assets/skeleton.html`）。`test_skeleton_audit.py` に次を足し、v4 の二層幅を前提にした既存の期待値を v5 に合わせる。

```python
class SkeletonV5WidthTest(unittest.TestCase):
    def test_body_and_figures_share_1080px(self):
        self.assertIn('data-ve-skeleton="5"', SKELETON)
        self.assertIn("--w-narrative: 67.5rem;", SKELETON)
        self.assertRegex(SKELETON, r"html \{[^}]*font-size: 1rem;")

    def test_figures_no_longer_stick_out_of_the_column(self):
        self.assertNotIn("(100vw - 60rem) / 2", SKELETON)

    def test_words_break_only_when_they_cannot_fit(self):
        self.assertRegex(SKELETON, r"body \{[^}]*overflow-wrap: break-word;")
        self.assertRegex(SKELETON, r"h2 \{[^}]*text-wrap: balance;")
```

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_skeleton_versions.py tests/test_skeleton_audit.py` → 版と幅の期待値で FAIL
- [ ] **Step 3: v4 を複製して凍結し、v5 を作る。** 変えるのは上のテストの点（版・幅・root の文字サイズ・改行・見出し）と、張り出しの `@media (min-width: 60rem)` ブロックの削除だけ。`main` の `width` の式は変えない（`document_checks.py:1665` が文字列で照合している）
- [ ] **Step 4: 全テストと selftest が通ることを確かめる**
- [ ] **Step 5: コミット** — `feat(ve): widen the page to 1080px in skeleton v5 and freeze v4`

---

### Task 2: 文字幅と「場面」の検査

**Files:**
- Create: `scripts/ve_components/figures/__init__.py`, `figures/text.py`, `figures/scene.py`
- Test: `scripts/tests/test_figure_text.py`, `scripts/tests/test_figure_scene.py`

**Interfaces:**
- Consumes: `grid_layout.Rect`
- Produces:

```python
# text.py
def text_width(text: str, font: int, *, bold: bool = False) -> int: ...
def wrap_text(text: str, max_width: int, font: int, *, max_lines: int, bold: bool = False) -> tuple[str, ...] | None: ...

# scene.py
@dataclass(frozen=True)
class Box:
    id: str; rect: Rect; role: str; label: str; lines: tuple[str, ...]; font: int; semantic: bool = True
@dataclass(frozen=True)
class Label:
    text: str; x: int; y: int; anchor: str; font: int; role: str; bold: bool = False   # y = baseline
@dataclass(frozen=True)
class Line:
    id: str; source: str; target: str; relation: str          # next | branch | back | support
    points: tuple[tuple[int, int], ...]; stem: int = 0        # leading points drawn as the shared solid stem
    certainty: str | None = None; arrow: bool = True
@dataclass(frozen=True)
class Bar:
    rect: Rect; role: str                                     # base | current | range
@dataclass(frozen=True)
class Scene:
    viewport: str; width: int; height: int                    # viewport: "wide" | "narrow"
    boxes: tuple[Box, ...]; lines: tuple[Line, ...]; labels: tuple[Label, ...]; bars: tuple[Bar, ...] = ()
    bands: tuple[Rect, ...] = ()                              # lane backgrounds, exempt from overlap checks
WIDE_W = 1080; NARROW_W = 358; MAX_HEIGHT = 520; ARROW = 10
def segment_hits(a, b, rect: Rect) -> bool: ...
def label_rect(label: Label) -> Rect: ...
def check_scene(scene: Scene) -> list[str]: ...
```

幅の見積もりは安全側に取る。東アジア幅 W / F / A は 1.0em、空白と `iIl.,:;'|!` は 0.35em、大文字は 0.75em、`WMmw@%` は 0.95em、残りの ASCII は 0.62em、太字は 1.05 倍、端数は切り上げ。改行位置は、全角の字の間・空白・`-` と `/` の後ろだけ。`、。，．」』）` を行頭に置かない。

- [ ] **Step 1: 失敗するテストを書く**

```python
class WrapTest(unittest.TestCase):
    def test_never_breaks_inside_a_latin_word(self):
        self.assertEqual(wrap_text("3条件のAND確認", 80, 15, max_lines=2), ("3条件の", "AND確認"))

    def test_a_word_wider_than_the_box_is_refused(self):
        self.assertIsNone(wrap_text("Authorization", 60, 15, max_lines=2))

    def test_no_line_starts_with_closing_punctuation(self):
        for line in wrap_text("検査に落ちたら、直して戻す。", 105, 15, max_lines=3)[1:]:
            self.assertNotIn(line[0], "、。，．」』）")
```

`test_figure_scene.py` は、箱2つと線1本の正しい場面を作る補助 `scene(**changes)` を置き、次を1件ずつ確かめる。

| テスト名 | 崩し方 | 期待する文言の一部 |
|---|---|---|
| `test_clean_scene_has_no_message` | なし | 空のリスト |
| `test_line_must_touch_both_boxes` | 始点を箱の縁から 4px 離す | `線 'e1' の始点が箱 'a' の縁に届いていません` |
| `test_line_must_not_run_inside_its_box` | 始点を箱の内側に置く | 同上 |
| `test_line_must_not_cross_another_box` | 途中に箱 `c` を置く | `線 'e1' が箱 'c' を横切っています` |
| `test_diagonal_line_is_refused` | 斜めの2点 | `線 'e1' が直角に曲がっていません` |
| `test_boxes_must_not_overlap` | 箱を重ねる | `箱 'a' と 'b' が重なっています` |
| `test_labels_must_not_overlap_labels_boxes_or_lines` | 文字を文字・箱・線に重ねる（3件） | `文字「…」が` |
| `test_text_must_fit_its_box` | 行を箱より広くする | `文字が箱 'a' に収まりません` |
| `test_everything_stays_inside_the_canvas` | 文字を外へ出す | `図の外にはみ出しています` |
| `test_wide_scene_is_at_most_520px_high` | `height=521` | `図の高さが521pxあります（上限520px）` |
| `test_unrelated_lines_must_not_share_a_path` | 端点の異なる2本を同じ直線に乗せる | `線 'e1' と 'e2' が重なって1本に見えます` |

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_text.py tests/test_figure_scene.py` → import エラー
- [ ] **Step 3: 実装する。** `segment_hits` は `grid_layout._segment_hits` と同じ判定を公開名で置く。高さの上限は `viewport == "wide"` にだけ掛ける。同じ始点からの共通部分と、同じ終点への共通部分は、線の重なりとみなさない
- [ ] **Step 4: 通ることを確かめる**
- [ ] **Step 5: コミット** — `feat(ve): add the shared figure scene with its geometry checks`

---

### Task 3: `figure` と `points` の IR

**Files:**
- Create: `scripts/ve_components/figures/model.py`, `scripts/ve_components/figures/validation.py`
- Modify: `scripts/ve_components/model.py`（`NarrativeSection.text_reason: str | None = None`）、`validation.py`（`_validate_section`, `_validate_narrative_section`, `_validate_overview_links`）、`repetition.py`、`diagnostics.py`、`references/assembly.schema.json`
- Test: `scripts/tests/test_figure_validation.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class FlowNode:  id: str; name: str; lane: str
@dataclass(frozen=True)
class FlowEdge:  id: str; source: str; target: str; kind: str; label: str      # kind: next | branch | back
@dataclass(frozen=True)
class FlowFigure:  lane_axis: str; lanes: tuple[str, ...]; nodes: tuple[FlowNode, ...]; edges: tuple[FlowEdge, ...]
@dataclass(frozen=True)
class Graph:  kind: str; unit: str; names: tuple[str, ...]; values: tuple[Decimal, ...]   # compare | change | range
@dataclass(frozen=True)
class Evidence:  id: str; supports: str; note: str; certainty: str; source: str; graph: Graph | None
@dataclass(frozen=True)
class EvidenceFigure:  conclusion: str; evidence: tuple[Evidence, ...]
@dataclass(frozen=True)
class EnumItem:  id: str; name: str; note: str; value: str; unit: str; attention: bool
@dataclass(frozen=True)
class EnumerationFigure:  items: tuple[EnumItem, ...]
@dataclass(frozen=True)
class Detail:  heading: str; body: str
@dataclass(frozen=True)
class FigureSection:
    id: str; form: str; claim: str; certainty: str
    body: FlowFigure | EvidenceFigure | EnumerationFigure
    sources: tuple[str, ...] = (); details: tuple[Detail, ...] = ()

def validate_figure_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]) -> FigureSection | None: ...
def validate_points_section(raw: dict, path: str, col: DiagnosticCollector, seen_ids: set[str]) -> FigureSection | None: ...
```

- 診断コード: `FIGURE_CONTRACT_VIOLATION`, `FIGURE_LAYOUT_VIOLATION`, `TEXT_REASON_REQUIRED`, `RENDER_CHECK_VIOLATION`（値は小文字のスネークケース）

IR の形は次で固定する。`form` は `flow` / `evidence-map` / `enumeration`。中身は `form` と同名のキーに書く。

```json
{ "kind": "figure", "id": "sec-loop", "form": "flow",
  "claim": "検査に落ちたら必ずIRに戻って作り直す", "certainty": "confirmed",
  "sources": ["build_explainer.py"], "details": [{"heading": "検査の内訳", "body": "<p>…</p>"}],
  "flow": { "laneAxis": "誰がやるか", "lanes": ["エージェント", "機械", "読み手"],
    "nodes": [{"id": "write", "name": "IRを書く", "lane": "エージェント"}, {"id": "check", "name": "検査する", "lane": "機械"}],
    "edges": [{"from": "write", "to": "check"}, {"from": "check", "to": "write", "kind": "back", "label": "不合格"}] } }
```

```json
"evidence-map": { "conclusion": "今四半期で開始", "evidence": [
  { "supports": "費用が増える", "note": "運用費が前年より増えた", "certainty": "confirmed", "source": "社内の月次集計",
    "graph": {"kind": "change", "percent": 18, "from": "前年", "to": "今年"} },
  { "supports": "時間がかかる", "note": "同規模の移行にかかる期間", "certainty": "inferred", "source": "公開事例",
    "graph": {"kind": "range", "low": 3, "high": 4, "unit": "ヶ月"} },
  { "supports": "障害が減る", "note": "移行後の月平均", "certainty": "unverified", "source": "見積もり",
    "graph": {"kind": "compare", "from": {"name": "前", "value": 12}, "to": {"name": "後", "value": 8}, "unit": "件"} } ] }
```

`points` は spec §10 の例のとおりで、`form: "enumeration"` の `FigureSection` になる。`attention` は `figure` の enumeration にだけ書ける。省略できるもの: `edges[].kind`（既定 `next`）、`graph`、`value`、`unit`、`sources`、`details`。

- [ ] **Step 1: 失敗するテストを書く。** 正しい IR 4種（上の3つと `points`）が型になること、次がそれぞれ文言つきで止まることを確かめる

| 入力 | 期待する文言の一部 |
|---|---|
| `claim` 41字 | `claim は40字以内です（41字）。短くする、details へ移す、図を分ける のどれかで直してください` |
| `certainty` なし | `certainty は confirmed / inferred / unverified のどれかが必要です` |
| 名前13字 / 説明31字 / 説明が2文 | `12字以内` / `30字以内` / `1文` |
| 項目7件 / 箱13個 / 根拠5件 / `details` 3件 | それぞれの上限の数 |
| `back` にラベルなし | `戻る線には条件のラベルが必要です` |
| ラベル13字 | `12字以内` |
| `lane` が `lanes` にない / 辺の端がない / `lanes` の重複 | 参照名を含む文言 |
| `laneAxis` 空・9字 | `laneAxis は1〜8字` |
| `next` / `branch` だけの循環 | `「進む」線だけで循環しています: a → b → a` |
| どの線にもつながらない箱 | `どの線にもつながっていません` |
| 0件の辺、箱1個 | `flow には箱が2つ以上、線が1本以上必要です` |
| `graph` の値が float・負数、`range` の `low > high` | `数値` を含む文言 |
| `details.body` に `<h2>`・`<script>` | 見出し・禁止タグの文言 |
| `sequence` / `relationship` / `selection` キー | `不正なフィールド` |
| `textReason` 9字・81字 | `textReason は10〜80字` |

あわせて、番号の行き先と全体図に `figure` / `points` を使えること（`test_overview_can_point_at_figures`）、`overview` が必要になる「見出しのある節」の数に `figure` / `points` を含めること、同じ文の重複検査が `claim`・説明・`details` を含むことを確かめる。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_validation.py`
- [ ] **Step 3: 実装する。** `details.body` は narrative と同じ `scan_author_markup_bans` を通したうえで h1 / h2 を禁じる。数値は `numeric.is_numeric` を使う。`range` は `0 <= low <= high`。字数は `len()` で数える
- [ ] **Step 4: schema に `figure` / `points` / `textReason` を足し、全テストが通ることを確かめる**
- [ ] **Step 5: コミット** — `feat(ve): accept figure and points sections in the assembly`

---

### Task 4: flow の配置と線の経路

**Files:**
- Create: `scripts/ve_components/figures/flow.py`
- Test: `scripts/tests/test_figure_flow.py`

**Interfaces:**
- Consumes: Task 2 の `Scene` 一式、Task 3 の `FlowFigure`
- Produces: `def layout_flow(figure: FlowFigure) -> tuple[Scene, ...] | list[str]`（成功なら `wide` だけの1件。狭い画面では同じ図を横に動かす）

寸法: 段の名前の欄 104px、箱 126×56、文字 15px、1行 120px、上の軸の欄 32px。列の幅は `min(280, 976 // 列数)`。軸の欄には左に `laneAxis`、右に「左から右へ進む」を出す。段の名前は `Label`、段の背景は `Scene.bands` で表す（重なり検査の対象にしない）。

列は `next` / `branch` 線の最長の道のり。同じ段・同じ列に2つなら段を2行に広げ（書いた順に上から）、3つ以上なら止める。

経路は次の順で試し、最初に条件を満たしたものを使う（並びと条件を固定することで、同じ入力から同じ図になる）。

1. `next` / `branch`: 右の縁から出て左の縁に入る。(a) 同じ行で間に箱がなければ直線 (b) 出発側の列の隙間で曲がる (c) 到着側の列の隙間で曲がる (d) 出発側の隙間 → 行の隙間 → 到着側の隙間。
2. `back`: 上か下の縁から出て、行の隙間を通り、到着する箱の上か下の縁に入る。だめなら到着側の列の隙間を通って左の縁に入る。近い行の隙間から試す。
3. それぞれ、隙間の中央 → +10px → −10px のずらしを試す。同じ箱の同じ縁に着く `back` は、入口も 0 / +18 / −18px とずらす。
4. 条件: 端の2つ以外の箱に触れない、無関係な線と同じ直線に乗らない。線どうしの直角の交差は許す。
5. 全部の線を引いてからラベルを置く。長い区間から順に、横の区間は上・下、縦の区間は右・左を試し、箱・線・他のラベルに触れない最初の場所に置く。

- [ ] **Step 1: 失敗するテストを書く。** 見本と同じ6箱・3段・7辺（`不合格` と `設計が変わる指摘` の `back` 2本を含む）を `LOOP` として置く

```python
class FlowLayoutTest(unittest.TestCase):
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
```

加えて名前と結果を次で固定する: `test_same_lane_same_column_widens_to_two_rows`（2箱が同じ段名の別の行に入り `check_scene == []`）、`test_three_in_one_place_is_refused`（`段の分け方を見直してください` を含む）、`test_seven_columns_are_refused`（`6列`）、`test_five_rows_are_refused`（`4行`）、`test_twelve_boxes_in_four_lanes_fit`（上限いっぱいで `[]` か、直し方つきの診断）、`test_three_way_branch_with_result_lanes`（許可 / 拒否 / 保留の3段で `[]`）、`test_label_that_cannot_be_placed_is_refused`（`ラベル「…」を置く場所がありません。短くするか、図を分けてください`）、`test_word_wider_than_the_box_is_refused`（名前 `DEPLOYMENTS`。12字以内だが箱より広い）。

最後に、決まった種の乱数で小さな流れ（2〜4段・3〜10箱・戻る線0〜2本）を300通り作り、**返るのは「`check_scene` が空の場面」か「文言の並び」のどちらかで、例外は出ない**ことを `test_random_flows_are_drawn_clean_or_refused` で確かめる。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_flow.py`
- [ ] **Step 3: 実装する。** 最後に自分で `check_scene` を呼び、残った文言があればそれを返す
- [ ] **Step 4: 通ることを確かめる。** 300通りのうち描けた割合をテストの失敗文に出し、**8割未満なら経路の候補を足す**（止めすぎる土台は、性能の低いモデルが完成できない原因になる）
- [ ] **Step 5: コミット** — `feat(ve): lay out flow figures by lane and longest path`

---

### Task 5: evidence-map と enumeration の配置

**Files:**
- Create: `scripts/ve_components/figures/evidence.py`, `scripts/ve_components/figures/enumeration.py`
- Test: `scripts/tests/test_figure_evidence.py`, `scripts/tests/test_figure_enumeration.py`

**Interfaces:**
- Produces: `layout_evidence(figure: EvidenceFigure) -> tuple[Scene, ...] | list[str]`、`layout_enumeration(figure: EnumerationFigure) -> tuple[Scene, ...] | list[str]`（どちらも `(wide, narrow)` の2件）

evidence-map（wide）: 結論の箱 x 0〜240（縦の中央、文字 19px）。根拠は1件 120px の行で、支えることの箱 x 312〜462、数値 x 486〜640（34px、単位は 16px）、グラフと説明 x 664〜1080、確度と出典はその下に 13px で「確認済み・社内の月次集計」。線は結論の右の縁の中央から出て、x 276 の幹を共有し、支えることの箱の左の縁に届く。`Line.stem` で幹までを実線、最後の区間だけを確度の線種で描く。矢じりなし。`relation="support"`。
（narrow）: 結論を上に全幅で置き、下の縁の x 12 から幹を下ろし、x 32 から始まる各根拠の左の縁へ入れる。

グラフ: `change` は基準100と 100+percent の棒2本、`compare` は値2つの棒2本、`range` は0からの帯で `low` まで塗り `low`〜`high` は破線、目盛は 0 / low / high。長さは `値 ÷ 最大値 × 280px` の四捨五入で、必ず0から始める。数値の見出しは `+18%` / `12→8件` / `3〜4ヶ月`。`change` で100を引いた結果が負になる値（−100未満）は Task 3 で止める。グラフなしの行は、数値の欄を空けずに説明を x 486 から置く。

enumeration（wide）: 1件 76px の行。名前の箱 x 0〜210、数値は x 360 で右揃え（30px）、説明 x 388〜1080（16px）。数値が1件もなければ説明を x 238 から置く。`attention` の箱は `role="attention"`。
（narrow）: 名前の箱の右に数値、その下に説明を2行まで。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_every_branch_reaches_its_evidence(self):
    for scene in layout_evidence(FOUR):                      # four rows, all three graph kinds, one without a graph
        self.assertEqual(check_scene(scene), [])
        self.assertEqual({line.target for line in scene.lines},
                         {box.id for box in scene.boxes if box.role == "support"})

def test_bars_start_at_zero_and_keep_the_ratio(self):
    wide, _ = layout_evidence(CHANGE_18)                     # 100 vs 118
    base, current = wide.bars
    self.assertEqual(base.rect.x0, current.rect.x0)
    self.assertEqual((base.rect.width, current.rect.width), (237, 280))

def test_zero_values_draw_zero_length_bars(self):
    wide, _ = layout_evidence(COMPARE_0_TO_0)
    self.assertEqual([bar.rect.width for bar in wide.bars], [0, 0])
```

ほかに `test_row_without_numbers_has_no_graph`（`bars == ()` で説明の x が 486）、`test_number_too_wide_is_refused`（`数値の見出しが広すぎます`）、`test_six_items_fit_in_520px`、`test_items_without_values_close_the_gap`、`test_attention_marks_only_the_named_item`、`test_long_latin_name_is_refused`、`test_narrow_scenes_fit_358px`。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_evidence.py tests/test_figure_enumeration.py`
- [ ] **Step 3: 実装する**（どちらも最後に `check_scene` を通す）
- [ ] **Step 4: 通ることを確かめる**
- [ ] **Step 5: コミット** — `feat(ve): lay out evidence-map and enumeration figures`

---

### Task 6: 描画、ビルドへの接続、完成 HTML の検査

**Files:**
- Create: `scripts/ve_components/figures/render.py`, `scripts/ve_components/figures/checks.py`, `assets/components/figure-v3.css`, `scripts/tests/figure-valid-mixed.json`（flow・evidence-map・enumeration・`points`・@2 の matrix を1つの資料に含む）
- Modify: `build_explainer.py`（`compose_document`）、`assembly.py`（`compose_sections`）、`registry.py`、`assets/components/registry.json`、`checker.py`（`validate_final_provenance`, `_validate_asset_slot`, `validate_renderer_svg`, `check_final_document`）、`metrics.py`
- Test: `scripts/tests/test_figure_render.py`, `scripts/tests/test_figure_checks.py`

**Interfaces:**
- Consumes: Task 3〜5
- Produces:

```python
# render.py
LAYOUTS: dict[str, Callable]                                   # form -> layout function
@dataclass(frozen=True)
class RenderedFigure:  instance_id: str; markup: str; style_assets: tuple[AssetRef, ...]
def render_figure(section: FigureSection, registry: Registry, *, marker: int | None = None) -> RenderedFigure: ...
# checks.py
def check_figures(content: str) -> list[Diagnostic]: ...
# registry.py
Registry.figure_style: AssetDefinition                         # from the new top-level key "figureStyle"
```

出力の形を固定する:

```html
<section data-ve-section-kind="figure" data-ve-component="flow" data-ve-contract-version="3" data-ve-instance="sec-loop" id="sec-loop">
<h2 data-ve-marker="1">主張 <span class="certainty confirmed">確認済み</span></h2>
<figure data-ve-figure="flow"><div class="ve-fig-scroll"><svg class="ve-fig-wide" id="sec-loop-wide" viewBox="0 0 1080 392" role="img" aria-label="主張">…</svg></div>
<ul class="visually-hidden">…箱と関係を文で…</ul></figure>
<p class="evidence">出典: …</p><details class="deep-dive"><summary>…</summary>…</details>
</section>
```

SVG の中は `rect` / `polyline` / `polygon` / `text` / `g` だけ。箱は `<g data-ve-box="ID">`、線は `<g data-ve-line="ID" data-ve-from="…" data-ve-to="…" data-ve-relation="back">`。矢じりは `polygon` で、先端を線の終点に一致させ、線そのものは矢じりの根元（10px 手前）で止める。`narrow` は `aria-hidden="true"` で、`@media (max-width: 60rem)` で入れ替える。狭い画面の flow は `min-width: 1080px` のまま枠の中で横に動かす。資産は `data-ve-component="figure" data-ve-contract-version="3"` で1回だけ注入する。

- [ ] **Step 1: 失敗するテストを書く**

描画: `test_text_is_escaped`（名前 `<b>&"`）、`test_marker_lands_on_the_claim_heading`、`test_h2_shows_certainty_in_words`、`test_internal_words_never_reach_the_page`（`next` / `順序遷移` などが画面の文字にない）、`test_dashed_only_for_back_lines_and_uncertain_evidence`、`test_same_input_builds_the_same_bytes`、`test_text_equivalent_lists_every_box_and_line`、`test_metrics_count_a_figure_once`、`test_style_asset_is_injected_once`、`test_no_sequence_or_script_in_figures`。

完成 HTML: `figure-valid-mixed.json` をビルドした HTML を1か所ずつ壊し、`check_final_document` が落ちることを確かめる。

| 壊し方 | 期待する文言の一部 |
|---|---|
| 箱の `rect` を右へ 5px | `線 '…' の端が箱 '…' に届いていません` |
| 矢じりの先端を 3px 離す | `矢じりの先端` |
| `data-ve-to` を存在しない id に | `参照先の箱がありません` |
| 小数の座標 / `<path>` / `onclick` / `style` | `許可されていない` |
| `<svg>` を図の外へ足す | 既存の「セクション外の `<svg>`」 |
| h2 の確度の札（`span.certainty`）を消す | `確度の表示がありません` |
| CSS を1バイト変える | 既存のダイジェスト不一致 |

最後に、同じ HTML が `bash check.sh <html>` で合格すること、`examples/example-proposal.html`（v4）と `tests/` の `*-doc.html` が引き続き合格することを確かめる。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_render.py tests/test_figure_checks.py`
- [ ] **Step 3: 実装する。** レイアウトが文言の並びを返したら、`FIGURE_LAYOUT_VIOLATION` に節の id を付けて `ContractError` にする。`checks.py` は HTML だけから箱と線を読み直す（IR を参照しない）。`validate_renderer_svg` は `kind == "figure"` を `check_figures` に任せる
- [ ] **Step 4: 全テストと selftest が通ることを確かめる**
- [ ] **Step 5: Chrome で `figure-valid-mixed` を幅 1280 / 390、明 / 暗で撮り、見本 `.visual-explain/mocks/2026-12-28-*.html` と見比べて CSS を直す**（この段で見るのは余白・太さ・色。CSS を変えたら `registry.json` の digest も更新する）
- [ ] **Step 6: コミット** — `feat(ve): draw figures from scenes and check them in the final document`

---

### Task 7: 図にするか、理由を書く

**Files:**
- Create: `scripts/ve_components/text_gate.py`
- Modify: `build_explainer.py`（`build_document`, `build_to_path`, `main`）
- Test: `scripts/tests/test_text_gate.py`。ほかに、CLI を通す既存テストの fixture

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class GateFinding:  diagnostic: Diagnostic; example: str = ""     # example: points JSON, printed whole
def check_new_document(sections: tuple[object, ...]) -> list[GateFinding]: ...
class AuthoringError(ContractError):  examples: tuple[str, ...]
def build_document(..., *, document_path: str, new_document: bool = False)   # build_to_path passes True
```

`new_document` を分けるのは、@2 の描画を守る既存テストが `build_document` を直接使っており、それらを消さずに「新しい資料では受け付けない」を実現するため。

判定は spec §10 の表と §7 の節の定義に従う。「名前：説明」は、行頭から 1〜20字の後に `：` か `:` があり、**直前が数字でなく、直後が `//` でない**もの。入れ子のリストは、それぞれの `li` の直下の文字だけで数える。節は h2 ごとに区切り、図は `figure` / canonical / compatibility とする。`textReason` があれば、その narrative への4つの検査をすべて通す。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_name_and_note_list_asks_for_points(self):
    findings = check_new_document(doc(narrative("<h2>聞き取り</h2><ul><li>上限：15秒</li><li>無音：0.9秒</li><li>入力：マイク</li></ul>"), FIGURE))
    self.assertEqual([f.diagnostic.code for f in findings], ["text_reason_required"])
    self.assertEqual(json.loads(findings[0].example)["items"][0], {"name": "上限", "note": "15秒"})

def test_times_and_urls_are_not_name_and_note(self):
    items = "<ul><li>10:30 に開始</li><li>https://example.com を読む</li><li>12:00 に終了</li></ul>"
    self.assertEqual(check_new_document(doc(narrative("<h2>予定</h2>" + items), FIGURE)), [])
```

ほかに `test_two_items_are_left_alone`、`test_half_is_not_a_majority`（4項目中2項目）、`test_ordered_list_suggests_chevron_or_flow`、`test_raw_table_suggests_matrix`、`test_heading_without_a_figure_needs_a_reason`、`test_text_after_a_figure_belongs_to_its_section`、`test_heading_followed_by_an_old_figure_counts_as_one_section`、`test_first_screen_ask_and_closing_are_exempt`、`test_reason_silences_every_finding_and_never_reaches_the_page`、`test_old_flow_enumeration_and_evidence_map_are_refused`（`kind: "figure"` を案内）、`test_old_matrix_is_still_accepted`、`test_example_is_printed_whole_even_when_long`（6項目の例が CLI の標準エラーで `json.loads` できる）、`test_failed_gate_writes_no_file`。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_text_gate.py`
- [ ] **Step 3: 実装する。** 書き換え例の `claim` は直前の見出しが40字以内ならそれを使い、なければ `（言い切る一文を40字以内で）`。`certainty` は `（confirmed / inferred / unverified から選ぶ）` のまま返し、勝手に決めない
- [ ] **Step 4: 落ちる既存の CLI テストを直す。** @2 の描画を確かめるテストは `build_document` の直接呼び出しへ、CLI そのものを確かめるテストは `figure` か `textReason` を使う fixture へ移す。**検査の意図を弱めたり、テストを消したりしない。** 移したものをコミットの本文に列挙する
- [ ] **Step 5: 全テストと selftest が通ることを確かめ、コミット** — `feat(ve): ask for a figure or a written reason in new documents`

---

### Task 8: Chrome での描画測定

**Files:**
- Create: `scripts/ve_components/render_probe.py`, `scripts/ve_components/render_probe.js`, `scripts/tests/conftest.py`（`os.environ["VE_CHROME"] = ""` で全テストの既定を「使わない」にする）
- Modify: `build_explainer.py`（`build_to_path` の atomic write の直前）
- Test: `scripts/tests/test_render_probe.py`

**Interfaces:**
- Produces:

```python
TIMEOUT_SECONDS = 15.0
def find_chrome() -> str | None: ...        # VE_CHROME が空文字なら None、値があればそれ、未設定なら既知の名前と macOS の既定の場所
def probe_document(document: str, *, chrome: str | None, timeout: float = TIMEOUT_SECONDS) -> list[Diagnostic]: ...
```

1回の起動で、幅 1280 / 390 × 明 / 暗 の4つの `iframe srcdoc` を並べたページを開き、`--headless=new --dump-dom --virtual-time-budget=4000` の出力から結果の JSON を読む（この形で4条件が0.74秒で測れることを確認済み）。各 iframe の高さは中身の `scrollHeight` に合わせる（`elementsFromPoint` が画面外を見られないため）。一時ディレクトリに `--user-data-dir` を置き、終わったら子プロセスごと片付ける。

測るもの（図の中は `section[data-ve-section-kind="figure"]` だけ、最後の1つは資料全体）: 文字どうしの重なり、文字と箱・棒の縁の重なり、図の外へのはみ出し、明暗比（通常 4.5、24px 以上か太字 18.66px 以上は 3）、ページの横スクロール。`display:none` と `visually-hidden` は対象外。1px 以下の重なりは無視する。文言の例: `図 'sec-loop' の文字「不合格」が背景に溶けています（明暗比 1.3、幅1280・ダーク）。…`

- [ ] **Step 1: 失敗するテストを書く**

Chrome を使わないもの: `test_no_chrome_is_silent`（`probe_document(doc, chrome=None) == []`、CLI の標準出力・標準エラーに描画確認の言葉がない）、`test_hanging_chrome_is_killed_and_silent`（`sleep 60` を呼ぶ偽の実行ファイルと `timeout=0.5`。3秒以内に `[]`、子プロセスが残らない、一時ディレクトリが消えている）、`test_garbage_output_is_silent`、`test_nonzero_exit_is_silent`、`test_empty_ve_chrome_disables_the_search`、`test_probe_code_never_reaches_the_output_file`。

Chrome があるときだけ（`@unittest.skipUnless(REAL_CHROME, …)`。`REAL_CHROME` は conftest が上書きする前の探索結果）: `figure-valid-mixed` が `[]`、CSS を差し替えて作った4つの崩れ（同色の文字、重なる文字、はみ出し、幅 2000px の要素）をそれぞれ1件以上見つける、v4 の `example-proposal.html` で図の指摘が0件。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_render_probe.py`
- [ ] **Step 3: 実装する。** 見つかったら `RENDER_CHECK_VIOLATION` で止め、出力ファイルは書かない
- [ ] **Step 4: 全テストを `VE_CHROME` あり・なしの両方で通す**
- [ ] **Step 5: コミット** — `feat(ve): measure the drawn page with Chrome when it is available`

---

### Task 9: スキル文書と見本の更新

**Files:**
- Modify: `SKILL.md`、`references/patterns.md`、`references/design-system.md`、`examples/example-proposal.assembly.json` / `.html`、リポジトリ直下の `CLAUDE.md`
- Test: `scripts/tests/test_example_proposal.py`、`scripts/tests/test_figure_docs.py`

- [ ] **Step 1: 失敗するテストを書く。** `test_figure_docs.py`: `patterns.md` の `figure` / `points` の JSON 例をすべて取り出し、1つずつ最小の資料に入れて `build_document(..., new_document=True)` が通る。`SKILL.md` に `図は義務ではない` と `見た目は未確認` がない。`test_example_proposal.py`: 見本が `new_document=True` で通る
- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 文書を直す**
  - `SKILL.md`: 資料を作るかどうかのゲートは変えない。「資料の中では図を既定とし、文字は図にできないものと補足に使う」へ改める。1節＝1主張＝1画面、`claim` と確度、上限の表、`textReason`、診断を受けたときの直し方3つを書く。縮退先は `points` と matrix。Pi / Katsura Qwen 向けの制約は残す。動きの節は段階4まで現状のまま（`sequence` は @2 の図だけと注記）
  - `patterns.md`: 先頭に「こういう内容なら、この図」の表（13形式＋`points`、@3 か @2 か）。続けて `figure` 3種と `points` の最小例
  - `design-system.md`: 1080px、線の意味、2段の検査
  - `CLAUDE.md`: skeleton v5、`figure` の経路、`build_to_path` だけの検査、テストの走らせ方（`uv` の形）
  - 見本: 散文の節を `figure` / `points` に書き直し、CLI で再ビルドする
- [ ] **Step 4: 全テストと selftest が通ることを確かめ、コミット** — `docs(ve): make figures the default and document the figure sections`

---

### Task 10: 完了の確かめ（spec §14 のうち段階1の分）

**Files:**
- Create: `scripts/tests/figure-limit-*.json`（flow / evidence-map / enumeration × 最小・上限いっぱい・長い英単語）、`scripts/tests/test_figure_limits.py`
- 生成物は `.visual-explain/`（git 管理外）

- [ ] **Step 1: 崩れの再現入力。** spec §1 の7件のうち、段階1の図に当たる3件（根拠図の枝、flow の分岐、読めない注釈）と、「A / ND」の改行を新しい図で作り、`check_scene` と描画測定が0件であることをテストにする。残り（chevron / logic-tree / slope / grid-diagram）は段階2・3の対象と記録する
- [ ] **Step 2: 上限の入力9件を、ビルドの成功か、直し方つきの診断のどちらかに固定するテストを書いて通す。** 描けたものを幅2種 × 明暗2種で撮り、すべて目で確認する
- [ ] **Step 3: 過去の資料3件を作り直す。** 元は `../my-jarvis/.visual-explain/2026-10-17-jarvis-voice-ear.assembly.json`、`…/2026-10-20-jarvis-listening-window.assembly.json`（読むだけ。別リポジトリには書かない）と、このリポジトリの `2026-10-10-visual-explain-workflow.assembly.json`。出力はこのリポジトリの `.visual-explain/2026-12-28-remake-<元の slug>.html`。理由のない「名前：説明」の箇条書きが0件であること。字数の上限が内容に合わなければ、変えた値と理由を spec §7 に追記する
- [ ] **Step 4: 性能の低いモデルでの確認。** Haiku のサブエージェント3つに、同じ元資料（`jarvis-voice-ear` の内容を文章にしたもの）と更新後の `SKILL.md` だけを渡す。各回とも、診断を受けた直しが3回以内で完成し、崩れがないこと。失敗したら、診断の文言か `patterns.md` を直して3回ともやり直す
- [ ] **Step 5: 最終確認** — 全テスト（`VE_CHROME` あり・なし）、selftest、このリポジトリと `my-jarvis` の `.visual-explain/` にある生成済み HTML について、着手前のコミットと今で `check.sh` の合否が変わらないこと
- [ ] **Step 6: コミット** — `test(ve): pin the phase 1 limits and past breakages`。作り直した3件の場所を PR の本文に書く
- [ ] **Step 7: PR を作る** — `feat/diagram-foundation` を push し、`main` 向けの PR を作る。本文は、何が変わったか、全テストと selftest の件数、Task 10 の結果（できなかったことを含む）、作り直した3件の場所。**本人の納得を得るまで段階2へ進まない**

## 段階1に入れないもの

matrix・chevron・grid-diagram・logic-tree の作り直し（段階2）、残りの図（段階3）、「場合を選ぶ」「順に現れる」「見せる」と `cases` / `casesReason`（段階4）。`flow` の IR に `cases` を書いたら、段階4までは不正なフィールドとして止まる。
