# 図の動き（段階4）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 読み手が、流れ図で「この場合はどうなるか」を選んで道をたどり、どの図も順に組み上げ、資料を1画面ずつ人前で見せられるようにする。

**Architecture:** 作成者が書くのは flow の `cases` だけ。ビルドは、図の部品ごとに現れる順番（`data-ve-step`）を、場合ごとに通る箱の並び（`data-ve-way`）を HTML に残す。動かすのは skeleton v6 の固定 JavaScript で、ボタンもそこで作るため、JavaScript がなければ今までどおりの静かな資料として読める。計算だけの部分は DOM に触れない中核に分け、node で試す。

**Tech Stack:** Python 3 標準ライブラリのみ、bash、素の JavaScript。pytest と node は開発時だけ。Chrome は「あれば使う」。

**Spec:** `docs/superpowers/specs/2026-12-28-diagram-foundation-design.md`（§9、§10、§12〜§14、§20）。食い違ったら spec が正。動きと見た目の基準は、承認済みの見本 `.visual-explain/mocks/2026-12-29-phase4-motion.html`（git 管理外。寸法・秒数・言葉は見本に合わせ、コードは流用しない。見本の JavaScript は順番を位置から推測しているが、本物は番号を使う）。

## Global Constraints

- 外部依存を足さない。Chrome がない・起動しない・時間切れなら、何も表示せずに飛ばす。自動テストは Chrome なしで通る。
- **`assets/components/` の既存 CSS（`figure-v3.css`・`figure-v3-2.css`・`figure-v3-3.css` を含む）と digest、`skeleton-v1〜v4` は1バイトも変えない。** 動きの CSS は skeleton v6 に置く。v5 は `skeleton-v5.html` に凍結する。生成済みの資料は `check.sh` に合格し続ける。
- 開いたときは常に「読む」で、図は最初から全体が見えている。自動では何も動かない。動き終わったら必ず全体（または選んだ道）が見えている。
- 動きが途中で止まる操作（別のボタン、画面の切り替え、幅の変化、「見せる」の移動）をしても、隠れた部品や印が残らない。
- JavaScript なしで、図の全体と、場合の名前・結果の一文が読める。印刷は常に「読む」の形で全体を出す。
- 上限: 場合は 2〜4件、名前 16字、結果 60字1文、`way` は 2〜24箱、`casesReason` 10〜80字。超えたら止めて直し方を返す。
- 配色は既存トークンだけ。色だけで意味を伝えない。押せるものは 36px 以上、キーボードで操作でき、フォーカスの輪が見える。
- コードのコメントと docstring は英語、診断・画面の言葉・スキル文書は日本語。コミットは conventional commits ＋ `(ve)`。
- 未追跡の `docs/investigations/2026-10-07-akapen-reverse-engineering/` と `scripts/_jarvis-voice-settings.assembly.json` には触れず、`git add` は必ずファイル名を指定する。
- リポジトリは公開。`../my-jarvis` の中身（数値を含む）をテスト・文書・コミット・PR 本文に写さない。

以下、パスの `figures/` は `skills/visual-explain/scripts/ve_components/figures/`、`tests/` は `skills/visual-explain/scripts/tests/`、`assets/` は `skills/visual-explain/assets/` を指す。

## テストの走らせ方

`skills/visual-explain/scripts` で走らせる（この PC の python3 に pytest はない）。以下 `T` は次の形を指す。

```bash
VE_CHROME= uv run --no-project --python /usr/bin/python3 --with pytest --with pytest-xdist python -m pytest -q -n auto <対象>
bash check.sh --selftest
```

着手前（main `df3a687`）は 1930 passed, 12 skipped、selftest 38 passed。Chrome 付きは `VE_CHROME=$(command -v google-chrome)` で並列2まで。各 Task の終わりに全テストと selftest を通してからコミットする。

## Review Focus

テストから漏れやすく、使う人が困るもの。各行の Task で必ずテストにする。

1. 動いている途中で「見せる」へ移る・次の画面へ進む・幅が変わる → 隠れた部品が残らない（Task 6）
2. 問いカードの選択肢や入力欄にいるときの左右キー → 画面が移らず、今までどおり選択肢や文字を動かす（Task 5）
3. 同じ線を2回以上通る場合（落ちて戻り、もう一度通る）→ 印が両方の回とも道をたどる（Task 4）
4. 「見せる」の画面で指摘を書く・回答をコピーする → 「読む」と同じに動き、書きかけが消えない（Task 5）
5. v5 以前の資料に番号や場合がない → 不合格にならない。v6 の資料から番号や場合を消す・書き換える → 不合格になる（Task 1・2）

---

### Task 1: 部品の順番

**Files:**
- Modify: `figures/scene.py`, `figures/parts.py`, `figures/render.py`, `figures/checks.py`, `figures/routing.py` と、13形式の配置（`flow.py` `evidence.py` `enumeration.py` `matrix.py` `chevron.py` `tree.py` `grid.py` `bars.py` `kpi.py` `slope.py` `waterfall.py` `stairs.py` `pyramid.py`）
- Create: `tests/test_figure_steps.py`, `tests/figure-phase3-doc.html`（着手時のコードで `figure-valid-mixed.json` から作った完成 HTML）

**Interfaces（Produces）:**
- `Box` `Label` `Line` `Bar` `Disc` `Trend` `Climb` に `step: int = 0`（0 は「いつも見えている」）。`Label` に `line: str = ""`（どの線の言葉か。`routing.connect` が線の id を入れる）
- `Canvas.step: int = 0`。`Canvas` の置く関数は、今の `step` を部品に付ける
- `scene.renumber(scene: Scene) -> Scene` — 使われている番号を、順序を保ったまま 1 からの連番にする
- SVG: `step` が1以上の部品の一番外の要素（`<g>` / `<text>` / `<rect>` / `<polyline>`）に `data-ve-step="N"`、線の言葉に `data-ve-for="<線の id>"`。小図（`thumb`）には付けない
- `check_figures(content: str, *, motion: bool) -> list[Diagnostic]`。`motion` は skeleton v6 以降の文書で真

順番（同じ番号の部品は同時に現れる。帯・下地・軸・罫線・行の名前・囲みと、その名前は 0）:

| 形式 | 順番 |
|---|---|
| flow | 左の列から。箱 → その列から次へ出る線と言葉 → 次の列の箱。戻る線は、出る箱の後 |
| grid-diagram | 上の行から。その行の箱と番号の丸 → 両端がそろった線と言葉 |
| evidence-map | 結論 → 根拠を1件ずつ（線・箱・数値・グラフ・確度と出典） |
| logic-tree | 元の箱 → 枝を1本ずつ（線・箱・強調の言葉・葉） |
| enumeration（points） | 1項目ずつ |
| matrix | 列の見出し → 1行ずつ |
| chevron | 工程と説明 → 渡すもの・矢印 → 次の工程。戻る線は最後 |
| bars | 1本ずつ（名前・棒・数値） → 差は最後 |
| kpi / slope | 1項目ずつ |
| waterfall | 始まり → 増減を1つずつ（点線・棒・名前・数値） → 終わり → 理由 |
| stairs | **下の段から**。段 → 上がる条件と矢印 → 次の段 |
| pyramid | 上から1層ずつ |

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_every_figure_is_built_up_in_one_unbroken_order(self):
    for form in FORMS:                                      # figure_ir's sample of each form
        for scene in scenes(form):
            steps = {part.step for part in marks(scene)}     # boxes, lines, bars except the floor, trends, climbs
            self.assertNotIn(0, steps)
            self.assertEqual(all_steps(scene) - {0}, set(range(1, max(steps) + 1)))
            self.assertGreaterEqual(max(steps), 2)

def test_a_line_never_comes_before_the_box_it_leaves(self): ...   # flow, grid, tree, evidence: line.step >= step of its source box
def test_a_label_comes_with_its_line(self): ...                   # label.line names a line of the same step
def test_stairs_climb_from_the_bottom_on_both_screens(self): ...  # 「すべて手渡し」 is step 1 in wide and narrow
def test_wide_and_narrow_tell_the_same_order(self): ...           # box ids (or bars) sorted by step are equal
def test_a_missing_or_broken_step_is_refused(self): ...           # v6 only: 図の部品の順番（data-ve-step）が 1 からの連番になっていません
def test_earlier_documents_still_pass_without_steps(self): ...    # figure-phase3-doc.html
```

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_steps.py`
- [ ] **Step 3: 実装する。** `step` と `line` を消して比べると、着手前と同じ場面・同じ SVG になること（配置は1px も変えない）を、`test_figure_random.py` の乱数の入力で一時的に確かめ、結果をコミット文に書く
- [ ] **Step 4: 全テストと selftest を通し、コミット** — `feat(ve): number the parts of every figure in reading order`

---

### Task 2: 場合（`cases`）

**Files:**
- Modify: `figures/model.py`, `figures/validation.py`, `figures/render.py`, `figures/checks.py`, `ve_components/text_gate.py`, `ve_components/repetition.py`, `references/assembly.schema.json`, `tests/figure_ir.py`
- Create: `tests/test_figure_cases.py`

**IR:** `flow` の中に書く。

```json
"cases": [
  { "name": "一度で通る", "way": ["write", "build", "check", "show"], "outcome": "作り直しなしで見せられます。" },
  { "name": "検査で落ちる", "way": ["write", "build", "check", "write", "build", "check", "show"], "outcome": "元の原稿に戻って作り直します。" } ]
```

**Interfaces（Produces）:**
- `Case(name: str, way: tuple[str, ...], outcome: str)`、`FlowFigure.cases: tuple[Case, ...] = ()`、`FlowFigure.cases_reason: str = ""`
- HTML: `<figure>` の直後（出典より前）に `<ol class="ve-cases" aria-label="場合ごとの道">`、1件は `<li data-ve-case="1" data-ve-way="write build check show"><b>一度で通る</b> <span>作り直しなしで見せられます。</span></li>`。`li` には指摘用の番号が付く
- flow の箱の id は空白を含めない（`data-ve-way` を空白で区切るため）。含めば止める

診断（どれもビルドを止める）:

| いつ | 言葉 |
|---|---|
| 分岐か戻る線があり、`cases` も `casesReason` もない（新しい資料だけ。`text_gate.py`） | `流れ図 '<id>' には分かれ道があります。読み手が選べるように、場合を2〜4件 cases に書いてください（name・way・outcome）。場合に分けても分かることが増えないなら、理由を casesReason（10〜80字）に書いてください`。続けて、その図の箱の id を使った `cases` の書き換え例を1件返す |
| つながらない | `場合「<name>」の way で、'<a>' から '<b>' へ進む線がありません。edges に線を足すか、way を直してください` |
| 箱がない | `場合「<name>」の way の箱 '<a>' がありません` |
| 名前か道が同じ | `場合「<name>」が重複しています` / `場合「<a>」と「<b>」は同じ道です。違いが出るように書き分けるか、1つにしてください` |
| 分岐も戻る線もないのに `cases` がある | `一本道の流れには cases を書けません。cases を外してください` |
| `cases` と `casesReason` の両方がある | `cases と casesReason は、どちらか一方だけ書いてください` |

- [ ] **Step 1: 失敗するテストを書く** — 上の表の6つを1件ずつ文言まで、`test_a_way_may_pass_the_same_line_twice`、`test_cases_are_readable_without_script`（名前と結果が HTML に見える文字として出る）、`test_an_old_build_path_does_not_ask_for_cases`（`build_document` の既定では求めない）、`test_a_forged_way_is_refused`（完成 HTML の `data-ve-way` を、図にない線・箱に書き換えると `場合 '2' の道が図の線とつながっていません`）、`test_case_words_count_as_repetition`（`outcome` が他の文と同じなら言い換えの検査に掛かる）
- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_cases.py`
- [ ] **Step 3: 実装し、全テストと selftest を通す。** `build_to_path` を通す既存テストと文書の例のうち、分かれ道のある flow には `cases` を足す
- [ ] **Step 4: コミット** — `feat(ve): let a flow say what happens in each case`

---

### Task 3: skeleton v6 の土台

**Files:**
- Create: `assets/skeleton-v5.html`（着手時の `skeleton.html` のまま）、`tests/v5-proposal-doc.html`
- Modify: `assets/skeleton.html`（`data-ve-skeleton="6"`）、`ve_components/skeletons.py`（`LATEST_SKELETON_VERSION = 6`）、`ve_components/document_checks.py`（v6 以降で `check_figures(..., motion=True)`）、`examples/example-proposal.html`、`tests/test_skeleton_versions.py`、`tests/test_skeleton_audit.py`、最新の skeleton を写している fixture（`tests/tools/resplice.py`）

手順はコミット `32bdd2c`（v4 → v5）に合わせる。この Task では版の番号だけを変え、見た目と動きは変えない。Task 4・5 で `skeleton.html` を変えるたびに、写している fixture と `examples/` を作り直す（v6 はマージするまで公開済みではないので、変えてよい）。

- [ ] **Step 1: 失敗するテストを書く** — `test_v5_is_frozen`（SHA-256 の全桁を書く）、`test_v5_documents_still_pass`
- [ ] **Step 2: 実装し、全テストと selftest を通す**
- [ ] **Step 3: このリポジトリの生成済み HTML（`.visual-explain/`）の `check.sh` の結果が、着手前と同じことを確かめる**
- [ ] **Step 4: コミット** — `feat(ve): open skeleton v6 and freeze v5`

---

### Task 4: 場合を選ぶ・順に見る

**Files:**
- Create: `tests/runtime/figure_motion.js`（中核の正本）、`tests/runtime/figure_motion_driver.js`、`tests/test_figure_motion_js.py`
- Modify: `assets/skeleton.html`（中核を `FIXED FIGURE MOTION CORE:BEGIN/END` の間に1字も違わず写し、続けて DOM を動かす部分と CSS を置く）、`tests/test_skeleton_audit.py`

**Interfaces（Produces）:** 中核は DOM に触れない。`decision_engine.js` と同じ形（`global.VEFigureMotion`）で出す。

```js
lineId(from, to)                       // "a→b", the id the build gives a line
wayLines(way)                          // ["a","b","a"] -> ["a→b","b→a"]; a repeated line stays repeated
joinPoints(polylines, tip)             // stem + own part + arrow tip as one list of points, without doubles
routeSegments(paths)                   // [{from, to, travel: true|false}] ; travel=false is the hop between two lines inside a box
stepDelay(count)                       // Math.min(420, 4500 / count) in ms
scrollLeftFor(x, scale, frameWidth, contentWidth)   // keeps x in the middle, clamped to 0..contentWidth-frameWidth
slideGroups(kinds)                     // section kinds in order -> index lists; "overview-nav" joins the one before it
```

動き（秒数・寸法は見本に合わせる）:

- **再生ボタン:** `<button type="button" class="ve-play" aria-label="図を順に見る" title="図を順に見る">` に三角の SVG だけ。文字は出さない。直径40px の丸、線と三角は `--accent`、重ねると塗りつぶし。必ず見出しの右端に置く（場合のある図も同じ。場合のボタンの行には置かない）。見えている方の SVG（PC かスマホ）だけを動かす。部品は `data-ve-step` の順に現れ、棒は伸びる（PC の waterfall は下から上へ、ほかは左から右へ）。動いている途中でもう一度押すと最初から
- **場合のボタン:** 図の上に `場合を選ぶ` と、`aria-pressed` のボタンを並べる。選ぶと、通る箱・線・その言葉だけが残り、ほかは不透明度 0.16。線は 3.5px。印（半径9、`--accent`）が道を1回たどり、箱の下を通って消える。図の下には、選んだ場合の `li` だけが出る。もう一度押すと全体へ戻り、`場合を選ぶと、通る道だけが残ります。もう一度押すと全体に戻ります。` が出る（`aria-live="polite"`）
- **横に動く枠:** 印と、現れた部品が枠の中央に来るよう `scrollLeft` を動かす。ページ全体は動かさない
- **動きを減らす設定:** 再生ボタンを作らない。場合は印なしで切り替わる
- ボタンは JavaScript が作る。`data-ve-step` のない図には何も付けない

- [ ] **Step 1: 中核の失敗するテストを書く** — 上の7関数を1つずつ。`wayLines` は同じ線を2回通る道、`joinPoints` は幹のある線、`scrollLeftFor` は両端、`slideGroups` は全体図と番号一覧を含む並び
- [ ] **Step 2: 失敗を確かめ、中核を実装する** — `T tests/test_figure_motion_js.py`（node がなければ飛ばす。`test_decision_engine_js.py` と同じ）
- [ ] **Step 3: skeleton に写し、DOM の部分と CSS を書く。** 監査に `test_motion_core_is_embedded_verbatim`、`test_play_button_has_no_words_but_a_name`、`test_reduced_motion_never_hides_a_part`、`test_nothing_moves_without_a_click`（`animation` と自動の開始がない）を足す
- [ ] **Step 4: 全テストと selftest を通し、コミット** — `feat(ve): play figures step by step and follow a chosen case`

---

### Task 5: 「見せる」

**Files:** Modify `assets/skeleton.html`, `tests/test_skeleton_audit.py`, `tests/test_figure_motion_js.py`

- 切り替えは `読む` / `見せる` の2つのボタン（`role="group"`、`aria-label="表示の切り替え"`、`aria-pressed`）。テーマの切り替えと同じ行の左端。開いたときは常に「読む」で、選んだ方を保存しない。`document.profile` が `visual-stage` の資料には作らない
- 「見せる」は、`main` 直下の節を `slideGroups` の単位で1画面に1つ出す。下に 56px のバー（`← 前へ`、`3 / 10`、`次へ →`。端では押せない）。幅 961px 以上では、切り替えとテーマのボタンもこのバーの左右へ移す。`footer` は隠す
- 図の幅は `min(枠の幅, 残りの高さ × 縦横比, 元の幅 × 1.5)`、下限は元の幅 × 0.8。残りの高さは、見出し・ボタン・結果の一文・出典を引いて求め、折りたたみは数えない。960px 以下では大きさを変えない。印刷に影響しないよう、大きさは CSS 変数で渡し、`@media screen` の中だけで使う
- 左右の矢印キーで移動、Esc で「読む」へ。`input` `textarea` `select` `[contenteditable]` `[role="radio"]` にいるとき、修飾キーと一緒のとき、指摘の入力欄が開いているときは奪わない
- 「見せる」へは、いま読んでいる節の画面から入る。「読む」へ戻ると、その節へ動く。画面が移るたびに動きを止め、横の枠を左端へ戻し、`visual-explain:stepchange` を送る（隠れていた古い図のつなぎ線を引き直すため）
- 指摘・問いカード・回収パネルは「見せる」でも同じに動く

- [ ] **Step 1: 失敗するテストを書く** — 監査に、開いたとき「読む」であること、`visual-stage` に作らないこと、`@media print` で全部の節が出てバーが消えること、キーを奪わない相手の一覧
- [ ] **Step 2: 実装し、全テストと selftest を通す**
- [ ] **Step 3: コミット** — `feat(ve): show a document one screen at a time`

---

### Task 6: 描いて確かめる

**Files:** Modify `ve_components/render_probe.js`, `ve_components/render_probe.py`, `tests/test_render_probe.py`

- 測る条件に、「見せる」の 1280×720 をライトとダークで足す（枠の高さは 720px のまま、画面を1つずつ移して測る）。既存の5種類に加えて `tall` を見つける: `図 '{figure}' が「見せる」の1画面（1280×720）に収まりません（{seen}）。見出しか出典を短くするか、図を分けてください`。条件の表示は `見せる・ライト`
- 測るのは `figure` の節だけ。番号と場合のない古い skeleton では「見せる」を測らない
- 1資料あたりの時間が2秒を超えない（いまは約0.7秒）

Chrome があるときだけ走るテスト `MotionInChromeTest` を足す（一時ページに操作用の JavaScript を加え、`--dump-dom` で結果を読む。今の測定と同じやり方）。時間は `--virtual-time-budget` で進め、実時間では待たない。

- [ ] **Step 1: 失敗するテストを書く** — `test_a_figure_that_does_not_fit_the_screen_is_reported`（出典を5行にする）、`test_every_part_is_back_after_playing`（13形式 × 幅2種）、`test_nothing_stays_hidden_when_interrupted`（再生の途中で、別の場合・「見せる」・次の画面・幅の変化）、`test_a_case_leaves_exactly_its_way`、`test_arrow_keys_stay_with_the_question_card`、`test_an_unfinished_note_survives_the_next_screen`、`test_print_shows_everything`、`test_reduced_motion_has_no_play_button`
- [ ] **Step 2: 失敗を確かめ、実装する。** Chrome ありの描画関連のテストを並列2で、Chrome なしの全テストを通す
- [ ] **Step 3: コミット** — `feat(ve): measure the presenting screens and the motion`

---

### Task 7: 文書

**Files:** `SKILL.md`、`references/patterns.md`、`references/design-system.md`、`CLAUDE.md`、`references/assembly.schema.json`（説明）

- [ ] **Step 1: `SKILL.md`。** 「`figure` と `points` には動きが無い」を改める。動きの判定木は、「流れ図に分かれ道があるなら `cases` を書く。それ以外の動きはビルドが付けるので、書かない」に短くする。「時間の部品は2系統だけ」の文、上限の表、確認の一覧（「見せる」で1画面ずつ見る、場合を1つずつ押す）も合わせる。本人へ渡すときの一言に、「見せる」と再生ボタンの案内を足す
- [ ] **Step 2: `patterns.md`。** flow の例に `cases` を足し、よい場合分けの書き方を3行で書く（読み手が知りたい違いで分ける・結果は「だから何か」まで書く・一度で通る場合を最初に置く）。`casesReason` でよい例を1つ
- [ ] **Step 3: `design-system.md` と `CLAUDE.md`。** 動きの規範（押したときだけ・1回だけ・減らす設定）、skeleton v6、`step` と `cases`、測る条件、テストの件数
- [ ] **Step 4: `test_figure_docs.py` を含む全テストを通し、コミット** — `docs(ve): describe cases, stepwise figures and presenting`

---

### Task 8: 完了の確かめ（spec §14 のうち段階4の分）

- [ ] **Step 1: 上限の入力。** 場合4件・名前16字・結果60字・道24箱・長い英単語の flow と、13形式の `figure-limit-*-full.json` を、「見せる」で 1280×720・1920×1080・390×844、明暗で撮り、すべて目で確認する。見本と並べ、違う所は直すか理由を書く
- [ ] **Step 2: 実物を作る。** 次の3件を、今のコードで作り直す（出力先は `.visual-explain/2026-12-29-phase4-<名前>.html`）。分かれ道のある流れ図には、元の資料に書いてあることだけで `cases` を足す: `visual-explain-workflow`（`2026-12-29-phase2-…` の IR から）、`jarvis-listening-window`（同じく）、`four-figures`（`2026-12-29-phase3-…` の IR から）
- [ ] **Step 3: 性能の低いモデルでの確認。** Haiku のサブエージェント3つに、同じ元資料（分かれ道のある手順を含む一般的な題材）と更新後の `SKILL.md` だけを渡す。依頼文に「親の作業 board-48ix の一部なので、チケットを作らない」と書く。3回とも、診断を受けた直しが3回以内で完成し、崩れがなく、`cases` が元資料と一致すること。失敗したら診断か文書を直して、3回ともやり直す。**このあと配置・診断・文書を変えたら、もう一度3回やり直す**
- [ ] **Step 4: 最終確認。** 全テスト（Chrome なし。Chrome ありは並列2）、selftest。このリポジトリと `../my-jarvis` の生成済み HTML の `check.sh` の結果（終了コードと診断）が、着手前 `df3a687` と同じこと
- [ ] **Step 5: コミット** — `test(ve): pin the phase 4 limits`
- [ ] **Step 6: PR を作る。** `feat/diagram-phase4` を push し、`main` 向けの PR を作る。本文は、変わったこと、確かめた結果（件数、できなかったこと）、自分で決めたこと、作った3件の場所

## 段階4に入れないもの

flow 以外の場合分け、自動再生、画面の切り替わりの効果、発表者用のメモ、動画（`board-g138`）。
