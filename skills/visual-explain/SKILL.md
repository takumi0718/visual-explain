---
name: visual-explain
description: 複雑な提案、仕組み、調査結果を、判断しやすい自己完結型 HTML 資料で説明する。トポロジー、分岐する順序、状態変化、定量比較、before/after が理解の核心で、判断の重さが閲覧摩擦を正当化し、短い文章と少数の箇条書きでは関係を保てないときに使う。明示起動を優先し、description による自動起動は発見の手掛かりに過ぎない best effort とする。
license: MIT
---

# visual-explain

複雑な説明を、単一の自己完結 HTML 資料として示すためのスキルである。資料化は常に読者の承認後に行い、正確さと判断材料を装飾より優先する。

## 役割とゲート

これは**説明専用**のスキルである。画面や UI を新規にデザインまたは改善する作業は対象外であり、環境にデザイン専用のスキルやツールがあればそちらへ譲る。デザイン成果物への承認判断を**説明する**資料は対象であり、成果物へのリンクを埋めてもよい。重複した提案はしない。

次の **3 条件をすべて**満たすときだけ、資料化を提案・実行する。

1. トポロジー、分岐する順序、状態変化、定量比較、before/after のいずれかが理解の核心である。
2. 誤解したときの損失または不可逆性という判断の重さが、資料化の手間と閲覧の摩擦を正当化する。
3. 1 文と少数の箇条書きでは、関係を保持できない。

**NO の例:** 単一主張、単純な要件確認、可逆な小変更、箇条書きで足りる列挙。迷ったらテキストを既定にする。UI の話題だから視覚的とは限らない。

自動的に候補を見つけた場合は、まず一言で「資料化すると判断しやすくなります。作成しますか？」と提案する。**明示的なユーザー承認の後だけ**生成する。明示起動は承認済みとして扱えるが、対象と型は確認する。description による自動起動はトリガーではなく best effort である。

## 明示起動

| ランタイム | 明示起動 | 備考 |
| --- | --- | --- |
| Claude Code | `/visual-explain` | 自動起動も可 |
| pi | `/skill:visual-explain` | モデルが常に自動起動するとは限らない |
| Codex CLI | `$visual-explain` または `/skills` から選択 | 暗黙起動はモデル判断 |
| opencode | skill 名を指名 | 自動検出されることがある。permission 設定で確認または無効化があり得る |
| Gemini CLI | 自動 (`activate_skill`) | 起動時に同意ダイアログがあり得る |
| Antigravity | 自動 (Agent Skills 継承) | 明示指名も可 |
| hermes | `/visual-explain` | skill は command |
| Cursor | 明示指名 | auto-trigger は期待しない |

## ワークフロー

承認後、次の 12 手順を順番に行う。

1. **ゲート判定:** 上の 3 条件を確認する。NO なら通常のテキスト説明へ戻り、資料は作らない。
2. **型を選ぶ:** 提案承認型、仕組み理解型、調査報告型から選び、対応する構成と図の契約を [references/patterns.md](references/patterns.md) で読む。
3. **動きを判定する:** 下の判定木で静的か、必要最小限の部品かを決める。
4. **節ごとに主張と図を決める:** 資料の中では図を既定にし、文字は図にできないものと補足に使う。節ごとに言い切る主張を1つ書き、[references/patterns.md](references/patterns.md) の先頭の表「こういう内容なら、この図」で図を選ぶ。名前と説明の並びは `points`、`flow` / `enumeration` / `evidence-map` / `matrix` / `chevron` / `logic-tree` / `grid-diagram` は `kind: "figure"`、残りの 6 形式（`pyramid` / `stairs` / `waterfall` / `slope` / `bars` / `kpi`）は `kind: "canonical"` で書く。互換用の legacy HTML（`layers` / `compare` / `timeline` / `terms` / `details` 等）は弱モデル劣化または未移行時のみ。座標計算、独自 CSS、独自 JavaScript は追加しない。
5. **構成する:** assembly IR（JSON）を書く。`document` に `id` / `title` / `summary` に加え **`type`**（`proposal` / `system` / `research`）と **`profile`**（`strict` / `extended`）を宣言する。`sections[]` は読み順で並べ、先頭は必ず `kind: "first-screen"`、末尾は必ず `kind: "closing"`。未決・依頼・検証待ちは `kind: "ask"`（`askType` の discriminated union）。`askType: "decision"` の ask は問いカードになる。各選択肢に `benefit`（利点）と `tradeoff`（代償）、ask に `defaultId`（推奨）と `evidence`（`file:line` か「」で囲んだ実行結果の引用）を必ず書く。事実は読者に聞かず根拠で示し、読者には判断だけを聞く。decision ask は1資料4問まで。回収パネルは decision ask の有無に関わらず末尾 `closing` の後にビルドが1つ自動生成し、本文の各ブロックにはビルドが指摘用の番号（`data-ve-blk`）を付ける。**パネル自体を IR に書いてはならない**。図は `kind: "figure"` / `kind: "points"` / `kind: "canonical"`、図にできない文章は `kind: "narrative"`、未移行 legacy 図は `kind: "compatibility"`（`provenance` 必須）。first-screen / closing / ask を narrative の生 HTML で書いてはならない。`python3 scripts/build_explainer.py --assembly <IR.json> --output <絶対パス>` で生成する。ビルドは同じ主張の反復を止める（h2 と直後の主張行、図キャプションと直前の h2 の言い換え、同じ文の 2 回以上の出現、全体図の無い資料で最初の図より前の本文 200 字超）。診断が出たら片方を削って再ビルドする。図のない節、「名前：説明」の箇条書き3項目以上、番号付きリスト3項目以上、生の `<table>` も止まる（下の「図にするか、理由を書く」）。Chrome がある環境では、ビルドが実際に描いて文字の重なり・はみ出し・明暗比・横スクロールも確かめる。成功時の「本文 N 字 / 図より前 M 字 / 図 K 点」を見て、文字量を確かめる（図より前 M 字は h1 と結論を除いた字数で、200 字の上限と同じ数え方。問いカードの固定ラベル「判断してください」「根拠:」「利点:」「代償:」「推奨」「補足（任意）」「取り下げ」などは本文に数えない）。skeleton をコピー・直編集しない。生成 HTML を手で直さない。narrative の markup は限定 HTML（見出し h2〜・段落・リスト・`details` など。予約 class（`first-screen` / `closing-section` / `conclusion` / `overview-markers` / `link-domain` / `decision-panel` / `ask` と、問いカードの固定ラベルを表す `ask-kind` / `ask-badge` / `ask-withdrawn-note` / `ask-memo` / `ask-prefix`、読み上げ専用の `visually-hidden` / `ve-gd-relations`）/ 予約 data 属性 / `<h1>` / `<title>` / `style` / `script` / 外部 `src` は禁止。`href` は `https:` 絶対 URL と `#` アンカーのみ）。`schemaVersion` は `2`。schema は [references/assembly.schema.json](references/assembly.schema.json)、完全な JSON 例は [references/patterns.md](references/patterns.md)、描画規則はレンダラが保証する（[references/design-system.md](references/design-system.md) は目視確認の規範として読む）。
6. **機械チェックする:** `bash scripts/check.sh <絶対パス>` を実行する（経路自動検出・四層検証。検査群③は文書型自己表明・h1 一意・closing 必須見出し・外部リンクのドメインマーカーに加え、回収パネル（decision-panel。v3 以降の文書では常にちょうど1つ）の存在・個数・closing 後の位置・ask 契約 digest・自己表明属性・本文ブロック番号の連番を検証し、自己閉じタグによる偽装も fail-closed で検出する。v4 文書ではさらに、概要の各行き先に番号の印がちょうど1つあること（行き先の narrative に h2 か h3 が必要）と、印が h2 / h3 / p 以外に無いことを検証する）。FAIL は IR を修正して**再ビルド**し、成功するまで次へ進まない。
7. **目視セルフチェックする:** 下のリストを通し、機械検査だけで正しいと判断しない。
8. **保存する:** 下の保存規約に従い、衝突を避けて資料を保存する。
9. **開く:** `open-url "<絶対パス>"` を第一選択にする。なければ `open` または `xdg-open` を使う。起動の成功・失敗を問わず、資料の**絶対パスを必ず表示**する。GUI 表示は best effort であり、終了コード 0 でも表示を保証しない。
10. **ターミナルで要約する:** 資料の要点を 3 行、ファイルパス、そして「問いカードで選び、気になる段落は ＋ か文字のなぞりで指摘し、末尾の『回答と指摘をコピー』で貼り戻してほしい」を表示する。
11. **待つ:** 資料をブラウザで開いたら、回答の貼り戻しが届くまで実装を始めない。
12. **反映する:** `[visual-explain 回答]` で始まる固定形を読み、`(未選択 = お任せ)` の問いは推奨案で確定する。`## 指摘` の `#N` は資料の `data-ve-blk="N"` のブロックを指す。設計が変わる指摘なら `<topic>-02` で作り直し、捨てた案は選択肢の `"withdrawn": true` で残す。生成した資料は証跡として消さない。

## 型と第一画面

`document.type` / `document.profile` を IR で宣言する。第一画面・末尾節・ask は型付きセクション（`first-screen` / `closing` / `ask`）で書き、レンダラが構成する。h1 と `<title>` の正本は `document.title` のみ（first-screen が描画する）。

第一画面は「題名（`document.title`）→ 結論 → 全体図 → 番号一覧」の順にビルドが描く。IR の first-screen には `conclusion`（1〜3 文、各文 80 字以内）を書き、h2 付きの節か ask が 3 つ以上ある資料では `overview` を書く。`overview.section` は first-screen 直後に置いた図の節（`figure` / `points` / `canonical`）の id、`overview.markers` は 1〜5 件で、各番号の行き先（figure / points / ask / narrative / closing の id）とラベル（30 字以内）を持つ。ビルドは行き先の見出し（figure と points は `claim`、narrative は最初の h2（h2 が無ければ最初の h3）、closing は最初の h2、ask は先頭の一行で、request は種別ラベル、hypothesis は主張、decision は問い）に同じ番号の丸印を付けるので、ラベルは行き先の見出しを短く言い直した語にする。番号一覧が目次を兼ねるので、目次は生成しない。全体図を `grid-diagram` にしたときは、その `markers` に overview と同じ番号をすべて書き、各番号を置く箱を `target` で指す（番号は箱の左上の角に描かれ、番号一覧も併記される）。全体図以外の `grid-diagram` には `markers` を書かない。`document.summary` はメタ情報で、画面には出ない。

### 提案承認型（`type: "proposal"`）

`first-screen` の `conclusion` には提案または推奨の結論を書く（トピック名禁止）。判断の中身は `kind: "ask"`（`askType: "decision"`）が担う。案ごとに見た目（範囲・順序・配置）が違うなら、取り下げていない選択肢すべてに `figure`（3列×3行までの `grid-diagram`）を付け、案を絵で比べられるようにする。

同じ判断文を末尾に重複させない。第三者が第一画面を 3 秒見て「何の話か」「何を判断するか」を答えられなければ作り直す。新出用語が多いときだけ用語表を先に置き、現状と問題、等サイズで並べた before/after、代替案とトレードオフの比較を続ける。`closing` の「リスクと弱い前提」「不確かな点」は省略しない。

### 仕組み理解型（`type: "system"`）

`first-screen` の `conclusion` は「この資料が答える問い」への答えとして 1〜3 文。必要時の用語表、全体地図、主要フロー、判断に不要な補足の `details`、`closing` の「限界・確度」を置く。推論で補った箇所を明示する。

### 調査報告型（`type: "research"`）

結論または推奨を `document.title` と本文の先頭に置く。主要な発見は 1 発見 1 ブロックとし、出典リンク（`https:`）を近傍に置く（レンダラがドメインマーカーを付与する）。定量データが必要な場合だけ可視化し、`closing` に「限界・反証・確度」を置く。

## 図と説明の文法

固定するのはブロックの順序ではなく、次の制約である。

- 1 つの節は 1 つの主張だけを持ち、1 画面に収める。主張は見出しに言い切りで書く。
- 図を既定にする。文字は、図にできないものと補足に使う。
- 根拠は主張または図の近傍に置く。離れた凡例やフッター凡例を置かない。
- `details` には判断に不要な検証過程と補足だけを入れる。核心、制約、反証を隠さない。

### 図の節の上限

| 項目 | 上限 |
| --- | --- |
| 見出し（`claim`） | 40字。言い切る |
| 箱の中（名前） | 12字 |
| 説明（`note`） | 1文、30字。数値は `value` か `graph` に分ける |
| 項目の数 | `points` と `enumeration` は6、`flow` は12箱・6列・4行、`evidence-map` は根拠4、`matrix` は7行・4列、`chevron` は6段、`logic-tree` は枝4・葉は枝ごとに2、`grid-diagram` は6列・5行・12箱・線16・囲み4 |
| 選択肢の小図 | 3列・3行・9箱 |
| 折りたたみ（`details`） | 1つの図に2つ |
| 図の高さ | 1080px 幅で描いたとき 520px |

ビルドは切り詰めず、縮めない。診断が出たら次の3つのどれかで直し、IR から再ビルドする。

1. **短くする:** 名前と説明を削る。意味を落とすなら次へ進む。
2. **`details` へ移す:** 判断に要らない補足を折りたたみへ移す。核心・制約・反証は移さない。
3. **図を分ける:** 主張を2つにし、図の節を2つにする。

### 図にするか、理由を書く

散文の節（`narrative`）が次に当たるとビルドは止まる。図に直すのを先に考え、図にできないときだけ、その節に `textReason`（10〜80字。画面には出ない）で理由を書く。

| 見つけるもの | 直し方 |
| --- | --- |
| 「名前：説明」が過半数の、3項目以上の箇条書き | `points`。診断が書き換え例を返す |
| 3項目以上の番号付きリスト | `chevron`。分岐や担当の違いがあれば `flow` |
| 生の `<table>` | `matrix` |
| 図が1つもない節 | 図を選ぶ。前の図の補足なら、その図の `details` へ移す |

書き換え例の `certainty` は空けてある。元の資料で確かめたうえで、自分で選ぶ。

判断を変え得る主張には、対象の直近に **確認済み**、**推論**、**未確認** のいずれかをテキストで示す。出所と確度を混同せず、出所は局所注釈または節末参照に置く。未確認を確定事実として図示しない。注釈は hover 専用にせず、クリック、タップ、キーボードフォーカスでも開ける形にする。

配置そのものが意味を持つとき（近さ＝関係、上下＝優先、囲み＝責任範囲）だけ `grid-diagram` を使う。12 形式で表せるならそちらを使う。`grid-diagram` では、箱を置くマス・囲み・線・番号だけを IR に書き、格子の大きさ・座標・線の経路・色はビルドに任せる。戻る線は `kind: "back"` にして条件を書く。線は、箱を避けて通れる道をビルドが探す。通せる道やラベルの場所がないとき、箱が囲みの境をまたぐとき、同じマスを取り合うときは診断が出るので、マスを置き直して再ビルドする。自由なインライン SVG は書かない（checker が拒否する）。

## 動きの判定と部品契約

まず問う: **この説明の核心は、時間・順序・状態の変化そのものか。**

- **NO:** 静的な SVG または CSS の図で描く。アニメーションは使わない。
- **YES:** 固定部品ライブラリから最小の 1 つを選ぶ。
  - 手順・段階の進行: ステッパー。クリックで 1 段階ずつ進め、自動再生しない。
  - 状態遷移・データの流れ: ステッパーで図中ハイライトを段階移動する。
  - パラメータから結果への因果: v1 では `compare` で条件別に並置する。トグルとスライダーは実需要が出るまで追加しない。
  - 情報過多: `details` の折りたたみを使う。これは常時使用できる。

`sequence`（段階表示）は `kind: "canonical"` の図でだけ使える。`figure` と `points` にはまだ動きが無い。

装飾目的の glow、pulse、常時ループは禁止する。読者のペースで進め、`prefers-reduced-motion` を尊重する。時間の部品はステッパーと `details` の 2 系統だけで、空間の図フォーマットと直交する。骨格内の部品ロジックは改変しない。

ステッパーには次を守らせる。

- クリック前に開始状態、終了状態、全ステップ数を予告表示する。
- 最終ステップ後に全段階を同時表示する「全体表示」を置く。
- ボタンは記号だけにせず、結果を予告するラベルにする。例: 「次へ: 設定を適用」。
- **無操作の不変条件:** 未到達ステップまたは未展開 `details` だけに、判断に必要な事実を置かない。操作は理解を深める追加経路であり、核心への唯一の経路ではない。

## 末尾節

提案承認型の末尾には、視覚的に区別した固定節を置く。

- **リスクと弱い前提:** 提案者自身が挙げる反証と弱点。空欄にしない。
- **不確かな点:** 未検証のことと仮定していること。

仕組み理解型と調査報告型では、対応する「限界・確度」または「限界・反証・確度」節を置く。理解度テスト、回答の強制、理解問題は置かない。このスキルの責務は、判断ポイント、リスク、確度を隠さない説明資料の提示までである。

全資料の末尾節のさらに後に、ビルドが回収パネルを1つ自動生成する。パネルは問いカードの選択・補足・指摘・全体メモを集計してコピーする UI であり、推奨（`defaultId`）は**選択済みとして扱わない**。読者が選ばなかった問いは「お任せ＝推奨」として回収される。下書きはブラウザの localStorage に自動保存され、保存できない環境でも画面は動く。

## 目視チェック

機械チェックの後に、次を確認する。

- [ ] 第一画面だけで、第三者が 3 秒以内に話題と自分の判断を答えられる。
- [ ] ステッパーと `details` を一切操作しなくても、核心と判断材料に到達できる。
- [ ] 動き判定木に反するアニメーションがない。
- [ ] ラベルと注釈が対象の図から離れていない。
- [ ] ページ全体の横スクロールがない（`flow` と `grid-diagram` は、狭い画面では図の枠の中だけが横に動く）。
- [ ] 見出しだけを上から読んで、話の筋と判断が分かる。各節に図があり、`textReason` を付けた節は本当に図にできない。
- [ ] ノード、矢印、数値を原資料のコードまたは文書と逆照合した。
- [ ] 未確認事項を事実として描いていない。推論・未確認は対象の直近に直接表記した。
- [ ] 紫グラデーションや過剰装飾による generic な AI 見た目になっていない。
- [ ] 回収パネルが closing の後に1つだけあり、推奨（`defaultId`）が選択済み扱いされていない。問いカードの各選択肢に利点・代償があり、推奨でない選択肢を選ぶ理由が読める。
- [ ] `grid-diagram` の図は、線がノードを横切らず、全体図なら番号が箱の左上の角と番号一覧の両方にある。選択肢の小図を使うなら、取り下げていない選択肢すべてに付いている。

## 保存規約と縮退規則

保存前に、assembly の `document.type` / `document.profile` と型付きセクション（先頭 `first-screen`・末尾 `closing`・必要なら `ask`）が揃っていることを確認する。生成 HTML は文書型と profile を data 属性で自己表明し、`check.sh` の検査群③がそれを読む。

git リポジトリ内では `<repo-root>/.visual-explain/`、リポジトリ外では `~/.visual-explain/` に保存する。ファイル名は `YYYY-MM-DD-<slug>.html` とする。同名があるときは上書きせず `-HHMM` を付ける。

リポジトリ内では `.gitignore` を編集しない。`git rev-parse --git-path info/exclude` で取得したファイルに `.visual-explain/` を追記してローカル除外する。書き込めない場合は、生成時にコミット対象に入らないよう注意を添える。自動削除はしない。生成時に 30 日超のファイルが 20 件を超えていたら一言知らせ、削除はユーザーに委ねる。恒久保存はユーザーが別の保管場所へ昇格する。弱モデル（Pi/Katsura 等）では `profile: "strict"` を既定にし、extended 限定の表現へ逃げない。

利用可能なモデルが固定ライブラリ、説明文法、正確性、無操作の不変条件を満たす資料を安定して作れない場合は、難しい図を諦める。まず `points` か `matrix` へ、それも合わなければ `textReason` を付けた簡潔な文章へ縮退し、見栄えのために自由 SVG や動きを追加しない。縮退の具体的な適用基準は、別途の評価結果に従って確定する。

### Pi/Katsura Qwen 固有の保守的縮退

これは Pi 上の Katsura Qwen にだけ適用する、評価で確認した追加制約であり、他モデル向けの一般規則を緩めるものではない。

- 必須事実の因果は、原因→結果の文言を原文どおり保持するか引用する。言い換えで因果を補わない。
- 順序が明示的な必須事実でない限り、矢印や連番の図を描かない。
- 許される推論には対象の直近で **推論** と明記する。
- 因果・順序に確信がなければ、`points`、`matrix`、または `textReason` を付けた簡潔な文章へ縮退し、flow 図にしない。

## カノニカルなコンポーネント（canonical 13 形式）

二軸分類・交差比較は `matrix`、明示的な順序・有向遷移・分岐は `flow`、順序を持たない並列列挙は `enumeration`、分岐のない線形順序は `chevron`、優先の階層は `pyramid`、到達したら留まる成熟度段階は `stairs`、構成の階層分解は `logic-tree`、加算的ブリッジ（開始→増減→終了）は `waterfall`、同一単位の2時点比較は `slope`、結論と根拠の1段マッピングは `evidence-map`、単軸の定量比較・ランキングは `bars`、主要指標の強調（リング型）は `kpi`、配置そのものが意味を持つ図（近さ＝関係、上下＝優先、囲み＝責任範囲）は `grid-diagram` を、次の1つの意思決定列で使う。`grid-diagram` は 12 形式で表せないときだけ使う。昇格済みコンポーネントが四層検証を通過したため、これが通常経路である。選択ガイド（enumeration vs chevron、logic-tree vs decision-tree、pyramid 誤用防止、waterfall vs bars、slope の3点以上禁止、evidence-map の階層1段、bars vs waterfall、kpi vs slope など）は `references/patterns.md` の「箇条書き種別 → 図」を参照する。1項目に複数の内容があるときは、いちばん効く1つを図に書き、残りを `details` へ移すか、図を分ける。

以上の7形式を `kind: "figure"` で書くときは、`matrix` の `highlight`（結論に当たる行か列）、`logic-tree` の `key`（いちばん効く枝）、`chevron` の `loop`（最初へ戻る条件）のように、読み取ってほしいことを決まった欄に書く。

古い書き方の enumeration / chevron ではコンセプト（`label` または番号＋必須`title`）だけを図形内に置き、任意の`description`は縦型で右、横型で下の説明欄へ分離する。description は全有/全無で、全省略時はコンセプトだけを表示する。

以下は `kind: "canonical"` の書き方である。`flow` / `enumeration` / `evidence-map` / `matrix` / `chevron` / `logic-tree` / `grid-diagram` は `kind: "figure"` で書き、関係や選択の宣言は要らない（この7つの canonical は `visual-stage` profile だけが使う）。

1. **関係を宣言する** — canonical IR に `relationship.kind`（`two-axis`、`directed-graph`、`parallel-enumeration`、`ordered-sequence`、`layered-priority`、`staged-maturity`、`hierarchical-decomposition`、`additive-bridge`、`spatial-layout` など）と `capabilities` を書く。散文から方向やコンポーネントを推測させない。
2. **レジストリで発見する** — 宣言した関係とケイパビリティで候補を絞る（集合包含のみ、ランキングなし）。
3. **決定的な候補から明示選択する** — `selection.component` と `version` を候補集合から明示的に選ぶ。
4. **一致ケイパビリティの理由を記録する** — `selection.matchedCapabilities` は宣言とレジストリの両方に存在する必要がある。
5. **ビルドして検証する** — 型付きセクション（`first-screen` / `closing` / `ask`）と散文（`narrative`）・図（`canonical`）を同じ assembly に読み順で共存させる。`python3 scripts/build_explainer.py --assembly <IR.json> --output <html>` で生成し、`bash scripts/check.sh <html>`（`--type` 不要、経路自動検出）で四層（安全/固定領域・IR/選択・コンポーネント/マニフェスト・最終文書＝検査群③を含む）を検証する。

matrix/flow/enumeration/chevron/pyramid/stairs/logic-tree/waterfall/slope/evidence-map/bars/kpi/grid-diagram の canonical 生成が失敗した場合は、診断を返して**報告**する。**互換マークアップへ暗黙に切り替えない**。canonical 認可書式には HTML/CSS/JavaScript/DOM 操作/座標を一切書かない。完全な JSON 例は `references/patterns.md` を参照する。

## 弱モデル劣化と互換節

弱いモデルが canonical 生成に確信を持てないときは、**明示的な互換節**として劣化提供できる。互換節は次を満たす。

- `provenance` に `source=legacy-html-insertion`、`reason=weak-model-degradation`、および `format` を書く。
- canonical の選択・レジストリ解決・レンダラ実行・コンポーネントマニフェスト・制御アセットを**すべてバイパス**する。
- canonical セクションと**共存**でき、同じ composer/flattener と最終検査に入る。
- 制御された**コンテンツスロットにのみ**入り、style/script/link 注入、インライン実行、外部依存、固定領域マーカーを含められない。既存のコンテンツ規則と最終検査規則はそのまま適用され、`check.sh` を通過する。

`layers`・`compare`・`timeline`・`terms`・`details`・`stepper` は引き続き旧ルールの HTML マークアップとして互換節から始まる。`bars` と `kpi` は canonical に昇格済みであり、通常経路は canonical IR である（legacy HTML 節は互換用）。互換は決して canonical 成功ではなく、provenance の `reason` で区別される。

skeleton 直編集（`assets/skeleton.html` をコピーして CONTENT を手書きする方式）は正規経路ではない。`build_explainer.py` を実行できない環境での最終手段としてだけ許され、その場合も `scripts/check.sh <絶対パス> --type <proposal|system|research>` を通し、資料が canonical 成功ではないことを利用者に報告する。同梱の `examples/example-proposal.html` は `examples/example-proposal.assembly.json` からの IR ビルド生成物であり、直編集の見本ではない。`--output` にそのまま渡した文字列が `data-ve-document-path` としてビルド生成物に自己記録されるため、この checked-in な見本を再ビルドするときは、リポジトリルートを cwd として `--output skills/visual-explain/examples/example-proposal.html`（リポジトリルートからの相対パス）のように必ず相対パスで指定する。絶対パスで再ビルドすると、その時のワークツリー固有の絶対パスが `data-ve-document-path` に焼き込まれてコミットされてしまう（`.visual-explain/` に出力するユーザー生成文書では絶対パス指定のままでよい）。

Attribution: visual-explainer (MIT) の固定図フォーマット、デザイン規則、目視確認の設計要素を参照した。
Attribution: obra/superpowers 由来の提案ゲートと承認後ワークフローの設計要素を参照した。
