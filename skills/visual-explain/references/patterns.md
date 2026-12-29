# 構成と図フォーマットの契約

この資料は assembly IR（JSON）の書き方と、レンダラが生成する図の契約を定める。作成者は IR に意味（関係・データ・散文・確度・出典）だけを宣言し、HTML は `scripts/build_explainer.py` が生成する。`document.type` / `document.profile` を宣言し、セクションは `first-screen`（先頭・ちょうど1）/ `figure` / `points` / `narrative` / `compatibility`（provenance 必須）/ `ask` / `closing`（末尾・ちょうど1）を読み順で並べる。first-screen・closing・ask を narrative の生 HTML で書いてはならない。first-screen の IR は `conclusion`（1〜3 文、各文 80 字以内）と、h2 付きの節か ask が 3 つ以上ある資料で書く `overview`（`section` は first-screen 直後に置く図の節（figure / points）の id、`markers` は 1〜5 件で `n` / `label`（30 字以内）/ `target`（figure / points / ask / narrative / closing の id））から成る。ビルドは各 `target` の見出し（figure と points は `claim` の h2。narrative は最初の h2、無ければ最初の h3。closing は最初の h2。ask は decision が問い行 `p.ask-question`、request が種別行 `p.ask-kind`、hypothesis が主張行 `p.ask-claim`）に `data-ve-marker="n"` を付け、skeleton が番号一覧と同じ丸印で描く（予約属性。作者は書けない）。`decision` / `conditions` は持たず、目次も生成しない（番号一覧が兼ねる）。`document.summary` はメタ情報で画面には出ない。`schemaVersion` は `2`。以下の HTML 契約はレンダラ出力と互換節検証の規範であり、手書きで埋める指示ではない。各節は **1つの主張**だけを持ち、1画面に収める。図を既定にし、文字は図にできないものと補足に使う。根拠は主張または図の近傍に置く。核心、制約、反証を折りたたみに隠してはならない。

## こういう内容なら、この図

資料の中では図を既定にする。1つの節に主張を1つ書き、その主張に合う図を次の表から選ぶ。

| こういう内容 | 使う図 | 書き方 |
|---|---|---|
| 名前と短い説明の組が並ぶ（順序なし） | `points` | `kind: "points"` |
| 並ぶ項目のうち、1つだけ注意させたい | `enumeration` | `kind: "figure"` |
| 分岐・差し戻しがある手順、担当をまたぐ流れ | `flow` | `kind: "figure"` |
| 結論と、それを支える根拠・数値 | `evidence-map` | `kind: "figure"` |
| 案や対象を、同じ観点で比べる | `matrix` | `kind: "figure"` |
| 分岐のない一本道の段階 | `chevron` | `kind: "figure"` |
| 上ほど重要で少ない、優先の階層 | `pyramid` | `kind: "figure"` |
| 到達したら留まる成熟度・移行の段階 | `stairs` | `kind: "figure"` |
| 全体を要素へ分ける | `logic-tree` | `kind: "figure"` |
| 開始の値から増減を足して、終わりの値になる | `waterfall` | `kind: "figure"` |
| 同じ単位の、2時点の比較 | `slope` | `kind: "figure"` |
| 1つの軸での数量比較・順位 | `bars` | `kind: "figure"` |
| 目立たせたい指標が数個 | `kpi` | `kind: "figure"` |
| 近さ・上下・囲みなど、置き場所そのものに意味がある | `grid-diagram` | `kind: "figure"` |

図はすべてこの書き方で書く。`kind: "canonical"` は古い書き方で、新しい資料では受け付けない（`visual-stage` profile だけが使う。この文書のいちばん後ろにまとめてある）。どの図にも合わず文字で残すときだけ、narrative の節に `textReason`（10〜80字。画面には出ない）で理由を書く。

### 迷いやすい図の選び分け

| 迷う図 | 選び方 |
|---|---|
| `points` と `chevron` | 並べ替えても意味が変わらなければ `points`、順序が本質なら `chevron` |
| `chevron` と `flow` | 一本道なら `chevron`。分岐・合流・途中への差し戻しがあれば `flow`。最後から最初へ戻るだけなら `chevron` の `loop` |
| `logic-tree` と `flow` | 全体を要素に分けるなら `logic-tree`。読者がたどる判断の分かれ道は `flow` |
| `bars` と `kpi` | 同じ単位の量どうしを比べるなら `bars`。指標を、目標か前回の値と比べるなら `kpi`（単位は指標ごとに違ってよい） |
| `slope` と `waterfall` | いくつかの項目の前と後を比べるなら `slope`。1つの合計が、何によって増減したかを見せるなら `waterfall` |
| `bars` と `slope` | 時点が1つなら `bars`、2つなら `slope`。3つ以上なら `bars` に時点の順で並べるか、結論に効く2時点を選んで `slope` |
| `stairs` と `chevron` | 着いたらそこに留まる段（成熟度・移行の段階）は `stairs`、通り過ぎる工程は `chevron` |
| `pyramid` と `enumeration` | 上ほど先・上ほど重要と言えて、その理由も書けるなら `pyramid`。同じ重さで並ぶなら `enumeration` か `points` |
| `evidence-map` と図2つ | 根拠は1段だけ。根拠の根拠まで要るなら図を分ける |
| `grid-diagram` とほかの図 | 置き場所そのもの（近さ・上下・囲み）に意味があるときだけ `grid-diagram`。順序だけなら `chevron` か `flow`、2軸の比較なら `matrix` |

1つの項目に内容が2つ以上あるときは、観点が共通なら `matrix` の列に分ける。共通でなければ、いちばん効く1つを図に書き、残りを `details` へ移すか、図を分ける。

### 図の節の書き方（`figure` と `points`）

図の節は、それだけで1つの節になる。`claim` が見出し（h2）として描かれるので、同じ内容の narrative を前に置かない。位置・大きさ・色・線の経路は書かない（ビルドが決める）。

| 書くもの | 決まり |
|---|---|
| `claim` | 言い切る一文。40字まで |
| `certainty` | `confirmed` / `inferred` / `unverified` のどれか |
| 箱の名前（`name` / `supports` / `conclusion`） | 12字まで。長い英単語は幅で断られることがある |
| 説明（`note`） | 1文、30字まで。数値は `value` と `unit`、または `graph` に分ける |
| 数の上限 | `points` と `enumeration` は2〜6項目、`flow` は12箱・6列・4行、`evidence-map` は根拠4つ、`matrix` は7行・4列、`chevron` は6段、`logic-tree` は枝4本・葉は枝ごとに2つ、`grid-diagram` は6列・5行・12箱・線16本・囲み4つ、`bars` は2〜10本、`kpi` は4つ、`slope` は5項目、`waterfall` は増減2〜5件、`stairs` は3〜5段、`pyramid` は3〜4層 |
| 理由と条件 | `waterfall` の `reason` は30字、`stairs` の `toNext` と `pyramid` の `why` は20字、`pyramid` の `axis` は8字 |
| 数値と単位 | 数値は JSON の数値で書く（`"50"` や `"約50"` は書けない）。単位は6字まで |
| `sources`（任意） | 図全体の出典。文字列の配列 |
| `details`（任意） | 折りたたむ補足。`heading` と `body`（限定 HTML）の組を2つまで |

**倍率・差・変化の率・達成したかどうかは書かない。** 書いた数値からビルドが計算して図に添える（書く欄もない）。計算の結果を `claim` に使うときは、図に出た値と合わせる。

ビルドは切り詰めも縮小もしない。超えたら「短くする」「`details` へ移す」「図を分ける」のどれかで直す。

**points** — 名前と説明の組。`value` と `unit` は、数値がある項目にだけ書く。

```json
{
  "kind": "points",
  "id": "sec-listen",
  "claim": "聞き取りは静けさか上限のどちらかで終わる",
  "certainty": "confirmed",
  "items": [
    {"name": "話し終わり", "value": "0.9", "unit": "秒", "note": "音が小さいままだったとき"},
    {"name": "上限", "value": "15", "unit": "秒", "note": "話の途中でも強制的に区切る"}
  ]
}
```

**enumeration** — `points` と同じ見た目で、注意させたい項目に `attention: true` を付けられる。

```json
{
  "kind": "figure",
  "form": "enumeration",
  "id": "sec-roles",
  "claim": "部門ごとの確認では、影響をまとめて見る人がいない",
  "certainty": "inferred",
  "enumeration": {
    "items": [
      {"name": "法務", "note": "契約の例外だけを確かめる"},
      {"name": "請求", "note": "金額の計算だけを確かめる"},
      {"name": "承認者", "note": "資料をまたいで影響をつなぎ直す", "attention": true}
    ]
  }
}
```

**flow** — 箱（`nodes`）を担当などの行（`lanes`）に置き、線（`edges`）でつなぐ。`laneAxis` は行が何を表すかの名前。左から右へ進む。`kind` を省いた線は次へ進む線、`branch` は条件つきで進む線、`back` は前へ戻る線（破線）で、`branch` と `back` には `label`（条件）を書く。戻る線を「次へ」で書かない。

- **左から右へ続く箱は6つまで。** 分かれ道があるときは、いちばん長い道のりの箱を数える。7つ以上なら、続けて起きる2つを1つの箱にまとめるか、図を分ける。書き始める前に数える。
- **前に出た箱へつなぐ線は、必ず `back`。** 「何もなければ最初に戻る」「もう一度聞く」も `back` で、条件を `label` に書く。
- **同じ段で、同じ順番の所に置ける箱は2つまで。** 1つの判断から3つに分かれるなら、行き先のうち1つを別の段に置く。

```json
{
  "kind": "figure",
  "form": "flow",
  "id": "sec-loop",
  "claim": "検査に落ちたら、必ず原稿に戻って作り直す",
  "certainty": "confirmed",
  "flow": {
    "laneAxis": "誰がやるか",
    "lanes": ["書き手", "機械"],
    "nodes": [
      {"id": "write", "name": "原稿を書く", "lane": "書き手"},
      {"id": "check", "name": "検査する", "lane": "機械"},
      {"id": "look", "name": "目で確かめる", "lane": "書き手"}
    ],
    "edges": [
      {"from": "write", "to": "check"},
      {"from": "check", "to": "look", "kind": "branch", "label": "合格"},
      {"from": "check", "to": "write", "kind": "back", "label": "不合格"}
    ],
    "cases": [
      {"name": "一度で通る", "way": ["write", "check", "look"], "outcome": "作り直しなしで、見た目の確認へ進む。"},
      {"name": "検査で落ちる", "way": ["write", "check", "write", "check", "look"], "outcome": "出力は直さず、原稿に戻って作り直す。"}
    ]
  },
  "sources": ["SKILL.md の手順"]
}
```

分かれ道（`branch` か `back`）のある流れ図には、`cases`（場合）を2〜4件書く。読み手がボタンで場合を選ぶと、通る道だけが残り、`outcome` が図の下に出る。`way` は通る箱の id を順に並べる。隣り合う箱を結ぶ線が `edges` に必要で、戻った所からもう一度進むなら、同じ箱を繰り返し書く。

- **読み手が知りたい違いで分ける。** 線の組み合わせを全部は並べない。
- **`outcome` は「だから何か」まで書く。** 「検査に落ちる」で終えず、「原稿に戻って作り直す」まで書く。`claim` やほかの場合と同じ文にしない。 日数などを足すときも1文のまま、「、」でつなぐ（×「総務が注文する。日数は4日。」 ○「総務がそのまま注文し、4日で届く。」）。
- **一度で通る場合を最初に置く。** 次に、いちばん起きやすい差し戻しか、いちばん困る場合を置く。

場合に分けても分かることが増えないときは、`cases` の代わりに `casesReason`（10〜80字。画面には出ない）を書く。例: `"casesReason": "どちらに分かれても次の箱で合流し、読み手の判断は変わらない"`。分かれ道のない一本道には、どちらも書かない。

**evidence-map** — 結論（`conclusion`）と根拠（`evidence`）。根拠ごとに、何を支えるか（`supports`）・説明・確度・出典を書く。`graph` は数値があるときだけで、変化の割合は `change`、2つの値は `compare`、幅のある見積もりは `range`。

```json
{
  "kind": "figure",
  "form": "evidence-map",
  "id": "sec-why-now",
  "claim": "移行は今四半期に始めるのがよい",
  "certainty": "inferred",
  "evidence-map": {
    "conclusion": "今四半期で開始",
    "evidence": [
      {"supports": "費用が増える", "note": "運用費が前年より増えた", "certainty": "confirmed", "source": "社内の月次集計",
       "graph": {"kind": "change", "percent": 18, "from": "前年", "to": "今年"}},
      {"supports": "時間がかかる", "note": "同じ規模の移行にかかる期間", "certainty": "inferred", "source": "公開事例",
       "graph": {"kind": "range", "low": 3, "high": 4, "unit": "ヶ月"}},
      {"supports": "障害が減る", "note": "移行後の月平均の見込み", "certainty": "unverified", "source": "見積もり",
       "graph": {"kind": "compare", "from": {"name": "前", "value": 12}, "to": {"name": "後", "value": 8}, "unit": "件"}}
    ]
  }
}
```

**matrix** — 案や対象（`rows`）を、同じ観点（`columns`）で比べる表。セルは次の3つから選ぶ。

- 可否は `mark`（`yes` ○ / `partial` △ / `no` ×）と `text`（12字まで）。`note`（20字まで）で条件を添えられる。
- 大小は `level`（1〜3。1が小さい）と `text`。
- どちらでもなければ、1文（30字まで）の文字列。推論が混ざるときは、文の終わりに「（推論）」と書く。

`rowAxis`（8字まで）は行が何を表すかの名前で、左上に出る。`highlight` は必須で、`claim` の結論に当たる行か列を1つ選ぶ（`{"row": 行の名前}` か `{"column": 列の名前}`）。どれも同じ重さのときだけ `"none"` と書く。2〜7行、2〜4列。

```json
{
  "kind": "figure",
  "form": "matrix",
  "id": "sec-ways",
  "claim": "段階公開だけが、影響を絞りながら前へ進める",
  "certainty": "inferred",
  "matrix": {
    "rowAxis": "案",
    "columns": ["影響を絞れるか", "手間", "得られるもの"],
    "rows": [
      {"name": "一斉公開", "cells": [{"mark": "no", "text": "絞れない"}, {"level": 1, "text": "小さい"}, "全顧客に早く届く"]},
      {"name": "段階公開", "cells": [{"mark": "yes", "text": "絞れる", "note": "対象の顧客だけ"}, {"level": 2, "text": "中くらい"}, "影響と撤回条件を確かめられる"]},
      {"name": "見送り", "cells": [{"mark": "yes", "text": "影響なし"}, {"level": 1, "text": "小さい"}, "判断材料は増えない"]}
    ],
    "highlight": {"row": "段階公開"}
  }
}
```

**chevron** — 分かれ道のない一本道の段階。段（`steps`）は2〜6つで、書いた順に左から右へ並ぶ。`handsOver`（12字まで。任意）は次の段へ渡すもので、段の境目に「渡す: …」と出る。最後の段には書けない。最後まで行ったら最初へ戻る流れだけ、`loop` に戻る条件（12字まで）を書く。途中の段へ戻る、分かれる、担当が変わるなら `flow` を使う。

```json
{
  "kind": "figure",
  "form": "chevron",
  "id": "sec-steps",
  "claim": "公開は4段で進め、問題が残れば最初からやり直す",
  "certainty": "confirmed",
  "chevron": {
    "steps": [
      {"name": "対象を選ぶ", "note": "影響の小さい顧客から選ぶ", "handsOver": "顧客の一覧"},
      {"name": "限定して公開", "note": "選んだ顧客だけに出す", "handsOver": "利用の記録"},
      {"name": "影響を測る", "note": "問い合わせと誤りの数を見る", "handsOver": "測った結果"},
      {"name": "広げるか決める", "note": "基準を満たしたら全体へ出す"}
    ],
    "loop": "基準に届かない"
  }
}
```

**logic-tree** — 全体（`root`）を枝（`branches`）に分け、枝ごとに中身を1〜2件の文（`leaves`）で書く。枝は2〜4本、深さは1段だけ。結論に効く枝が1つあるときは、その枝にだけ `key`（12字まで）で理由を書く（例「いちばん効く」）。どれも同じ重さなら `key` を書かない。

```json
{
  "kind": "figure",
  "form": "logic-tree",
  "id": "sec-causes",
  "claim": "問い合わせを減らすには、案内の直しがいちばん効く",
  "certainty": "inferred",
  "logic-tree": {
    "root": "問い合わせが多い",
    "branches": [
      {"name": "案内が古い", "leaves": ["料金の説明が改定前のまま", "同じ質問が毎日届いている"], "key": "いちばん効く"},
      {"name": "画面が迷う", "leaves": ["解約の場所が見つからない"]},
      {"name": "返事が遅い", "leaves": ["催促の問い合わせが重なる"]}
    ]
  }
}
```

**grid-diagram** — 置き場所そのものに意味があるときだけ使う（近さ＝関係、上下＝優先、囲み＝責任の範囲）。順番だけなら `chevron` か `flow`、比べるだけなら `matrix` にする。

- 箱（`nodes`）は2〜12個。`cell` は `[列, 行]` で左上が `[1, 1]`、6列×5行まで。横や縦に広げる箱だけ `span`（`[幅, 高さ]`）を書く。`tone` は `base`（既定）/ `primary`（主役）/ `warning`（注意）。格子の大きさは書かない（箱と囲みの位置から決まる）。
- 線（`edges`）は16本まで。`label` は12字まで。戻る線だけ `kind: "back"` にして、`label` に戻る条件を書く。同じ2つの箱を往復させるときも、片方を `back` にする。
- 囲み（`regions`）は4つまで。囲みどうしは重ねず、箱は囲みの中か外のどちらかに置く。
- `markers`（`n` と `target`）は、first-screen の `overview.section` にした図にだけ書く。`overview.markers` と同じ番号をすべて置く。

線の通り道とラベルの場所は、ビルドが決める。通せないときは配置を直さずに診断を返すので、箱の場所を変えるか、図を分ける。

```json
{
  "kind": "figure",
  "form": "grid-diagram",
  "id": "sec-approval",
  "claim": "二つの根拠は、共同承認で合流してから公開へ進む",
  "certainty": "inferred",
  "grid-diagram": {
    "nodes": [
      {"id": "exception", "name": "契約例外", "cell": [1, 1]},
      {"id": "price", "name": "料金改定案", "cell": [1, 3]},
      {"id": "approval", "name": "共同承認", "cell": [3, 2], "tone": "primary"},
      {"id": "release", "name": "限定して公開", "cell": [4, 2]},
      {"id": "rollback", "name": "撤回条件", "cell": [4, 3], "tone": "warning"}
    ],
    "edges": [
      {"from": "exception", "to": "approval", "label": "照合"},
      {"from": "price", "to": "approval"},
      {"from": "approval", "to": "release"},
      {"from": "release", "to": "approval", "kind": "back", "label": "食い違い"},
      {"from": "rollback", "to": "release", "label": "見張る"}
    ],
    "regions": [{"name": "根拠", "from": [1, 1], "to": [1, 3]}]
  }
}
```

**bars** — 同じ単位の量を、0から始まる横棒で並べる。2〜10本で、書いた順に上から並ぶ。`value` は0以上の数値。`compare` は必須で、`claim` の結論に関わる2本を選ぶ（`base` が比べる相手、`main` が主役）。差を示す必要がないときだけ `"none"` と書く。**倍率や差は書かない。ビルドが計算して、2本を線で結んで示す。**

```json
{
  "kind": "figure",
  "form": "bars",
  "id": "sec-waits",
  "claim": "道具を3回以上使う回答は、使わない回答の8倍かかる",
  "certainty": "confirmed",
  "bars": {
    "unit": "秒",
    "items": [
      {"name": "0回", "value": 5},
      {"name": "1回", "value": 14},
      {"name": "2回", "value": 22},
      {"name": "3回以上", "value": 40}
    ],
    "compare": {"base": "0回", "main": "3回以上"}
  }
}
```

**kpi** — 目立たせたい指標を1〜4個、横に並べる。指標ごとに、目標（`target`）か前回（`previous`）の**どちらか1つ**と、`better`（大きいほどよいなら `up`、小さいほどよいなら `down`）を必ず書く。時間・件数・費用のように減るほうがよいものは `down`。「目標に届いた」「あと1秒」「8回減った」はビルドが計算して書くので、書かない。比べる相手がない数値は、`points` の `value` に書く。

```json
{
  "kind": "figure",
  "form": "kpi",
  "id": "sec-goals",
  "claim": "品質は目標に届いたが、返事の速さはあと1秒足りない",
  "certainty": "confirmed",
  "kpi": {
    "items": [
      {"name": "試験の合格率", "value": 94, "unit": "%", "target": 90, "better": "up"},
      {"name": "返事が始まるまで", "value": 5, "unit": "秒", "target": 4, "better": "down"},
      {"name": "作り直しの回数", "value": 4, "unit": "回", "previous": 12, "better": "down"}
    ]
  }
}
```

**slope** — 同じ単位の量が、2つの時点でどう変わったかを線の傾きで見せる。項目は1〜5件。`from` と `to`（12字まで）は時点の名前で、項目ごとの `from` と `to` はそのときの値。`highlight` は必須で、`claim` の結論に当たる項目の名前を1つ書く。どれも同じ重さのときだけ `"none"`。変化の大きさと率はビルドが計算して添えるので、書かない。

```json
{
  "kind": "figure",
  "form": "slope",
  "id": "sec-change",
  "claim": "いちばん縮んだのは、遅い1割の待ち時間",
  "certainty": "confirmed",
  "slope": {
    "from": "改良の前",
    "to": "改良の後",
    "unit": "秒",
    "items": [
      {"name": "遅い1割の回答", "from": 50, "to": 40},
      {"name": "ふつうの回答", "from": 15, "to": 14},
      {"name": "最初の一語", "from": 6, "to": 5}
    ],
    "highlight": "遅い1割の回答"
  }
}
```

**waterfall** — 始めの値に増減を足していき、終わりの値になるまでを見せる。増減は2〜5件で、`delta` は増えるなら正、減るなら負。足した合計が `end.value` と合わなければビルドが止める。`reason`（30字まで・1文）は、**いちばん大きい増減にだけ**必ず書く（同じ大きさが並ぶときは、そのうち1つ）。「いちばん効いた」の印と、全体の向きと逆の増減の橙の枠は、ビルドが付ける。

```json
{
  "kind": "figure",
  "form": "waterfall",
  "id": "sec-savings",
  "claim": "転記をやめるだけで、減る時間の大半を占める",
  "certainty": "inferred",
  "waterfall": {
    "unit": "分",
    "start": {"name": "いまの時間", "value": 50},
    "steps": [
      {"name": "待ちをなくす", "delta": -8},
      {"name": "転記をやめる", "delta": -20, "reason": "同じ表を二つの部署が作っていたため"},
      {"name": "並べて進める", "delta": -5},
      {"name": "確認を足す", "delta": 4}
    ],
    "end": {"name": "見込み", "value": 21}
  }
}
```

**stairs** — 低い段から高い段へ、いまどこにいて、次へ上がるには何が要るかを見せる。段は3〜5段で、書いた順に低い段から並ぶ。`toNext`（20字まで）は次の段へ上がる条件で、いちばん高い段以外に必ず書き、いちばん高い段には書かない。`now` は必須で、いまいる段の名前を書く。当てはまる段がなければ `"none"`。「いまここ」の印はビルドが付ける。

```json
{
  "kind": "figure",
  "form": "stairs",
  "id": "sec-steps",
  "claim": "次の一歩は、型から外れた文書を出せなくすること",
  "certainty": "inferred",
  "stairs": {
    "steps": [
      {"name": "各自で書く", "toNext": "書き方の見本を1つ選ぶ"},
      {"name": "型を決める", "toNext": "型から外れたら出せなくする"},
      {"name": "必ず型に通す", "toNext": "直しの回数を数え始める"},
      {"name": "数で見直す"}
    ],
    "now": "型を決める"
  }
}
```

**pyramid** — 優先の順と、なぜその順かを見せる。上から順に3〜4層を書く。`axis`（8字まで）は上ほど何かを言い切る（例: 「上ほど先に守る」）。`why`（20字まで）はすべての層に必ず書き、その層の説明ではなく、**なぜその順に置くか**を書く。

```json
{
  "kind": "figure",
  "form": "pyramid",
  "id": "sec-order",
  "claim": "相手を決めるのが先で、見せ方は最後でよい",
  "certainty": "inferred",
  "pyramid": {
    "axis": "上ほど先に決める",
    "tiers": [
      {"name": "だれに届けるか", "why": "相手が違えば、書くことが全部変わる"},
      {"name": "何を約束するか", "why": "約束がないと、機能を選べない"},
      {"name": "どう見せるか", "why": "中身が決まるまで、試しても捨てる"}
    ]
  }
}
```

**選択肢の小図** — 問いカード（`askType: "decision"`）の選択肢には、grid-diagram と同じ書き方の小さな図を `figure` に付けられる。3列×3行まで、箱は1〜9個で、`markers` は書けない。案ごとに範囲・順序・配置が違うときに使い、取り下げていない選択肢の**すべてに付けるか、すべてに付けない**かのどちらかにする。箱のあいだは狭いので、線のラベルは3字くらいまで。小図の文字は本文の字数に数えない。

```json
{
  "id": "limited",
  "label": "限定対象で段階公開する",
  "benefit": "誤りの影響を限定対象に閉じたまま照合の効果を確かめられる",
  "tradeoff": "対象選定と承認・顧客対応の運用を追加で用意する必要がある",
  "figure": {
    "nodes": [
      {"id": "limited", "name": "限定して公開", "cell": [1, 1], "tone": "primary"},
      {"id": "check", "name": "影響を確かめる", "cell": [2, 1]},
      {"id": "expand", "name": "全顧客へ広げる", "cell": [3, 1]}
    ],
    "edges": [{"from": "limited", "to": "check"}, {"from": "check", "to": "expand"}]
  }
}
```

### 診断が出たら

- **長い・多い・入らない・引けない・図が高い**: 短くする、`details` へ移す、図を2つに分ける、のどれかで直す。
- **「名前：説明」の箇条書き**: 診断が `points` の書き換え例を出す。`certainty` は自分で選び、`note` を30字までの1文に直して、その narrative と差し替える。
- **流れ図に分かれ道がある**: 診断が、その図の実在する道で `cases` の書き換え例を出す。`flow` の中へ貼り、`name` と `outcome` を元の資料に書いてあることで書く。
- **`way` の線がない**: `way` の隣り合う2つの箱を見て、`edges` に線を足すか、`way` を直す。
- **「見せる」の1画面に収まらない**: `claim` か `sources` を短くするか、図を分ける。
- **図がない節**: 上の表から図を選ぶ。前の図の補足なら、その図の `details` へ移す。どちらにも当たらないときだけ `textReason` を書く。

## 共通契約

- **見出しはアクションタイトル**にする。述語を持つ自己完結した主張だけを見出しにし、トピック名（「性能について」「代替案」）を禁じる。「案Aは案Bより速いが検証が要る」のように、見出しだけで何を判断すべきかが分かる一文にする。1見出し＝1洞察、40字までにする（図の節の `claim` は40字を超えると断られる）。資料型テンプレートが必須と定める末尾の固定セクション見出し（「リスクと弱い前提」「不確かな点」「限界・確度」「限界・反証・確度」）は構造上のランドマークであり、アクションタイトル契約の適用外とする。それ以外の全セクション見出しには契約を適用する。h1 は `first-screen`（`document.title` 由来）専有であり、narrative に `<h1>` は置けない。
- **horizontal logic 自己検査**: 資料を完成させる前に、見出しだけを上から順に読め。見出しの列だけで承認/却下を判断できなければ、見出しを書き直す。
- **キャプションは takeaway**にする。図のキャプションはその図から持ち帰る1文にし、図の説明文・操作手順・凡例の言い換えを書かない（下記「図のキャプション規約」）。

## Pi/Katsura Qwen 固有の保守的縮退

Pi 上の Katsura Qwen では、必須事実の因果を原因→結果の原文どおりに保持するか引用する。順序が明示的な必須事実でない限り矢印や連番を描かず、許される推論は対象の直近で **推論** と明記する。因果・順序が不確かなら、flow ではなく `matrix`、`terms`、または文章を使う。この追加制約は同モデル専用であり、一般の図契約を緩めない。`profile` は `strict` を既定にする。

## 資料型の構成テンプレート（型付き IR）

### 提案承認型

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "proposal-example",
    "title": "料金改定は限定対象で段階公開する",
    "summary": "未確認の例外を含む改定を、限定対象で開始するか判断する。",
    "type": "proposal",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "限定対象で段階公開を始める。例外・請求・告知が同じ顧客群を指すことと、撤回条件の事前合意が前提。",
      "overview": {
        "section": "sec-alternatives",
        "markers": [
          {
            "n": 1,
            "label": "部門別確認の限界",
            "target": "sec-problem"
          },
          {
            "n": 2,
            "label": "限定対象で開始するか",
            "target": "sec-ask-decision"
          },
          {
            "n": 3,
            "label": "リスクと未検証点",
            "target": "sec-closing"
          }
        ]
      }
    },
    {
      "kind": "figure",
      "form": "matrix",
      "id": "sec-alternatives",
      "claim": "影響の範囲を絞れるのは、限定公開だけである",
      "certainty": "inferred",
      "matrix": {
        "rowAxis": "案",
        "columns": ["主な利点", "主なトレードオフ"],
        "rows": [
          {"name": "一斉公開", "cells": ["対象を分けずに早く反映できる", "計算誤りの影響が最初から広い"]},
          {"name": "変更を保留", "cells": ["新しい請求影響を発生させない", "改定の目的を達成できない"]},
          {"name": "限定対象で公開", "cells": ["影響と撤回条件を確かめられる", "対象選定と顧客対応が増える"]}
        ],
        "highlight": {"row": "限定対象で公開"}
      },
      "sources": ["説明用シナリオ（実在の顧客・契約のデータではない）"]
    },
    {
      "kind": "points",
      "id": "sec-problem",
      "claim": "部門別確認のままでは影響範囲を一度に検証できない",
      "certainty": "inferred",
      "items": [
        {"name": "法務", "note": "契約の例外だけを確かめる"},
        {"name": "請求", "note": "金額の計算だけを確かめる"},
        {"name": "顧客対応", "note": "告知の文面だけを確かめる"}
      ]
    },
    {
      "kind": "ask",
      "id": "sec-ask-decision",
      "askType": "decision",
      "question": "限定対象で開始しますか？",
      "evidence": "scripts/build_explainer.py:1",
      "options": [
        {"id": "limited", "label": "限定対象で公開する", "benefit": "影響が出ても対象顧客だけで止められる", "tradeoff": "対象外の顧客は恩恵を受けるまで待つ"},
        {"id": "all", "label": "一斉公開する", "benefit": "全顧客が同時に新しい承認経路を使える", "tradeoff": "例外分類の誤りが全顧客に及ぶ"}
      ],
      "defaultId": "limited"
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {"heading": "リスクと弱い前提", "items": ["例外分類が誤ると不利益が残る"]},
        {"heading": "不確かな点", "items": ["撤回に要する時間は未検証"]}
      ]
    }
  ]
}
```

読み順の要点: 新出用語が多いときだけ用語表（narrative）を先に置く。現状と問題・before/after・代替案比較は図の節（`figure` / `points`）で続け、図にできないものだけ narrative で書く。同じ判断文を末尾に重複させない。

### 仕組み理解型

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "system-example",
    "title": "承認地図は根拠と顧客影響を一つの経路で照合する",
    "summary": "共同承認の経路を理解するための仕組み説明。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この仕組みはなぜ安全か。"
    },
    {
      "kind": "figure",
      "form": "flow",
      "id": "sec-map",
      "claim": "根拠から公開までが一つの経路でつながる",
      "certainty": "inferred",
      "flow": {
        "laneAxis": "担当",
        "lanes": ["各部門", "承認者"],
        "nodes": [
          {"id": "collect", "name": "根拠を出す", "lane": "各部門"},
          {"id": "approve", "name": "照合する", "lane": "承認者"},
          {"id": "release", "name": "限定公開する", "lane": "各部門"}
        ],
        "edges": [
          {"from": "collect", "to": "approve"},
          {"from": "approve", "to": "release", "kind": "branch", "label": "一致"},
          {"from": "approve", "to": "collect", "kind": "back", "label": "食い違い"}
        ],
        "cases": [
          {"name": "一致する", "way": ["collect", "approve", "release"], "outcome": "対象を絞って公開する。"},
          {"name": "食い違う", "way": ["collect", "approve", "collect", "approve", "release"], "outcome": "公開を待ち、各部門が根拠を出し直す。"}
        ]
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {"heading": "限界・確度", "items": ["推論で補った箇所がある"]}
      ]
    }
  ]
}
```

読み順の要点: 全体地図 → 主要フロー（分かれ道があれば `cases`）→ 判断に不要な検証は `deep-dive`。

### 調査報告型

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "research-example",
    "title": "見出し列だけで判断できる資料は承認が速い",
    "summary": "見出し品質と承認速度の関係を調べた結果。",
    "type": "research",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "見出し品質は承認速度を左右するか。"
    },
    {
      "kind": "figure",
      "form": "evidence-map",
      "id": "sec-finding",
      "claim": "見出しが自己完結な資料は差し戻しが減る",
      "certainty": "inferred",
      "evidence-map": {
        "conclusion": "見出しを直す",
        "evidence": [
          {"supports": "差し戻しが減る", "note": "見出しを直した資料の月平均", "certainty": "inferred", "source": "調査メモ",
           "graph": {"kind": "compare", "from": {"name": "前", "value": 6}, "to": {"name": "後", "value": 2}, "unit": "件"}}
        ]
      },
      "details": [
        {"heading": "調べ方", "body": "<p>数え方は<a href=\"https://example.com/report\">調査メモ</a>にある。</p>"}
      ]
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {"heading": "限界・反証・確度", "items": ["サンプルが小さいため一般化は未確認"]}
      ]
    }
  ]
}
```

読み順の要点: 主要な発見は 1 発見 1 ブロック。定量が必要なときだけ可視化する。外部 `href` は `https:` のみ（レンダラが `link-domain` マーカーを付与する）。

## 図のキャプション規約

caption はその図から持ち帰る1文（takeaway）にする。図の説明文（「役割と操作の表」）や操作手順を書かない。読み手が図を1つだけ見て持ち帰るべき結論を書け。

- takeaway が図の特定のセル/ノード/エッジで証明されるなら、古い書き方の図（canonical IR）では `takeawayTargetIds` でその対象を **1〜3件** 指す。
- 局所の補足は `emphasis` で対象の直近に短く書く（全体で最大3件、対象ごとに1件まで、各ラベル40字以内）。
- 図全体がそのまま主張であり、指すべき単一の対象がないときだけ `takeawayScope: "whole"` を明示する。これは「caption 自体が図全体の takeaway だ」という意思表示で、視覚マーカーは付かない。`takeawayScope: "whole"` と `takeawayTargetIds` は併用できない。

## 共通の文法ブロック

必要な部品だけを使う。全セクションに全部を置く必要はない。

```html
<section>
  <p class="claim">この節で答える主張を1行で書く。</p>
  <figure class="figure">
    <!-- この節の図または表 -->
    <figcaption>この図から持ち帰る1文（takeaway）。説明文を書かない。</figcaption>
  </figure>
  <p class="evidence">根拠を2〜3行で、主張の近くに書く。</p>
  <details class="deep-dive"><summary>補足の検証過程</summary><pre>必要な詳細</pre></details>
</section>
```

### ask セクション — 未決事項・依頼・検証待ち主張

読み手に判断・行動・検証を求める箇所は `kind: "ask"` で明示する（narrative に `.ask` 生 HTML を書かない）。使い分けは次の1行ずつ。

- **未決事項は `askType: "decision"`**: これから決める選択。選択肢を2件以上並べ、各選択肢にトレードオフを添える。
- **ユーザーへの依頼は `askType: "request"`**: 誰が何をするかの手順。各手順に主体（役割）を付ける。
- **検証待ち主張は `askType: "hypothesis"`**: まだ確証がない主張と、その検証方法。

`decision`（問いカード）。選択肢は2件以上で、各選択肢に `benefit`（利点）と `tradeoff`（代償）を必ず書く。推奨は `defaultId`（必須。取り下げた選択肢は指せない）で、カードに「推奨」バッジが付く。読者が選ばなければ「お任せ＝推奨」として回収される。`evidence` には `file:line` か「」で囲んだ実行結果の引用を 200 字以内で書く（事実を読者に聞かないため）。再往復で捨てた案は `"withdrawn": true` で残す（取り消し線付きで表示され、選べない）。decision ask は1資料4問まで。案ごとに見た目（範囲・順序・配置）が違うなら、取り下げていない選択肢すべてに `figure`（小さな図。書き方は「図の節の書き方」の grid-diagram）を付ける。

```json
{
  "kind": "ask",
  "id": "sec-ask-decision",
  "askType": "decision",
  "question": "注釈を今回に含めますか？",
  "evidence": "scripts/build_explainer.py:1",
  "options": [
    {"id": "include", "label": "含める", "benefit": "注釈を使う場面の確認を今回のレビューで済ませられる", "tradeoff": "変更量が増えレビュー時間が延びる"},
    {"id": "later", "label": "次フェーズ", "benefit": "今回の変更を小さく保ち、戻す範囲を狭くできる", "tradeoff": "注釈による判断支援が次フェーズまで届かない"}
  ],
  "defaultId": "include"
}
```

`request`。各手順に意味ロール（`user` / `agent` / `third-party`）と表示名を付ける。

```json
{
  "kind": "ask",
  "id": "sec-ask-request",
  "askType": "request",
  "steps": [
    {"role": "user", "roleLabel": "あなた", "text": "specをレビューする"},
    {"role": "agent", "roleLabel": "Claude", "text": "planを執筆する"}
  ]
}
```

`hypothesis`。主張テキストと確度（`confirmed` / `inferred` / `unverified`）、検証方法を書く。

```json
{
  "kind": "ask",
  "id": "sec-ask-hypothesis",
  "askType": "hypothesis",
  "claim": {"text": "見出しだけで判断できる", "certainty": "inferred"},
  "verify": "検証方法: 見出し列のみで判断内容を言えるか確認する"
}
```

レンダラ出力の HTML 契約（`.ask` / `data-ask` / `.ask-options` 等）は checker が検証する。モデルは HTML を手書きせず IR だけを書く。

### 回収パネルと指摘層

全資料の末尾節の後に、ビルドが回収パネルを1つ自動生成する（decision ask が0件でも出る）。パネルを IR に書いてはならない。本文の `p` / `h2` / `h3` / `li` / `figure` / `blockquote` / `pre` / `table` にはビルドが `data-ve-blk="N"`（1 からの DOM 順）を付け、読者はブロックを指して 8 種のチップ（わからない / 図にしてほしい / もっと詳しく / 短くする / 削る / 言い換える / 事実を確認 / ここは良い）とひとことを付けられる。問いカードの UI 部品・回収パネル・段階表示の内側には番号を付けない。`data-ve-blk` は予約属性で、narrative にも compatibility にも書けない。コピーされる固定形は次のとおり。

```text
[visual-explain 回答]
資料: <title>
(<path> / id: <id> / schema: <ver> / asks: <digest>)
Q1. <問い>: <選択> / 補足: <自由記述>
Q2. <問い>: (未選択 = お任せ)
全体メモ: <自由記述>
## 指摘
#12 [図にしてほしい] 「<なぞった文字列（先頭 40 字）>」 <ひとこと>
#15 [ここは良い]
---
上の回答を反映して作業を続けてください。お任せの項目は推奨案で確定してください。
```

`#N` は資料内の `data-ve-blk="N"` を指す。`(未選択 = お任せ)` は推奨案で確定する。空の節（指摘 0 件、全体メモ空）は出さず、補足が空なら ` / 補足:` を省く。

## 図フォーマット

### flow — 順序・有向遷移・分岐

番号付きの順序や有向の遷移が意味を持つときに使う。新しい資料では `figure` の `flow`（先頭の「図の節の書き方」）で書く。以下は古い書き方の決まりである。昇格済みの canonical flow は**縦の spine**（読み順に上から下）で描かれ、**分岐・スキップは右側のレール**に載る。受理条件は**前向き（reading order 上で必ず下向き）・並行辺禁止・自己ループ禁止・分岐と合流はそれぞれ3以下・同時レール3以下・行予算28以下（ノード＋隣接リンク＋group ラベル行の合計）**である。これを超える構造は受理されない。受理不能なら flow をやめて `matrix` か文章へ縮退せよ（密度目安は flow 12ノード程度、`design-system.md` を参照）。canonical flow の IR での書き方は末尾の組み立て例を見よ。

互換節や単純な直線手順は、次のインライン `flow` を使ってよい。ノードは直接の兄弟にし、CSS の矢印に任せる。

```html
<ol class="flow">
  <li class="flow-node">入力を受け取る</li>
  <li class="flow-node">内容を検証する</li>
  <li class="flow-node">結果を返す</li>
</ol>
```

### layers — アーキテクチャ・層・レーン

レーン名と、そのレーンのノードカードを対にする。レーン順は処理または責務の順にする。

```html
<div class="layers">
  <section class="lane" data-lane>
    <p class="lane-label">利用者</p>
    <div class="lane-nodes"><div class="flow-node">要求</div></div>
  </section>
  <section class="lane" data-lane>
    <p class="lane-label">処理</p>
    <div class="lane-nodes"><div class="flow-node">検証</div></div>
  </section>
</div>
```

### compare — before/after・代替案対比

必ず2つの同等なフレームを並べ、各フレームに見出しを付ける。

```html
<div class="compare">
  <section class="compare-frame"><h3>Before</h3><p>現状の制約</p></section>
  <section class="compare-frame"><h3>After</h3><p>変更後の状態</p></section>
</div>
```

### matrix — トレードオフ・監査・ステータス

比較軸を列見出しにしたセマンティックな表を使う。縦罫線は使わず、横罫線だけで行を区切る。選択案は `option-card` と `data-tone="accent"` を組み合わせ、淡い背景だけで示す。選択案でも文字色、罫線色、枠色は変えない。セル内の記号だけに意味を持たせない。1画面あたり10行程度を目安にし、超えるなら軸を見直すか表を分ける。

```html
<div class="matrix">
  <table>
    <thead><tr><th class="matrix-label" scope="col">案</th><th class="matrix-label" scope="col">利点</th><th class="matrix-label" scope="col">制約</th></tr></thead>
    <tbody><tr class="option-card" data-tone="accent"><th class="matrix-label" scope="row">案A</th><td class="matrix-cell">速い</td><td class="matrix-cell">検証が必要</td></tr></tbody>
  </table>
</div>
```

### timeline — 経緯・ロードマップ

時点と出来事を対にし、時系列の順に置く。

```html
<ol class="timeline">
  <li class="timeline-item"><time datetime="2026-01">2026年1月</time><p>調査開始</p></li>
  <li class="timeline-item"><time datetime="2026-02">2026年2月</time><p>判断予定</p></li>
</ol>
```

### kpi — 効果・指標（互換節用の legacy HTML）

> **注記**: 新しい資料では `figure` の `kpi`（先頭の「図の節の書き方」）で書く。以下は互換節用の legacy マークアップである。

値、指標名、必要なら比較基準を近接させる。確定していない値を確定値として表示しない。

```html
<div class="kpi">
  <article class="kpi-card"><span class="kpi-value">42%</span><p>完了率</p></article>
  <article class="kpi-card"><span class="kpi-value">3日</span><p>処理時間</p></article>
</div>
```

### bars — 定量比較（互換節用の legacy HTML）

> **注記**: 新しい資料では `figure` の `bars`（先頭の「図の節の書き方」）で書く。以下は互換節用の legacy マークアップである。

量の比較にだけ使う。横棒の長さは `--value` に百分率で宣言し、座標を計算しない。数値をテキストでも併記する。

```html
<div class="bars">
  <div class="bar-row"><span>案A</span><span class="bar-track"><span class="bar-fill" style="--value: 64%"></span></span><strong>64%</strong></div>
  <div class="bar-row"><span>案B</span><span class="bar-track"><span class="bar-fill" style="--value: 38%"></span></span><strong>38%</strong></div>
</div>
```

### terms — 用語表

新出用語が多いときだけ、本文より前に置く。用語と一言の意味を対にする。

```html
<dl class="terms">
  <div class="term"><dt>ノード</dt><dd>処理または状態を表すカード。</dd></div>
  <div class="term"><dt>レーン</dt><dd>責務ごとに分けた行。</dd></div>
</dl>
```

### クラスとスロットの一覧

各図は次の親子関係を守る。内容だけを各スロットへ入れ、要素の座標や順序を CSS 以外で制御しない。

| 図 | コンテナ | 必須スロット |
| --- | --- | --- |
| flow | `flow` | 直接の子として順序どおりの `flow-node` |
| layers | `layers` | `lane` ごとに `lane-label` と `lane-nodes`、その中に `flow-node` |
| compare | `compare` | 直接の子として2個の `compare-frame` |
| matrix | `matrix` | セマンティックな `table`、`matrix-label` の見出し、`matrix-cell` の内容セル、比較対象は `option-card` |
| timeline | `timeline` | 時系列順の `timeline-item`、各項目の `time` と内容 |
| kpi | `kpi` | `kpi-card` ごとの `kpi-value` と指標名 |
| bars | `bars` | `bar-row` ごとのラベル、`bar-track` 内の `bar-fill`、数値 |
| terms | `terms` | `term` ごとの `dt` と `dd` |

## 図と本文の幅

本文と図は同じ 1080px の幅に揃う。表と流れ図が画面より広いときは、図の枠の中だけが横に動く。

## コネクタ宣言

分岐または合流が必要な `flow` / `layers` では、図全体を `figure` に入れるか、親要素に `data-connect-scope` を付けて接続スコープを作れ。その**子孫**の `flow` または `layers` に `data-connect` を置き、`始点ID->終点ID` をカンマ区切りで宣言せよ。`data-connect` をスコープ要素自身に置くな。`data-connect-scope` と `data-connect` を同じ要素に置くな。ID はその図の中で解決される。複数の図で同じ ID を再利用してはならない。

```html
<figure class="figure">
  <ol class="flow" data-connect="request->validate, validate->respond">
    <li class="flow-node" id="request">要求</li>
    <li class="flow-node" id="validate">検証</li>
    <li class="flow-node" id="respond">応答</li>
  </ol>
  <figcaption>隣接する処理だけを接続する。</figcaption>
</figure>
```

接続は同じレーン内の隣接ノード、または隣接レーン間だけに限定する。障害物回避や交差の解消はしない。これで表せない複雑なグラフは図を分割する。ノードの位置、接続点、線、矢印を手で描いてはならない。固定のコネクタ処理が辺の中点、曲線、矢印、再描画、視覚的な警告を扱い、`connection-text visually-hidden` の接続テキストも生成するため、これらを手で追加または変更してはならない。

これで表せない「配置そのものが意味を持つ図」は、自由なインライン SVG ではなく `figure` の `grid-diagram`（先頭の「図の節の書き方」）で描く。自由な SVG は checker が拒否する。

## 古い書き方（`kind: "canonical"`）— `visual-stage` profile だけが使う

ここから下は、新しい資料を書くときには読まなくてよい。生成済みの資料の読み直しと、`visual-stage` profile のために残してある。

古い書き方の図は canonical IR（**contractVersion 2 / @2**）から生成する。以下の組み立て例はすべて `selection.version: 2` を宣言する。takeaway 注釈を使うなら `takeawayTargetIds`（1〜3件）/ `emphasis`（全体で最大3件、対象ごとに1件まで、各40字以内）/ `takeawayScope: "whole"` を「図のキャプション規約」に従って IR に足す。

### matrix（二軸分類・交差比較）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-matrix",
    "title": "権限モデルの二軸整理",
    "summary": "役割と操作の交差で許可範囲を判断する。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-matrix",
        "relationship": {
          "kind": "two-axis",
          "capabilities": [
            "two-axis-classification",
            "intersection-comparison"
          ]
        },
        "selection": {
          "component": "matrix",
          "version": 2,
          "matchedCapabilities": [
            "two-axis-classification",
            "intersection-comparison"
          ]
        },
        "caption": "閲覧者は書き込みだけ不可、それ以外は全許可",
        "takeawayTargetIds": [
          "d-c4"
        ],
        "certainty": [
          {
            "id": "d-cert",
            "level": "confirmed",
            "statement": "管理者の全操作は仕様で確定。"
          }
        ],
        "sources": [
          {
            "id": "d-src",
            "label": "権限仕様 v3"
          }
        ],
        "accessibility": {
          "label": "許可マトリクス",
          "summary": "行が役割、列が操作の表。"
        },
        "matrix": {
          "rows": [
            {
              "id": "d-admin",
              "label": "管理者"
            },
            {
              "id": "d-viewer",
              "label": "閲覧者"
            }
          ],
          "columns": [
            {
              "id": "d-read",
              "label": "読み取り"
            },
            {
              "id": "d-write",
              "label": "書き込み"
            }
          ],
          "cells": [
            {
              "id": "d-c1",
              "rowId": "d-admin",
              "columnId": "d-read",
              "content": "許可",
              "certaintyRef": "d-cert",
              "sourceRef": "d-src"
            },
            {
              "id": "d-c2",
              "rowId": "d-admin",
              "columnId": "d-write",
              "content": "許可",
              "certaintyRef": "d-cert",
              "sourceRef": "d-src"
            },
            {
              "id": "d-c3",
              "rowId": "d-viewer",
              "columnId": "d-read",
              "content": "許可",
              "certaintyRef": "d-cert",
              "sourceRef": "d-src"
            },
            {
              "id": "d-c4",
              "rowId": "d-viewer",
              "columnId": "d-write",
              "content": "不可",
              "certaintyRef": "d-cert",
              "sourceRef": "d-src"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

1項目に複数の並列箇条書きを持つ場合は、`showColumnHeaders: false` で列見出し行を消し、セル `content` を配列にする。太字の行見出し＋`・`付きの複数箇条書きで描画される（`matrix` ペイロード抜粋）:

```json
"matrix": {
  "showColumnHeaders": false,
  "rows": [{"id": "r1", "label": "戦略・ビジョン"}],
  "columns": [{"id": "c1", "label": "論点"}],
  "cells": [
    {"id": "cell1", "rowId": "r1", "columnId": "c1",
     "content": ["国としての戦略的目標・ビジョンの設定", "各自治体・医療機関・支援企業等の明確な役割・目標設定"]}
  ]
}
```

### flow（順序・有向遷移・分岐）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

前向き・fan 3以下・レール3以下・行予算28以下を守る。超える構造は受理されないため、matrix か文章へ縮退する。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-flow",
    "title": "レビュー承認の流れ",
    "summary": "承認に至る順序と分岐を判断する。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-flow",
        "relationship": {
          "kind": "directed-graph",
          "capabilities": [
            "ordered-transition",
            "directed-transition"
          ]
        },
        "selection": {
          "component": "flow",
          "version": 2,
          "matchedCapabilities": [
            "ordered-transition",
            "directed-transition"
          ]
        },
        "caption": "一次レビューの合意なしに承認へ進めない",
        "takeawayTargetIds": [
          "f-e2"
        ],
        "certainty": [
          {
            "id": "f-cert",
            "level": "confirmed",
            "statement": "起案から一次レビューへの遷移は確定。"
          }
        ],
        "sources": [
          {
            "id": "f-src",
            "label": "レビュー運用手順"
          }
        ],
        "accessibility": {
          "label": "承認フロー",
          "summary": "起案・一次レビュー・承認の順の有向グラフ。"
        },
        "flow": {
          "nodes": [
            {
              "id": "f-draft",
              "label": "起案"
            },
            {
              "id": "f-review",
              "label": "一次レビュー"
            },
            {
              "id": "f-approve",
              "label": "承認"
            }
          ],
          "edges": [
            {
              "id": "f-e1",
              "from": "f-draft",
              "to": "f-review",
              "relation": "ordered-transition",
              "label": "提出"
            },
            {
              "id": "f-e2",
              "from": "f-review",
              "to": "f-approve",
              "relation": "directed-transition",
              "label": "合意"
            }
          ],
          "startId": "f-draft"
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### enumeration（並列列挙）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

2〜6項目（`presentation: "columns"` は2〜4）。`blockContent: "number"` では番号はレンダラが採番し、全 item に `title` が必要。`description` は任意補足で、全 item で省略するか全 item で指定する（歯抜け不可）。`descriptionEmphasis` で文中強調（`dg-em`）対象を1フレーズ指定できる（1 item につき最大1個）。list（縦）は説明をコンセプトの右、columns（横）は下に置く。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-enum",
    "title": "並列項目の列挙",
    "summary": "順序を持たない並列関係を示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-enum",
        "relationship": {
          "kind": "parallel-enumeration",
          "capabilities": [
            "parallel-itemization"
          ]
        },
        "selection": {
          "component": "enumeration",
          "version": 2,
          "matchedCapabilities": [
            "parallel-itemization"
          ]
        },
        "caption": "検討対象の並列項目",
        "certainty": [
          {
            "id": "e-cert",
            "level": "confirmed",
            "statement": "3項目は同一会議で合意された範囲。"
          }
        ],
        "sources": [
          {
            "id": "e-src",
            "label": "議事録 2026-06"
          }
        ],
        "accessibility": {
          "label": "並列項目の列挙",
          "summary": "番号付きの縦リストで3項目を並列に示す。"
        },
        "enumeration": {
          "items": [
            {
              "id": "e-a",
              "title": "福利厚生",
              "description": [
                "従業員向けに無料のフィットネス利用券を配布する"
              ],
              "descriptionEmphasis": "無料のフィットネス利用券"
            },
            {
              "id": "e-b",
              "title": "監査ログ",
              "description": [
                "必要な保持期間を決める"
              ]
            },
            {
              "id": "e-c",
              "title": "通知チャネル",
              "description": [
                "通知経路を統合する"
              ]
            }
          ],
          "presentation": "list",
          "blockContent": "number"
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### chevron（線形順序）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

2〜6段（`orientation: "horizontal"` は3〜6段）。`blockContent: "number"` では番号をレンダラが採番し、全 step に `title` が必要。`description` は任意補足で全有/全無。縦型は説明をコンセプトの右、横型は下に置く。`loop: true` は縦型のみで `closed-loop` capability と併用し、レールはコンセプト列だけに沿わせる。縦型 `description` は1〜3行・各40字以内、横型は1〜2行・各30字以内。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-chevron",
    "title": "処理フローの4段階",
    "summary": "縦型チェブロンで線形順序を示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-chevron",
        "relationship": {
          "kind": "ordered-sequence",
          "capabilities": [
            "linear-sequence"
          ]
        },
        "selection": {
          "component": "chevron",
          "version": 2,
          "matchedCapabilities": [
            "linear-sequence"
          ]
        },
        "caption": "受付から報告までの4段",
        "certainty": [
          {
            "id": "c-cert",
            "level": "confirmed",
            "statement": "4段は運用手順書に準拠。"
          }
        ],
        "sources": [
          {
            "id": "c-src",
            "label": "運用手順書 v3"
          }
        ],
        "accessibility": {
          "label": "処理フローのチェブロン",
          "summary": "縦型の番号付き4段で線形順序を示す。"
        },
        "chevron": {
          "steps": [
            {
              "id": "c-intake",
              "title": "受付",
              "description": [
                "依頼を記録する",
                "担当を割り当てる"
              ]
            },
            {
              "id": "c-verify",
              "title": "検証",
              "description": [
                "入力を確認する",
                "不足を差し戻す"
              ]
            },
            {
              "id": "c-execute",
              "title": "実行",
              "description": [
                "手順に従い処理する",
                "結果を保存する"
              ]
            },
            {
              "id": "c-report",
              "title": "報告",
              "description": [
                "完了を記録する",
                "関係者へ通知する"
              ]
            }
          ],
          "orientation": "vertical",
          "blockContent": "number",
          "loop": false
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

横型 number モードも番号＋`title`を図形内に置き、説明は下へ分離する。全 step から`description`を省略した場合は、空の説明欄を生成せずコンセプトだけを表示する。

### pyramid（優先階層）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

3〜4層（上から下＝頂点から基盤）。`label` 12字以内、`sub` 30字以内。頂点層のみ強調面。幅は `ve-pyramid-count-{3,4}` と `ve-pyramid-index-{n}` の列挙クラスで割り当てる。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-pyramid",
    "title": "優先度の階層",
    "summary": "上ほど重要な4層を示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-pyramid",
        "relationship": {
          "kind": "layered-priority",
          "capabilities": [
            "priority-layering"
          ]
        },
        "selection": {
          "component": "pyramid",
          "version": 2,
          "matchedCapabilities": [
            "priority-layering"
          ]
        },
        "caption": "優先度の4層ピラミッド",
        "certainty": [
          {
            "id": "p-cert",
            "level": "confirmed",
            "statement": "4層は経営会議で合意。"
          }
        ],
        "sources": [
          {
            "id": "p-src",
            "label": "戦略方針 v2"
          }
        ],
        "accessibility": {
          "label": "優先度ピラミッド",
          "summary": "上から下へ4層の優先度を示す。"
        },
        "pyramid": {
          "tiers": [
            {
              "id": "p-apex",
              "label": "最優先事項"
            },
            {
              "id": "p-high",
              "label": "重要施策",
              "sub": "四半期で追う重点領域"
            },
            {
              "id": "p-mid",
              "label": "維持管理"
            },
            {
              "id": "p-base",
              "label": "基盤整備"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### stairs（成熟度階段）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

3〜5段（低い段から高い段）。`label` 14字以内。`highlightId` で現在地段を指定する（省略可）。到達済み=紺、現在地=teal＋`← 現在地`、未到達=neutral。高さは `ve-stairs-count-{3..5}` と `ve-stairs-index-{n}` の列挙クラスで割り当てる。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-stairs",
    "title": "成熟度の階段",
    "summary": "5段で成熟度と現在地を示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-stairs",
        "relationship": {
          "kind": "staged-maturity",
          "capabilities": [
            "maturity-staging"
          ]
        },
        "selection": {
          "component": "stairs",
          "version": 2,
          "matchedCapabilities": [
            "maturity-staging"
          ]
        },
        "caption": "成熟度の5段階",
        "certainty": [
          {
            "id": "s-cert",
            "level": "confirmed",
            "statement": "5段は成熟度モデルに準拠。"
          }
        ],
        "sources": [
          {
            "id": "s-src",
            "label": "成熟度モデル v1"
          }
        ],
        "accessibility": {
          "label": "成熟度階段",
          "summary": "低い段から高い段へ5段の成熟度を示す。"
        },
        "stairs": {
          "highlightId": "s-3",
          "stages": [
            {
              "id": "s-1",
              "label": "未整備"
            },
            {
              "id": "s-2",
              "label": "部分導入"
            },
            {
              "id": "s-3",
              "label": "標準化"
            },
            {
              "id": "s-4",
              "label": "最適化"
            },
            {
              "id": "s-5",
              "label": "自律運用"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### logic-tree（構成の分解）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

2〜4枝。`root.label` 20字以内、`branch.label` 16字以内、`leaf.text` 40字以内。各枝の leaf は0〜2件。深さは root → branch → leaf の2段固定。接続線はレンダラ所有（grid＋境界線、`data-ve-from/to` 禁止）。狭い画面では root 上・枝下の縦積み（DOM 順序は root が先）。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-logic-tree",
    "title": "構成の分解",
    "summary": "3枝で全体テーマを分解する。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-logic-tree",
        "relationship": {
          "kind": "hierarchical-decomposition",
          "capabilities": [
            "mece-decomposition"
          ]
        },
        "selection": {
          "component": "logic-tree",
          "version": 2,
          "matchedCapabilities": [
            "mece-decomposition"
          ]
        },
        "caption": "全体テーマの3枝分解",
        "certainty": [
          {
            "id": "lt-cert",
            "level": "inferred",
            "statement": "分解はレビューで合意（MECE は機械未検証）。"
          }
        ],
        "sources": [
          {
            "id": "lt-src",
            "label": "分解メモ v1"
          }
        ],
        "accessibility": {
          "label": "ロジックツリー",
          "summary": "左に全体、右に枝と詳細を示す。"
        },
        "logic-tree": {
          "root": {
            "id": "lt-root",
            "label": "全体テーマ"
          },
          "branches": [
            {
              "id": "lt-a",
              "label": "市場機会"
            },
            {
              "id": "lt-b",
              "label": "実装負債",
              "leaves": [
                {
                  "id": "lt-b1",
                  "text": "レガシー連携"
                }
              ]
            },
            {
              "id": "lt-c",
              "label": "運用体制",
              "leaves": [
                {
                  "id": "lt-c1",
                  "text": "オンコール"
                },
                {
                  "id": "lt-c2",
                  "text": "権限委譲"
                }
              ]
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### waterfall（加算的ブリッジ）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

`displayPrecision`・`title`・`unitLabel`・`axisTicks` は必須。数値は `int | Decimal` のみ（`build_explainer.py` は `parse_float=Decimal`）。`valueText` は不透明な表示テキストで、`value`/`delta` との照合はしない。`steps` は 1〜5 件（期首・期末込みで最大 7 本）。`axisTicks` の各値は 0..v_max の数値文字列であること。v2 は renderer-SVG（Y 軸・目盛・点線コネクタ・期首/期末塗り棒）で、幾何は整数座標へ丸める。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-waterfall",
    "title": "利益ブリッジ",
    "summary": "期首から増減を経て期末へ。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-waterfall",
        "relationship": {
          "kind": "additive-bridge",
          "capabilities": [
            "additive-bridging"
          ]
        },
        "selection": {
          "component": "waterfall",
          "version": 2,
          "matchedCapabilities": [
            "additive-bridging"
          ]
        },
        "caption": "営業利益の増減ブリッジ",
        "certainty": [
          {
            "id": "wf-cert",
            "level": "confirmed",
            "statement": "台帳と一致。"
          }
        ],
        "sources": [
          {
            "id": "wf-src",
            "label": "利益台帳"
          }
        ],
        "accessibility": {
          "label": "ウォーターフォール",
          "summary": "期首利益から増減を経て期末利益へ。"
        },
        "waterfall": {
          "displayPrecision": 1,
          "title": "営業利益",
          "unitLabel": "億円",
          "axisTicks": [
            "0",
            "50",
            "100",
            "150"
          ],
          "start": {
            "id": "wf-start",
            "label": "期首",
            "value": 90,
            "valueText": "90"
          },
          "steps": [
            {
              "id": "wf-s1",
              "label": "価格改定",
              "delta": 40,
              "tone": "positive",
              "valueText": "+40"
            },
            {
              "id": "wf-s2",
              "label": "値引き",
              "delta": -50,
              "tone": "warning",
              "valueText": "−50"
            }
          ],
          "end": {
            "id": "wf-end",
            "label": "期末",
            "value": 80,
            "valueText": "80"
          }
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### slope（2時点比較）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

`title`・`unitLabel` は必須。`highlightId` で注目系列を1本指定できる（省略可）。
```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-slope",
    "title": "2時点比較",
    "summary": "同一単位で開始と終了を比較する。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-slope",
        "relationship": {
          "kind": "two-point-change",
          "capabilities": [
            "two-point-comparison"
          ]
        },
        "selection": {
          "component": "slope",
          "version": 2,
          "matchedCapabilities": [
            "two-point-comparison"
          ]
        },
        "caption": "主要指標の推移",
        "certainty": [
          {
            "id": "sl-cert",
            "level": "confirmed",
            "statement": "台帳値。"
          }
        ],
        "sources": [
          {
            "id": "sl-src",
            "label": "月次台帳"
          }
        ],
        "accessibility": {
          "label": "スロープ",
          "summary": "2時点の値変化。"
        },
        "slope": {
          "title": "主要指標",
          "axes": {
            "fromLabel": "開始",
            "toLabel": "終了"
          },
          "unitLabel": "件",
          "highlightId": "sl-1",
          "items": [
            {
              "id": "sl-1",
              "label": "売上",
              "fromValue": 10,
              "toValue": 40,
              "fromValueText": "10件",
              "toValueText": "40件",
              "tone": "positive"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### evidence-map（論拠地図）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-em",
    "title": "論拠地図",
    "summary": "結論と根拠の対応。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-em",
        "relationship": {
          "kind": "claim-support",
          "capabilities": [
            "claim-support-mapping"
          ]
        },
        "selection": {
          "component": "evidence-map",
          "version": 2,
          "matchedCapabilities": [
            "claim-support-mapping"
          ]
        },
        "caption": "移行判断の論拠",
        "certainty": [
          {
            "id": "em-cert",
            "level": "confirmed",
            "statement": "監査済み。"
          },
          {
            "id": "em-inf",
            "level": "inferred",
            "statement": "推定。"
          }
        ],
        "sources": [
          {
            "id": "em-src",
            "label": "報告書"
          }
        ],
        "accessibility": {
          "label": "論拠地図",
          "summary": "結論1件と根拠2件。"
        },
        "evidence-map": {
          "conclusion": {
            "id": "em-conc",
            "label": "移行を開始すべき"
          },
          "evidence": [
            {
              "id": "em-e1",
              "label": "コスト増加",
              "certaintyRef": "em-cert",
              "sourceRef": "em-src"
            },
            {
              "id": "em-e2",
              "label": "期間見積",
              "certaintyRef": "em-inf"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### bars（単軸定量比較）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

`title`・`unitLabel` は必須。`items` は 1〜10 件。`highlightId` で主題の1本だけ teal にできる（省略可）。`value` は数値文字列、`valueText` は表示用。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-bars",
    "title": "棒グラフ比較",
    "summary": "2系列の定量比較を示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-bars",
        "relationship": {
          "kind": "quantitative-comparison",
          "capabilities": [
            "single-axis-quantity",
            "ranked-comparison"
          ]
        },
        "selection": {
          "component": "bars",
          "version": 2,
          "matchedCapabilities": [
            "single-axis-quantity",
            "ranked-comparison"
          ]
        },
        "caption": "日本の女性役員割合が最も低い",
        "certainty": [
          {
            "id": "b-cert",
            "level": "confirmed",
            "statement": "公開統計に基づく。"
          }
        ],
        "sources": [
          {
            "id": "b-src",
            "label": "役員統計 2021"
          }
        ],
        "accessibility": {
          "label": "棒グラフ",
          "summary": "各国の女性役員割合を横棒で比較する。"
        },
        "bars": {
          "title": "各国の女性役員割合（2021年）",
          "unitLabel": "%",
          "highlightId": "b2",
          "items": [
            {
              "id": "b1",
              "label": "フランス",
              "value": "45.3",
              "valueText": "45.3%"
            },
            {
              "id": "b2",
              "label": "日本",
              "value": "7.5",
              "valueText": "7.5%"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### kpi（主要指標・リング型）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

`items` は 1〜5 件（1行3個まで）。`value`・`unit`・`caption` を各 item に置く。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-kpi",
    "title": "KPI 指標",
    "summary": "リング型の主要指標を示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-doc-kpi",
        "relationship": {
          "kind": "headline-metrics",
          "capabilities": [
            "metric-highlight"
          ]
        },
        "selection": {
          "component": "kpi",
          "version": 2,
          "matchedCapabilities": [
            "metric-highlight"
          ]
        },
        "caption": "プログラム満足度の主要指標",
        "certainty": [
          {
            "id": "k-cert",
            "level": "confirmed",
            "statement": "アンケート集計に基づく。"
          }
        ],
        "sources": [
          {
            "id": "k-src",
            "label": "満足度調査 2024"
          }
        ],
        "accessibility": {
          "label": "KPI 指標",
          "summary": "満足度をリング型の数値で示す。"
        },
        "kpi": {
          "items": [
            {
              "id": "k1",
              "value": "88",
              "unit": "%",
              "caption": "本プログラムの満足度"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### grid-diagram（格子上の配置）@2

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

配置そのものが意味を持つとき（近さ＝関係、上下＝優先、囲み＝責任範囲）だけ使う。12 形式で表せるならそちらを使う。`grid` は列・行とも 1〜6。ノードは 2〜12 件で、`cell` は 1 始まりの `[列, 行]`、`span`（`[幅, 高さ]`）は任意、`label` は 14 字以内（1 行に収まらなければ半角か全角の空白 1 つの位置、無ければ中央で 2 行に折る）。`tone` は `base`（既定）/ `primary`（主役）/ `warning`（注意の枠）。`regions` は 0〜4 件の囲み（`label` 8 字以内、囲み同士は重ねない）、`edges` は 0〜16 件で `id` / `from` / `to` と任意の `label`（10 字以内）を持つ。座標・経路・色は書かない（ビルドが決める）。

ビルドは線を直交 1 回折れ（水平→垂直、ふさがっていれば垂直→水平）で引き、次のどれかに当たると**配置を直さずに**診断を返す: 2 つのノードが同じマスを占める / ノードが囲みの境界をまたぐ / 線が端点以外のノードを横切る / 線が囲みのラベルに重なる（「囲み '<id>' のラベルに線が重なります」） / ラベルがノードや囲みに収まらない・線のラベルを置く場所がない（線のラベル同士、ノード、囲みのラベルに重ならない場所を、折れの向きを替えながら探す） / 参照先が無い・文字列でない・格子の外を指す。id の重複（ノード・囲み・線のあいだも含む）は、どの検証モードでも報告される。診断を読んでマスを置き直す（ラベル付きの線は、端点のあいだに空きマスを 1 つ置くと通りやすい）。

`markers`（`n` / `target` / 任意の `ask`）は first-screen の全体図（`overview.section`）にした grid-diagram にだけ書き、`overview.markers` と同じ番号をすべて置く。番号はノードの右上に青い丸で描かれ、直後の番号一覧にも並ぶ。`ask` を書くなら、同じ番号の `overview.markers[].target` と同じ id にする。takeaway 注釈（`takeawayTargetIds` / `emphasis`）は使えない（強調は `tone` で宣言する）。

ビルドは図の直後に、ノード・囲み（中が空なら「中は空」）・線・番号を並べた読み上げ用の一覧（`ul.ve-gd-relations.visually-hidden`）を自動で出す。このクラス（`visually-hidden` / `ve-gd-relations`）は予約済みで、narrative や compatibility には書けない。一覧は本文の字数に数えない。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "grid-diagram-demo",
    "title": "承認の配置図",
    "summary": "根拠と顧客影響が共同承認で合流する位置を格子で示す。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-grid",
        "relationship": {
          "kind": "spatial-layout",
          "capabilities": [
            "spatial-placement"
          ]
        },
        "selection": {
          "component": "grid-diagram",
          "version": 2,
          "matchedCapabilities": [
            "spatial-placement"
          ]
        },
        "caption": "何を見るか: 二つの根拠が共同承認で合流する位置",
        "certainty": [
          {
            "id": "cert-grid",
            "level": "inferred",
            "statement": "説明用の配置。"
          }
        ],
        "sources": [
          {
            "id": "src-grid",
            "label": "承認手順メモ"
          }
        ],
        "accessibility": {
          "label": "承認の配置図",
          "summary": "左に根拠、中央に共同承認、右に公開と撤回条件を置く。"
        },
        "grid-diagram": {
          "grid": {
            "cols": 4,
            "rows": 3
          },
          "nodes": [
            {
              "id": "exception",
              "label": "契約例外",
              "cell": [
                1,
                1
              ]
            },
            {
              "id": "price",
              "label": "料金改定案",
              "cell": [
                1,
                3
              ]
            },
            {
              "id": "approval",
              "label": "共同承認",
              "cell": [
                3,
                2
              ],
              "tone": "primary"
            },
            {
              "id": "rollback",
              "label": "撤回条件",
              "cell": [
                4,
                3
              ],
              "tone": "warning"
            }
          ],
          "regions": [
            {
              "id": "legal",
              "label": "根拠",
              "from": [
                1,
                1
              ],
              "to": [
                1,
                3
              ]
            }
          ],
          "edges": [
            {
              "id": "e-exception",
              "from": "exception",
              "to": "approval",
              "label": "照合"
            },
            {
              "id": "e-price",
              "from": "price",
              "to": "approval"
            },
            {
              "id": "e-rollback",
              "from": "approval",
              "to": "rollback",
              "label": "見張る"
            }
          ]
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "説明用の配置で、実データではない。"
          ]
        }
      ]
    }
  ]
}
```

### mixed（matrix ＋ 互換 ＋ flow）

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

canonical セクションと互換節を1つの資料に順序どおり並べる。互換節は `provenance` に `source=legacy-html-insertion` と `reason`（`unmigrated-format` か `weak-model-degradation`）と `format` を持ち、canonical の選択・レジストリ・レンダラをバイパスして同じ組み立てに入る。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-mixed",
    "title": "混在資料",
    "summary": "canonical と互換を並べる。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-mx",
        "relationship": {
          "kind": "two-axis",
          "capabilities": [
            "two-axis-classification"
          ]
        },
        "selection": {
          "component": "matrix",
          "version": 2,
          "matchedCapabilities": [
            "two-axis-classification"
          ]
        },
        "caption": "管理者は読み取りを許可される",
        "takeawayScope": "whole",
        "certainty": [
          {
            "id": "mx-c",
            "level": "confirmed",
            "statement": "確定。"
          }
        ],
        "sources": [
          {
            "id": "mx-s",
            "label": "権限仕様"
          }
        ],
        "accessibility": {
          "label": "許可マトリクス",
          "summary": "行が役割、列が操作。"
        },
        "matrix": {
          "rows": [
            {
              "id": "mx-r",
              "label": "管理者"
            }
          ],
          "columns": [
            {
              "id": "mx-col",
              "label": "読み取り"
            }
          ],
          "cells": [
            {
              "id": "mx-cell",
              "rowId": "mx-r",
              "columnId": "mx-col",
              "content": "許可"
            }
          ]
        }
      }
    },
    {
      "kind": "compatibility",
      "id": "sec-legacy",
      "markup": "<div class=\"layers\"><div class=\"lane\"><span class=\"lane-label\">入力</span><div class=\"lane-nodes\"><div class=\"flow-node\">受付</div></div></div></div>",
      "provenance": {
        "source": "legacy-html-insertion",
        "reason": "unmigrated-format",
        "format": "layers"
      }
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-fl",
        "relationship": {
          "kind": "directed-graph",
          "capabilities": [
            "ordered-transition"
          ]
        },
        "selection": {
          "component": "flow",
          "version": 2,
          "matchedCapabilities": [
            "ordered-transition"
          ]
        },
        "caption": "起案は承認へ進む",
        "takeawayScope": "whole",
        "certainty": [
          {
            "id": "fl-c",
            "level": "confirmed",
            "statement": "確定。"
          }
        ],
        "sources": [
          {
            "id": "fl-s",
            "label": "運用手順"
          }
        ],
        "accessibility": {
          "label": "承認フロー",
          "summary": "起案・承認の順。"
        },
        "flow": {
          "nodes": [
            {
              "id": "fl-a",
              "label": "起案"
            },
            {
              "id": "fl-b",
              "label": "承認"
            }
          ],
          "edges": [
            {
              "id": "fl-e",
              "from": "fl-a",
              "to": "fl-b",
              "relation": "ordered-transition"
            }
          ],
          "startId": "fl-a"
        }
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```

### narrative + mixed（narrative ＋ canonical ＋ compatibility 三種混在）

> **古い書き方。** 新しい資料では受け付けない。`kind: "figure"` で書く（先頭の「図の節の書き方」）。ここは生成済みの資料と `visual-stage` profile のために残す。

`kind: "narrative"` は第一画面や末尾節などの散文を id + markup だけで宣言する（`provenance` を持たない。持たせると `invalid_narrative_section` で拒否される）。markup は限定 HTML（見出し・段落・リスト・`details`・`.ask` など）で、`style` / `script` / `meta` / `iframe` / `form` / `link` / `base` / `object` / `embed`、インライン `style` 属性、`on*` イベント属性、外部 URL は禁止される。1つの assembly の中で narrative・canonical・compatibility を読み順で並べられる。

```json
{
  "schemaVersion": 2,
  "document": {
    "id": "doc-narrative-mixed",
    "title": "3施策の同時実施判断",
    "summary": "narrative の前後を canonical enumeration と compatibility layers で挟んだ混在資料。",
    "type": "system",
    "profile": "strict"
  },
  "sections": [
    {
      "kind": "first-screen",
      "id": "sec-first",
      "conclusion": "この資料の判断を進めます。"
    },
    {
      "kind": "canonical",
      "ir": {
        "id": "sec-narr-enum",
        "relationship": {
          "kind": "parallel-enumeration",
          "capabilities": [
            "parallel-itemization"
          ]
        },
        "selection": {
          "component": "enumeration",
          "version": 2,
          "matchedCapabilities": [
            "parallel-itemization"
          ]
        },
        "caption": "検討対象の並列項目",
        "certainty": [
          {
            "id": "narr-e-cert",
            "level": "confirmed",
            "statement": "3項目は同一会議で合意された範囲。"
          }
        ],
        "sources": [
          {
            "id": "narr-e-src",
            "label": "議事録 2026-06"
          }
        ],
        "accessibility": {
          "label": "並列項目の列挙",
          "summary": "番号付きの縦リストで3項目を並列に示す。"
        },
        "enumeration": {
          "items": [
            {
              "id": "narr-item-a",
              "title": "福利厚生",
              "description": [
                "従業員向けに無料のフィットネス利用券を配布する"
              ],
              "descriptionEmphasis": "無料のフィットネス利用券"
            },
            {
              "id": "narr-item-b",
              "title": "監査ログ",
              "description": [
                "必要な保持期間を決定する"
              ]
            },
            {
              "id": "narr-item-c",
              "title": "通知チャネル",
              "description": [
                "通知経路を一つに統合する"
              ]
            }
          ],
          "presentation": "list",
          "blockContent": "number"
        }
      }
    },
    {
      "kind": "compatibility",
      "id": "sec-narr-legacy",
      "markup": "<div class=\"layers\" aria-label=\"レイヤ構成\"><div class=\"lane\"><span class=\"lane-label\">入力</span><div class=\"lane-nodes\"><div class=\"flow-node\">受付</div></div></div><div class=\"lane\"><span class=\"lane-label\">処理</span><div class=\"lane-nodes\"><div class=\"flow-node\">検証</div></div></div></div>",
      "provenance": {
        "source": "legacy-html-insertion",
        "reason": "unmigrated-format",
        "format": "layers"
      }
    },
    {
      "kind": "closing",
      "id": "sec-closing",
      "blocks": [
        {
          "heading": "限界・確度",
          "items": [
            "推論を含む"
          ]
        }
      ]
    }
  ]
}
```
