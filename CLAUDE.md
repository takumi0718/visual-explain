# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## リポジトリ概要

visual-explain は、複雑な提案・仕組み・調査結果を自己完結型の単一 HTML 資料へ変換する Agent Skill。実体は `skills/visual-explain/` 以下にあり、エージェント向けワークフロー定義（`SKILL.md`）と、決定論的な Python ビルド/検証パイプライン（`scripts/`）の二層で構成される。外部アセット・ビルド依存・追加パッケージは意図的に排除しており、ビルドと検証は Python 標準ライブラリだけで動く（開発時の pytest のみ例外）。

## コマンド

```bash
# 全テスト（2010件前後）— 必ず scripts/ から python -m pytest のモジュール形式で実行する。
# テストは ve_components を cwd 経由で import するため、他ディレクトリからは collection が失敗する。
# pytest は開発時だけ uv で一時的に用意する（環境へは入れない）。
cd skills/visual-explain/scripts
uv run --no-project --python /usr/bin/python3 --with pytest --with pytest-xdist python -m pytest tests -q -n auto

# 単一ファイル / 単一テスト（上の uv run … python -m pytest に続けて）
#   tests/test_matrix_renderer.py -q
#   tests/test_component_checker.py -k <name> -q

# テストは既定で Chrome を使わない（描画測定そのもののテストだけは、Chrome があれば1つずつ動く）。
# すべてのビルドを Chrome 付きで通すときは、メモリを使い切らないよう並列を2までにする。
#   VE_CHROME=$(command -v google-chrome) uv run … python -m pytest tests -q -n 2

# checker のセルフテスト（fixture との診断メッセージ完全一致を検証）
bash skills/visual-explain/scripts/check.sh --selftest

# 資料のビルド（assembly IR JSON → 単一 HTML。全検査通過後のみ atomic write）
python3 skills/visual-explain/scripts/build_explainer.py --assembly <IR.json> --output <絶対パス>

# 生成 HTML の検証（経路自動検出・四層）。legacy 直書き文書のみ --type を明示
bash skills/visual-explain/scripts/check.sh <html>
bash skills/visual-explain/scripts/check.sh <html> --type <proposal|system|research>
```

CI はない。マージ前はテスト全通過と `check.sh --selftest` を手元で確認する。

## アーキテクチャ

### 不可侵の骨格（最重要の不変条件）

生成 HTML は `assets/skeleton.html` から作られ、可変になれるのは次の 3 種類のスロットだけ。

- `<!-- TITLE:BEGIN/END -->` と `<!-- CONTENT:BEGIN/END -->` の区間（生成コンテンツ）
- `VE-CONTROLLED:COMPONENT-STYLES / COMPONENT-SCRIPTS` スロット（ビルド時にハッシュ検証済みのコンポーネントアセットを注入）

それ以外の固定領域は checker が skeleton と SHA-256 でバイト一致比較する。skeleton は版ごとに不変で、最新版が `assets/skeleton.html`（`<html data-ve-skeleton="N">`）、旧版は `assets/skeleton-vN.html` に凍結する。checker は文書が宣言する版と照合する。つまり skeleton の 1 バイトの変更もチェッカー・全テスト・既存生成物に波及する。生成 HTML を手で直すことは禁止で、修正は常に IR を直して再ビルドする。v3 は問いカード・指摘層・回収パネルの固定 JS を持つ。v4 は見た目の刷新（1.25 倍刻みの書体、主ボタン、アイコンのテーマ切替、16px 余白、matrix のカード化、横型 chevron）で、v2・v3 は `assets/skeleton-v2.html` / `assets/skeleton-v3.html` に凍結した。v5 は本文と図を 1080px の同じ幅に揃え、ルート文字を 16px に固定し、英単語の途中で改行しない版で、v4 は `assets/skeleton-v4.html` に凍結した。v6 は図の動きと「見せる」を持つ版で、v5 は `assets/skeleton-v5.html` に凍結した。component CSS の digest は全版で共有されるため、見た目の変更は skeleton 側に置き、`assets/components/*.css` は変えない。

### ビルドパイプライン（`scripts/build_explainer.py` → `ve_components/`）

assembly IR（JSON）を入力に、次の単一経路で HTML を生成する。

```
validation.py（schema/契約検証・型付きセクション位置不変条件。figure / points は figures/validation.py）
→ text_gate.py（新しい資料だけ: 図にするか、textReason を書かせる。分かれ道のある flow には cases か casesReason を書かせる。13形式すべての @2 と、選択肢の小図の @2 も断る。visual-stage profile は除く）
→ registry.py（relationship 宣言による候補絞り込み＝集合包含のみ・明示選択の検証）
→ document_sections.py（first-screen / closing / ask / overview マーカー一覧の信頼レンダラ）＋ renderers/（canonical）＋ figures/（figure / points）
→ assembly.py + flatten.py（canonical/compatibility/narrative/typed 共通の composer/flattener）
→ checker.py + document_checks.py + final_checks.py（最終検査・検査群③）
→ render_probe.py（新しい資料だけ: Chrome があれば実際に描いて測る）→ 全通過後にのみ atomic write
```

- 新しい資料だけの検査（`text_gate.py` と `render_probe.py`）は `build_to_path`（CLI）からだけ動く。`build_document` は既定では行わない純粋な関数で、@2 の描画を守るテストはこれを直接呼ぶ（`new_document=True` で関門だけを足せる）。`check.sh` は既存の資料にこの2つを求めない。
- `figure` / `points`（契約 @3）は `figures/` の別経路で、registry の候補選択・`relationship`・`sequence` を使わない。IR は意味だけを持ち、形式ごとの `flow.py` / `evidence.py` / `enumeration.py` / `matrix.py` / `chevron.py` / `tree.py` / `grid.py` / `bars.py` / `kpi.py` / `slope.py` / `waterfall.py` / `stairs.py` / `pyramid.py` が整数座標の `Scene` を返し、`scene.py` の `check_scene` が重なり・線の端・文字の収まり・高さ 520px・合流した線が書いていないつながりに見えないこと（`unwritten_ways`。経路選びと完成 HTML の検査も同じ判定を使う）を確かめ、`render.py` が SVG にする。`checks.py` は完成 HTML だけから箱と線を読み直す（IR を見ない）。文字幅は `text.py` の見積もりで、切り詰めや縮小はしない。線の経路とラベルの場所は `routing.py` の `connect` が決め、`flow.py` と `grid.py` は候補の道を好みの順に渡すだけ。契約の読み取りは `reader.py`（共通）と `validation.py` / `forms.py` / `measures.py`（形式ごと。`measures.py` は量・段・優先の6形式）。差・倍率・変化の率・棒の長さは `amounts.py` が `Decimal` と `ROUND_HALF_UP` で計算し、IR に書く欄は作らない。部品はどれも読む順の番号 `step` を持ち（配置が付け、`scene.py` の `renumber` が 1 からの連番にする。0 は動かない下地）、SVG の `data-ve-step` になる。flow の `cases`（場合。`way` は通る箱の id の並び）は図の後ろの一覧 `ol.ve-cases` になり、`figure` の `data-ve-cases` が件数を持つ。`checks.py` は v6 以降の文書で、番号の連番・線が箱より先に出ないこと・場合の道が線とつながることを確かめる。CSS は `assets/components/figure-v3.css`（公開済み。1バイトも変えない）、`figure-v3-2.css`（段階2の4形式と小図。公開済み。1バイトも変えない）、`figure-v3-3.css`（段階3の6形式）で、順番と digest は `registry.json` の `figureStyles`。
- 図の動きと「見せる」は skeleton v6 の固定 JS が持つ。計算だけの中核は `tests/runtime/figure_motion.js` が正本で、skeleton に1字も違わず写す（`decision_engine.js` と同じ）。隠す CSS（`.ve-wait`）と「見せる」の CSS は `@media screen` の中だけに置き、印刷では必ず「読む」の形で全体が出る。紙の幅はスマホの規則に当たるので、`@media print` で PC 用の絵を紙の幅に縮め、改ページで見出しと絵を分けない（`PaperTest` が本物の PDF で確かめる）。
- `render_probe.py` は幅 1280 と 390、「見せる」の 1280×720 を、それぞれ明暗で測る。Chrome が無い・落ちた・時間切れのとき何も表示せずに飛ばす。`VE_CHROME` が空文字なら使わない、パスならそれを使う。測定用の JavaScript は成果物に入れない。
- セクションは `first-screen`（先頭・ちょうど1）/ `narrative`（限定 HTML の散文）/ `figure`・`points`（@3 の図。`claim` が h2 になる）/ `canonical`（古い書き方の図。新しい資料では `visual-stage` だけ）/ `compatibility`（legacy HTML・`provenance` 必須）/ `ask` / `closing`（末尾・ちょうど1）で、読み順に並ぶ。`document.type` / `document.profile` は IR 必須で、first-screen wrapper の data 属性として自己表明する。
- 回収パネル（`decision-panel`）は `document_sections.py` が closing の後に常に1つ生成する（v3 以降）。パネルは IR に書かず、DOM 上の decision ask option-id から `compute_ask_digest_from_pairs` で計算した digest を自己保持し、検査群③が再照合する。content 内の `p, h2, h3, li, figure, blockquote, pre, table` には `review_blocks.py` が `data-ve-blk`（1 からの連番）を付け、checker は同じ規則で再計算して照合する（v3 以降の文書のみ）。decision ask は `benefit` / `tradeoff` / `defaultId` / `evidence` 必須、1資料4問まで。
- canonical 13 形式（@2。新しい資料では `visual-stage` profile だけが使い、ほかは生成済みの資料の検査のために残す）: `matrix` / `flow` / `enumeration` / `chevron` / `pyramid` / `stairs` / `logic-tree` / `waterfall` / `slope` / `evidence-map` / `bars` / `kpi` / `grid-diagram`。定義は `assets/components/registry.json`、CSS は `assets/components/*.css`。
- grid-diagram@2: 幾何は `grid_layout.py`（validation / renderer / checker が共有）。重なり・囲みの境界またぎ・線の横切り・線ラベル同士や囲みラベルとの重なり・文字の収まり・参照切れ（id 重複は全モードで検出）は fail-closed の診断で、自動再配置はしない。`markers` は first-screen の全体図にだけ書け、overview の番号と一致必須。decision の選択肢は `figure`（3×3 以内・1〜9 ノード・markers なしの小図）を持てる（取り下げていない選択肢は全員付けるか全員付けない）。新しい書き方の小図は `figures/render.py` の `render_thumb` が描き、`figures/checks.py` の `check_thumb` が確かめる。読み上げ用の `visually-hidden` / `ve-gd-relations` は予約クラスで、本文字数に数えない。
- 設計判断: 関係（`relationship.kind`）と `capabilities` は IR で明示宣言する。散文からの推測・自動選択・ランキングはしない。canonical 生成の失敗は診断を返して報告し、compatibility へ暗黙に縮退しない。first-screen / closing / ask を narrative 生 HTML で書く旧方式は受理しない。
- 数値の扱い: IR の数値は Decimal で読み、binary float は fail-closed（`numeric.py`）。`waterfall@2` は `displayPrecision` 必須。@3 の waterfall は、増減の合計が終わりの値と合わなければ止める。
- レンダラ発 SVG は二重ゲート（allowlist は `slope@2` / `waterfall@2` / `grid-diagram@2`・要素/属性完全一致・整数座標。viewBox は slope / waterfall が固定値、grid-diagram は figure の `data-ve-grid` から計算した値。decision の選択肢の小図だけ ask 内の SVG を許す。`figure` セクションの SVG は `figures/checks.py` が検査する。`test_renderer_svg_gate.py`）。

### 検証（`check.sh` — 四層）

依存ゼロのスタンドアロン検証器。埋め込み Python の legacy checker（固定領域一致・title 検証・禁止タグ/イベント属性/外部 URL/無限アニメーション/座標直書きの検出）を通した後、`check_component_html.py` がコンポーネント契約（registry 準拠・アセットハッシュ・semantic ID など）を検査する。component 文書では **検査群③**（`document_checks.py`）が文書型自己表明・h1 一意（first-screen 内）・closing 必須見出し・first-screen の結論（`p.conclusion`）描画・外部リンクのドメインマーカーに加え、decision-panel の存在（v3 以降の文書はちょうど1つ、v1/v2 は decision ask の有無との整合）・本文ブロック番号の連番・個数・closing 後の位置・digest 整合・自己表明属性（`data-ve-document-id` / `data-ve-schema-version` / `data-ve-document-path`）に加え、構造予約属性（`data-ve-section-kind` / `data-ve-ask-type` は `section`、`data-ve-panel-ask` は `li`）が指定タグ以外に付与されていないかを検証する（compatibility 等の非構造セクションに紛れ込んだ偽装パネル/ask の fail-closed）。v4 以降の文書ではさらに、first-screen の overview の各行き先に番号の印（`data-ve-marker`）がちょうど1つあること（行き先の narrative には h2 か h3 が必要。figure / points は `claim` の h2 に付く）と、`data-ve-marker` が h2 / h3 / p 以外に付いていないことを検証する。component マーカーのない pre-migration 文書は legacy 型（proposal/system/research）を自動検出する。

### テスト構成（`scripts/tests/`）

fixture は命名規約を持つ: `component-valid-*.json` / `component-bad-*.json`（IR fixture）、`bad-*.html`（legacy checker 用）、`*-doc.html`（レンダリング済み文書）、`figure-valid-*.json`（@3 の図を含む IR）。期待される診断メッセージは日本語文字列の完全一致で検証されるため、診断文言を変えるとテストと `check.sh --selftest` の期待値更新が必要になる。

### ドキュメントの正本

- `skills/visual-explain/SKILL.md` — エージェント向けワークフローの正本（ゲート 3 条件・資料型・12 手順・保存規約）。パイプラインの挙動を変えたらここも更新する。
- `references/patterns.md` — IR の書き方と図の契約、完全な JSON 例、コンポーネント選択ガイド。
- `references/assembly.schema.json` / `component-ir.schema.json` — IR の schema。
- `references/design-system.md` — 目視確認の規範（描画規則はレンダラが保証する）。
- `docs/superpowers/specs/` と `plans/` — 日付つき設計文書。設計判断の経緯はここを見る。

## 規約

- 生成資料の出力先はリポジトリ内 `.visual-explain/`（git 管理外）。
- コミットは conventional commits ＋ `(ve)` スコープ（例: `feat(ve): ...`）。
- コードのコメント/docstring は英語、checker 診断とスキル文書は日本語。
- スキル利用時の外部依存ゼロは不変。Playwright / Selenium / Puppeteer / jsdom・npm パッケージ・pip パッケージを追加しない。開発時の JS テストは node 標準のみで実行する。Chrome は「あれば使う」だけで、必須にしない。
