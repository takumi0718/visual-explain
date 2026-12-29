# 残りの6つの図（段階3）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** bars / kpi / slope / waterfall / stairs / pyramid を共通の土台（`kind: "figure"`、契約 @3）で描き、差・変化・理由・条件が図だけで読めるようにする。これで13種類すべてが新しい描き方になる。

**Architecture:** 段階1・2の一方向の流れ（IR → 場面 → `check_scene` → SVG → 完成 HTML の検査）に、図を6つ足す。差・倍率・変化の率はビルドが `Decimal` で計算し、作成者には書かせない。新しい見た目は3つ目の CSS に置き、公開済みの2つは凍結する。

**Tech Stack:** Python 3 標準ライブラリのみ、bash。pytest は開発時だけ。Chrome は「あれば使う」。

**Spec:** `docs/superpowers/specs/2026-12-28-diagram-foundation-design.md`（§5〜§8、§10、§11 段階3、§12〜§14、§18）。食い違ったら spec が正。見た目の基準は承認済みの見本 `.visual-explain/mocks/2026-12-29-phase3-figures.html`（git 管理外。コードは流用しない）。

## Global Constraints

- 外部依存を足さない。Chrome がない・起動しない・時間切れなら、何も表示せずに飛ばす。自動テストは Chrome なしで通る。
- **`assets/components/` の既存 CSS（`figure-v3.css` と `figure-v3-2.css` を含む）と digest、`skeleton.html`、`skeleton-v1〜v4` は1バイトも変えない。** 段階1・2で作った資料も含め、生成済みの資料は `check.sh` に合格し続ける。
- 配色は既存トークンと、それを薄めた色だけ。色だけで意味を伝えず、記号か言葉を必ず添える。
- 上限: `claim` 40字、名前 12字、理由（waterfall）30字1文、条件（stairs）と理由（pyramid）20字、単位 6字、軸の名前 8字、図の高さ 520px（幅 1080px のとき）、`details` 2件。bars は 2〜10本、kpi は 1〜4個、slope は 1〜5本、waterfall の増減は 2〜5件、stairs は 3〜5段、pyramid は 3〜4層。超えたら切り詰めず、縮めず、止めて直し方を返す。
- 数値は JSON の数値だけを受け、`Decimal` で扱う（`validation._number` と同じ規則。binary float は断る）。棒は必ず0から始め、負の値は受け付けない。0でない量の棒は最低2px。
- **作成者が書いた数値と、ビルドが計算した数値を混ぜない。** 倍率・差・変化の率・いちばん大きい増減は計算だけで出し、IR に欄を作らない。
- 線は直角（slope の変化の線だけは斜め）。座標は整数。JavaScript なしで全体が読める。動きは入れない。
- 関係を散文から推測しない。`visual-stage` profile は @2 のまま変えない。
- コードのコメントと docstring は英語、診断とスキル文書は日本語。コミットは conventional commits ＋ `(ve)`。
- 未追跡の `docs/investigations/2026-10-07-akapen-reverse-engineering/` と `scripts/_jarvis-voice-settings.assembly.json` には触れず、`git add` は必ずファイル名を指定する。
- このリポジトリは公開。`../my-jarvis` は読むだけで、中身（数値を含む）をテスト入力・文書・コミット・PR 本文に写さない。見本の 1-A・1-B・3 の数値もここに当たるので、テストには作った数値を使う。

**テストの走らせ方**（以下 `T`）:

```bash
cd skills/visual-explain/scripts
T() { uv run --no-project --python /usr/bin/python3 --with pytest --with pytest-xdist python -m pytest -q "$@"; }
T tests -n auto & bash check.sh --selftest & wait
```

着手時の基準値（main `3c9c71b`、Chrome のある PC）: `1830 passed, 314 subtests passed` / `selftest: 38 passed, 0 failed`。各タスクの終わりに、全テストと selftest が失敗0であることを確かめてからコミットする。

## Review Focus

1. **差が小さい・片方が0・単位が% の2本を比べる** → 「1.0倍」「0で割った倍率」「%の%」を出さず、意味の通る言い方にする。Task 2。
2. **slope で複数の値がほぼ同じ** → 数値と名前が重ならず、どの線のものか分かる。Task 4。
3. **増える waterfall（売上など）で、理由の文が次の棒に重なる** → 重ならない側へ置く。Task 5。
4. **小さいほどよい指標（時間・件数）** → 減ったことを悪い色で見せない。Task 3。
5. **4個並べた kpi に、桁の多い数値と長い単位** → 隣にはみ出さないか、直し方つきで止まる。Task 3。

## File Structure

| ファイル（`skills/visual-explain/` から） | 責任 |
|---|---|
| `assets/components/figure-v3-3.css`（新規） | 段階3の図の見た目 |
| `scripts/ve_components/figures/amounts.py`（新規） | 棒の長さ、差、倍率、変化の率の計算と言葉 |
| `scripts/ve_components/figures/measures.py`（新規） | 段階3の6図の IR の契約 |
| `figures/bars.py` / `kpi.py` / `slope.py` / `waterfall.py` / `stairs.py` / `pyramid.py`（新規） | IR → 場面 |
| `figures/model.py` / `scene.py` / `parts.py` / `render.py` / `checks.py` / `reader.py` / `validation.py` / `evidence.py` / `grid.py`（変更） | 部品の追加と共有 |
| `repetition.py` / `registry.json` / `references/assembly.schema.json`（変更） | 既存の流れへの接続 |

---

### Task 1: 部品、計算、見た目の土台

**Files:**
- Create: `assets/components/figure-v3-3.css`, `figures/amounts.py`, `scripts/tests/test_figure_amounts.py`, `scripts/tests/figure-phase2-doc.html`（着手時のコードで `figure-valid-mixed.json` から作った完成 HTML）
- Modify: `registry.json`, `figures/scene.py`, `figures/render.py`, `figures/checks.py`, `figures/parts.py`, `figures/evidence.py`, `figures/grid.py`
- Test: `test_figure_scene.py`, `test_figure_render.py`, `test_figure_checks.py`

**Interfaces（Produces）:**

```python
# amounts.py
def length(value: Decimal, peak: Decimal, longest: int) -> int        # ROUND_HALF_UP; at least 2 unless value is 0
def signed(value: Decimal, unit: str) -> str                          # "+3分" / "−18分"（U+2212）; unit "%" becomes "ポイント"
@dataclass(frozen=True)
class Gap:
    headline: str                                                     # "8.8倍" / "1/90" / "+40%" / "差 12件" / "同じ"
    note: str                                                         # "差 31秒"; empty when the headline already says it
def gap(base: Decimal, main: Decimal, unit: str) -> Gap
def change(before: Decimal, after: Decimal, unit: str) -> str         # "−10秒（−20%）" / "変わらない"
```

- `gap` の決まり: 等しければ `同じ`。`base` が0か、単位が `%` なら `差 …` だけ。`main ÷ base` が2以上なら `N倍`、2分の1以下なら `1/N`、その間は変化の率（`+40%`）。`main` が0なら `差 …` だけ。N は10未満なら小数1桁（`.0` は消す）、10以上は整数。率は整数で、丸めて0になるなら `差 …` だけ。四捨五入はすべて `ROUND_HALF_UP`。
- `change` は、単位が `%` か `before` が0なら率を付けない。率が丸めて0になるなら付けない。
- `Trend(start: Point, end: Point, key: bool)` と `Scene.trends`。`<polyline class="ve-fig-trend">` と、両端の `<circle class="ve-fig-dot">`（半径5、`key` は6）で描き、`<g data-ve-trend>` に入れる。`check_scene` は、文字が線にも点にも触れないことを斜めの線分のまま確かめる。
- `Box.shape` に `"tier"`、`Box` に `slant: int = 0`（上辺が左右それぞれ `slant` だけ内側に入る台形）。`text_area` は上辺の幅を使う。
- `number_labels` と `Canvas.number` に `unit_font: int = UNIT_FONT`。`Canvas.amount(value: str, unit: str, *, left: int | None = None, right: int | None = None, center: int | None = None, baseline: int, font: int, unit_font: int, max_width: int, role: str = "value") -> None`（どれか1つの位置で数値と単位を置く）。
- `render.style_assets`: 段階1の3図は1つ、段階2の4図と小図は2つ、段階3の6図は3つ。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_gap_says_what_a_reader_would_say(self):
    for base, main, unit, expected in (
        ("5", "40", "秒", Gap("8倍", "差 35秒")), ("4", "35", "秒", Gap("8.8倍", "差 31秒")),
        ("900", "10", "KB", Gap("1/90", "差 890KB")), ("100", "140", "件", Gap("+40%", "差 40件")),
        ("100", "70", "件", Gap("−30%", "差 30件")), ("0", "12", "件", Gap("差 12件", "")),
        ("12", "0", "件", Gap("差 12件", "")), ("7.5", "45.3", "%", Gap("差 37.8ポイント", "")),
        ("1000", "1001", "件", Gap("差 1件", "")), ("20", "20", "件", Gap("同じ", ""))):
        with self.subTest(base=base, main=main):
            self.assertEqual(gap(Decimal(base), Decimal(main), unit), expected)

def test_change_keeps_percent_points_apart(self):
    self.assertEqual(change(Decimal("50"), Decimal("40"), "分"), "−10分（−20%）")
    self.assertEqual(change(Decimal("50"), Decimal("40"), "%"), "−10ポイント")
    self.assertEqual(change(Decimal("0"), Decimal("4"), "件"), "+4件")
    self.assertEqual(change(Decimal("4"), Decimal("4"), "件"), "変わらない")
```

ほかに `test_phase_1_and_2_documents_still_pass`（`figure-phase1-doc.html` と `figure-phase2-doc.html`）、`test_released_stylesheets_are_frozen`（`figure-v3.css` は `025efde7…b14a2`、`figure-v3-2.css` は `cf5ee61d…89fb`。全桁を書く）、`test_each_phase_carries_only_its_stylesheets`、`test_text_may_not_touch_a_slanted_trend`、`test_a_trend_whose_end_misses_its_dot_is_refused`（完成 HTML の検査）、`test_a_tier_leaves_its_corners_free`、`test_a_grid_is_laid_out_once_per_build`（`_ways` の呼び出しを数える）。

- [ ] **Step 2: 失敗を確かめる** — `T tests/test_figure_amounts.py tests/test_figure_scene.py tests/test_figure_render.py tests/test_figure_checks.py`
- [ ] **Step 3: 実装する。** `evidence.py` の `_length` は `amounts.length` に替えず残す（段階1の図の出力を変えないため）。`grid_scene` は `functools.lru_cache(maxsize=32)` で、検査時と描画時の二重計算をなくす。CSS の値は見本に合わせる: 主役の棒 `--dg-primary`、比べる相手 `--dg-primary-mid`、ほかの棒 `--dg-primary-light`、差の線と文字 `--dg-emphasis`、逆向きの増減は `--bg` の面に `--dg-negative` の枠2px、未到達の段は `--dg-line` の点線の枠
- [ ] **Step 4: 全テストと selftest を通し、コミット** — `feat(ve): add the shared parts for the phase 3 figures`

---

### Task 2: bars

**Files:** Create `figures/measures.py`, `figures/bars.py`, `scripts/tests/test_figure_bars.py`。Modify `figures/model.py`（`FORMS` に `"bars"`）、`figures/validation.py`、`figures/render.py`、`references/assembly.schema.json`、`tests/figure_ir.py`（`bars_section()`）。以下の各タスクも同じ接続先を変える。

**IR:** `"bars": {"unit": "秒", "items": [{"name": "0回", "value": 5}, …], "compare": {"base": "0回", "main": "3回以上"}}`。`compare` は必須で、比べる2本がなければ `"none"`。ないときの診断: `結論に関わる2本を compare に書いてください（base が比べる相手、main が主役）。差を示す必要がなければ "none" と書いてください`。書いた順に並べる。名前の重複と、同じ名前どうしの比較は止める。

**Interfaces（Produces）:** `Amount(name: str, value: Decimal)`、`BarsFigure(unit, items: tuple[Amount, ...], compare: tuple[int, int] | None)`（base, main の順）、`measures.read_bars(raw: dict, read: Reader) -> BarsFigure`、`layout_bars(figure) -> tuple[Scene, ...] | list[str]`（`(wide, narrow)`）。`validation._number` は `reader.Reader.number(raw: object, where: str, low: int = 0) -> Decimal | None` へ移し、両方から使う。

**配置（wide）:** 1本52px。名前 x 0〜214（16px）、棒 x 230 から最長 520px・高さ28px、数値は棒の先から12px（20px、単位13px）。差は x 900 の縦線で2本の行を結び（両端は数値の右14pxから水平に出る。`Bar` 役割 `gap`、太さ2px）、x 920 に `Gap.headline`（30px）と `note`（14px）。間の行の棒と数値は x 880 を越えない。`main` は `current`、`base` は `pair`、ほかは `base`。
**（narrow）:** 1本ごとに、名前と右寄せの数値、その下に全幅の棒（16px）。`main` の棒の下に `0回と比べて 8倍（差 35秒）`。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_the_gap_joins_exactly_the_two_rows(self):
    wide, _ = layout_bars(SEVEN)                          # compare first and last
    (upright,) = [bar.rect for bar in wide.bars if bar.role == "gap" and bar.rect.height > 2]
    self.assertEqual((upright.y0, upright.y1), (26, 6 * 52 + 27))
    self.assertEqual(check_scene(wide), [])

def test_bars_keep_the_ratio_from_zero(self): ...          # 5 of 40 -> 65px of 520, all start at x 230
def test_compare_is_required_and_names_two_rows(self): ...
def test_ten_rows_fit_in_520px(self): ...
def test_a_float_or_a_negative_value_is_refused(self): ...
def test_a_wide_number_never_reaches_the_gap_line(self): ...  # 1,234,567,890 with a unit of 6 characters: drawn clean or refused
```

- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装する。** 読み上げ用の一覧は `3回以上: 40秒`、最後に `0回と3回以上の差: 8倍（差 35秒）`
- [ ] **Step 4: @2 の bars を CLI で作っていた既存テストを `figure_doc.build_old_document` に直す。** テストが守っている内容は減らさない（以下の各タスクも同じ）
- [ ] **Step 5: 全テストと selftest を通し、コミット** — `feat(ve): draw bars figures with the gap that matters`

---

### Task 3: kpi

**Files:** Create `figures/kpi.py`, `scripts/tests/test_figure_kpi.py`

**IR:** `"kpi": {"items": [{"name": 12字, "value": 94, "unit": "%", "target": 90, "better": "up"}, {"name": …, "value": 4, "unit": "回", "previous": 12, "better": "down"}]}`。`target` か `previous` のどちらか1つと、`better`（`up` / `down`）は必須。どちらもないときの診断: `目標（target）か前回（previous）の値を書いてください。比べる相手がなければ kind: "points" で value に数値を書けます`。

**Interfaces（Produces）:** `Measure(name, value, unit, reference: Decimal, kind: str, better: str)`（`kind` は `target` / `previous`）、`KpiFigure(items)`、`measures.read_kpi`、`kpi.verdict(item: Measure) -> tuple[str, bool]`、`layout_kpi -> (wide, narrow)`。

`verdict` の言葉（2つ目は良い方か）: 目標に届いた `✓ 目標に届いた（+4ポイント）`、ちょうど `✓ 目標ちょうど`、届かない `△ 目標まであと 0.8秒`。前回との差 `▲ 3件増えた（よい方へ）` / `▼ 8回減った（悪い方へ）`、同じ `前回と同じ`（良い方として扱う）。良い方は `--dg-emphasis`、そうでなければ橙の文字。

**配置（wide）:** 高さ196px を個数で等分し、間に縦の罫線。名前16px、数値48px（単位23px）、棒の最長は欄の幅−48px。`target` は現在の棒（16px）と、目標の位置の縦の印（3×28px）と `目標 90%`。単位が `%` で値と目標が100以下なら0〜100の薄い下地を敷き、それ以外は値と目標の大きい方を最長にして下地は敷かない。`previous` は現在と前回の棒2本（14px）と `前回 12回`。最後に `verdict`（16px 太字、2行まで）。
**（narrow）:** 1個ずつ縦に積む。

- [ ] **Step 1: 失敗するテストを書く** — `test_verdict_words`（上の全部の言い方を表で）、`test_less_time_is_good_news`、`test_target_and_previous_together_are_refused`、`test_a_measure_without_reference_is_sent_to_points`、`test_four_measures_with_long_numbers_stay_in_their_columns`（`12,345,678` と6字の単位。きれいに描くか、直し方つきで断る）、`test_a_percentage_over_100_has_no_ground`、`test_the_target_label_stays_inside_the_column`（目標が0と最大のとき）
- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、全テストと selftest を通す**
- [ ] **Step 4: コミット** — `feat(ve): draw kpi figures against a target or the last time`

---

### Task 4: slope

**Files:** Create `figures/slope.py`, `scripts/tests/test_figure_slope.py`

**IR:** `"slope": {"from": 12字, "to": 12字, "unit": "秒", "items": [{"name", "from": 50, "to": 40}], "highlight": 名前 | "none"}`。`highlight` は必須（診断は matrix と同じ言い方）。

**Interfaces（Produces）:** `SlopeItem(name, before: Decimal, after: Decimal)`、`SlopeFigure(before_name, after_name, unit, items, highlight: int | None)`、`measures.read_slope`、`layout_slope -> (wide, narrow)`。

**配置（wide）:** 高さ330px。左の軸 x 330、右の軸 x 720、値の範囲は y 66（最大値）〜304（0）。名前 x 0、左の数値は x 306 に右寄せ、右の数値は x 744 から、変化（`amounts.change`）は x 860 から。同じ側の数値は30px以上離し、点からずらした数値には点から細い線を引く。ずらすときは、値の大きい順を保つ。強調する線は太さ5px の `--dg-primary-mid`、変化の文字は `--dg-emphasis` の太字。ほかは2px の `--dg-line`。
**（narrow）:** 項目ごとに、名前と右寄せの変化、その下に0から始まる棒2本（薄い方が前、濃い方が後）と数値。最後に `薄い棒: …／濃い棒: …`。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_labels_of_nearly_equal_values_stay_apart_and_in_order(self):
    wide, narrow = layout_slope(FIVE_CLOSE)                # 10, 10.1, 10.2, 10.3, 10.4 on both sides
    self.assertEqual([check_scene(wide), check_scene(narrow)], [[], []])
    left = [label for label in wide.labels if label.role == "value" and label.x < 330]
    self.assertEqual([label.text for label in sorted(left, key=lambda label: label.y)], ["10.4", "10.3", "10.2", "10.1", "10"])

def test_no_label_touches_a_dot_or_a_trend(self): ...      # crossing lines, spec 1: the dot over 「終了」
def test_same_values_say_unchanged(self): ...
def test_all_zero_is_drawn_flat(self): ...
def test_highlight_is_required_and_known(self): ...
```

- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、全テストと selftest を通す**
- [ ] **Step 4: コミット** — `feat(ve): draw slope figures that say how much changed`

---

### Task 5: waterfall

**Files:** Create `figures/waterfall.py`, `scripts/tests/test_figure_waterfall.py`

**IR:** `"waterfall": {"unit": "分", "start": {"name", "value"}, "steps": [{"name", "delta": -18, "reason"?: 30字1文}], "end": {"name", "value"}}`。
- `start + Σdelta` が `end.value` と違えば止める: `増減を足すと 14分 ですが、end は 15分 です。数値を確かめてください`。途中か終わりで0を下回るもの、`delta` が0のものも止める。
- `reason` は、絶対値がいちばん大きい増減にだけ、必ず書く。ない・別の所にあるときの診断: `いちばん大きい増減は '記録を1回にする'（−18分）です。その理由を、この増減の reason に書いてください`。同じ大きさが複数あれば、そのうち1つに書く。

**Interfaces（Produces）:** `Step(id, name, delta: Decimal, reason: str)`、`WaterfallFigure(unit, start: Amount, steps, end: Amount)`、`measures.read_waterfall`、`layout_waterfall -> (wide, narrow)`。

**配置（wide）:** 高さ400px、底は y 354、いちばん高い所は y 70。列の幅は `1080 // 本数`、棒の幅は `min(列の幅−36, 130)`。始めと終わりは `current`、増減は `step`（薄い）、いちばん大きいものは `step-key`（`--dg-primary-mid`）、全体の向き（`end−start` の符号）と逆の増減は `against`（橙の枠）。始めと終わりが同じなら、逆向きはない。棒の間は点線でつなぐ（`Bar` 役割 `joint`、1px）。数値は棒の上、名前は底の下（2行まで）。いちばん大きい増減の数値の上に `いちばん効いた`（逆向きなら `いちばん大きい逆向き`）。理由は幅 240px・2行で、その右上 → 左上 → 図のいちばん上の段、の順に、棒と文字に触れない最初の場所へ置く。
**（narrow）:** 1本ごとに名前と右寄せの数値、その下に全幅の下地と棒。理由は、いちばん大きい増減の棒の下。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_the_reason_finds_a_free_place(self):
    for figure in (FALLING, RISING, UP_THEN_DOWN, BIGGEST_FIRST, BIGGEST_LAST):
        wide, narrow = layout_waterfall(figure)
        self.assertEqual([check_scene(wide), check_scene(narrow)], [[], []])

def test_steps_must_add_up_to_the_end(self): ...
def test_the_biggest_step_needs_the_reason(self): ...      # missing, on another step, two reasons
def test_growth_in_a_growing_total_is_not_marked_against(self): ...
def test_every_bar_starts_where_the_last_one_ended(self): ...
def test_a_total_below_zero_is_refused(self): ...
```

- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、全テストと selftest を通す**
- [ ] **Step 4: コミット** — `feat(ve): draw waterfall figures with the step that mattered most`

---

### Task 6: stairs

**Files:** Create `figures/stairs.py`, `scripts/tests/test_figure_stairs.py`。Modify `figures/scene.py` / `render.py` / `checks.py`（矢じりだけの部品 `Tip` と `Scene.tips`。文字と重ならないことも確かめる）

**IR:** `"stairs": {"steps": [{"name": 12字, "toNext": 20字}, …, {"name"}], "now": 名前 | "none"}`。書いた順に低い段から高い段へ。`toNext`（次の段へ上がる条件）は最後の段以外で必須、最後の段では断る。`now` は必須で、当てはまる段がなければ `"none"`。

**Interfaces（Produces）:** `StairStep(id, name, to_next)`、`StairsFigure(steps, now: int | None)`、`measures.read_stairs`、`layout_stairs -> (wide, narrow)`。

**配置（wide）:** 段の幅は `1080 // 段数`（間4px）、いちばん低い段の高さ74px、1段ごとに66px上がる。段は箱で、役割は `reached`（薄い）/ `now`（濃紺。名前の下に `いまここ`）/ `ahead`（点線の枠）。`now` が `"none"` ならすべて `reached`。条件（14px、2行まで）は低い方の段の上に右寄せで置き、右端の上向きの矢印（`Bar` 役割 `climb` と `Scene` の矢じり部品 `Tip(x, y)`。上向きだけ）を添える。`now` から次への矢印と条件だけ `--dg-emphasis` で太くする。
**（narrow）:** 高い段を上にして縦に積み、低い段ほど左へ22pxずつ広げる。段の間に矢印と条件。

- [ ] **Step 1: 失敗するテストを書く** — `test_each_step_is_higher_than_the_last`、`test_five_steps_with_full_conditions_stay_apart`、`test_only_the_next_climb_stands_out`（`now` が最後の段なら強調なし）、`test_conditions_are_required_below_the_top`、`test_now_is_required_and_known`、`test_the_narrow_picture_keeps_the_top_on_top`
- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、全テストと selftest を通す**
- [ ] **Step 4: コミット** — `feat(ve): draw stairs with the condition for the next step`

---

### Task 7: pyramid

**Files:** Create `figures/pyramid.py`, `scripts/tests/test_figure_pyramid.py`

**IR:** `"pyramid": {"axis": 8字（上ほど何か。例「上ほど先に守る」）, "tiers": [{"name": 12字, "why": 20字}]}`。上から順に書く。`why`（なぜその順か）はすべての層で必須。

**Interfaces（Produces）:** `Tier(id, name, why)`、`PyramidFigure(axis, tiers)`、`measures.read_pyramid`、`layout_pyramid -> (wide, narrow)`。

**配置（wide）:** 中心 x 300、上辺150px、いちばん下の底辺560px、1層92px（間6px）、上に `axis`（13px）。層は `Box(shape="tier")` で、役割はいちばん上が `step`、ほかは `soft`。右の辺の中ほどから10px離れた所から x 640 まで罫線を引き、x 656 に `why`（16px。いちばん上だけ太字）。
**（narrow）:** 中央寄せの四角の箱を、幅 214px から 358px まで等間隔に広げて縦に積み、それぞれの下に `why`。

- [ ] **Step 1: 失敗するテストを書く** — `test_tiers_widen_downwards_without_gaps_in_the_slope`、`test_full_length_names_fit_the_top_tier`、`test_every_tier_says_why`、`test_two_tiers_are_refused`、`test_the_axis_is_drawn`
- [ ] **Step 2: 失敗を確かめる**
- [ ] **Step 3: 実装し、全テストと selftest を通す**
- [ ] **Step 4: コミット** — `feat(ve): draw pyramids that say why the order holds`

---

### Task 8: 書き方の一本化と文書

これで13種類すべてが `kind: "figure"` になる。

**Files:** `figures/validation.py:290`、`repetition.py:113`、`tests/figure-valid-mixed.json`、`SKILL.md`、`references/patterns.md`、`references/design-system.md`、リポジトリの `CLAUDE.md`

- [ ] **Step 1: 診断。** `figure の form は … のどれかです` の後ろの「ほかの形式は kind: "canonical" で書いてください」を消す。`test_every_form_is_a_figure`（`set(FORMS)` が registry の component と一致し、`strict` の新しい資料では canonical が1つも通らない）を足す
- [ ] **Step 2: 言い換えの検査。** `_figure_texts` に `reason`・`toNext`・`why` を足す
- [ ] **Step 3: `patterns.md`。** 先頭の表をすべて `kind: "figure"` にし、6図の最小の例と、紛らわしい図の選び分け（bars と kpi、slope と waterfall、stairs と chevron、pyramid と enumeration）を1行ずつ足す。「倍率や差は書かない。ビルドが計算する」と明記する。canonical の組み立て例は「`visual-stage` だけの古い書き方」として末尾にまとめる
- [ ] **Step 4: `SKILL.md` / `design-system.md` / `CLAUDE.md`。** 図の書き方を1通りに直し、上限の表、3つ目の CSS、`amounts.py` / `measures.py` を足す。新しい資料の作成者が canonical の説明を読まなくて済む順番にする
- [ ] **Step 5: `test_figure_docs.py` が6図の例も作ることを確かめ、コミット** — `docs(ve): write every figure the same way`

---

### Task 9: 完了の確かめ（spec §14 のうち段階3の分）

- [ ] **Step 1: 崩れの再現入力。** spec §1 の slope（点が「終了」に重なる）を `test_figure_limits.py` に足し、`check_scene` と描画測定が0件であることを確かめる
- [ ] **Step 2: 上限の入力。** 6図 × 最小・上限いっぱい・長い英単語の18件を足し、ビルドの成功か、直し方つきの診断に固定する。描けたものを幅 1280 と 390、明暗で撮り、すべて目で確認する。見本と並べて、違う所があれば直すか理由を書く
- [ ] **Step 3: 乱数での確認。** 上限内の数値で6図を各200件作り（固定 seed、合わせて1分以内）、描けたものは `check_scene` と `check_figures` が0件、描けないものは直し方つきの診断であることをテストにする
- [ ] **Step 4: 実物を作る。** `../my-jarvis/.visual-explain/` の `2026-10-20-jarvis-latency-bottleneck` と `2026-10-11-rust-ts-split`（どちらも `.assembly.json`）を読み、残っている古い図をすべて新しい図に直して、`.visual-explain/2026-12-29-phase3-<元の slug>.html` として出す。kpi / waterfall / stairs / pyramid は過去に使われていないので、一般的な題材（数値は作り物と本文に明記）の資料を1つ書き、`2026-12-29-phase3-four-figures.html` として出す
- [ ] **Step 5: 性能の低いモデルでの確認。** Haiku のサブエージェント3つに、同じ元資料（段階3の図のうち4つ以上が合う一般的な題材）と更新後の `SKILL.md` だけを渡す。依頼文に「親の作業 board-kut7 の一部なので、チケットを作らない」と書く。3回とも、診断を受けた直しが3回以内で完成し、崩れがなく、図の数値が元資料と一致すること。失敗したら診断か `patterns.md` を直して、3回ともやり直す。**このあと配置や診断を変えたら、もう一度3回やり直す**
- [ ] **Step 6: 最終確認。** 全テスト（Chrome なし・あり）、selftest。このリポジトリと `../my-jarvis` の生成済み HTML（段階1・2の作り直しを含む）の `check.sh` の結果が、着手前のコミットと今で同じこと
- [ ] **Step 7: コミット** — `test(ve): pin the phase 3 limits and past breakages`
- [ ] **Step 8: PR を作る。** `feat/diagram-phase3` を push し、`main` 向けの PR を作る。本文は、変わったこと、確かめた結果（件数、できなかったこと）、自分で決めたこと、作った3件の場所。**本人の納得を得るまで段階4へ進まない**

## 段階3に入れないもの

「場合を選ぶ」「順に現れる」「見せる」（段階4）。`points` / `enumeration` で一部の項目だけに数値があるときの空きは、承認された見た目のまま変えない。幅のある値（「3〜6週」）の bars は作らない（evidence-map の `range` を使う）。
