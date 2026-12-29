"""Shared figure and points sections for the @3 figure tests; every helper returns a fresh copy."""
from __future__ import annotations

import copy

_LOOP = {
    "laneAxis": "誰がやるか", "lanes": ["エージェント", "機械", "読み手"],
    "nodes": [
        {"id": "write", "name": "IRを書く", "lane": "エージェント"},
        {"id": "build", "name": "ビルドする", "lane": "機械"},
        {"id": "check", "name": "検査する", "lane": "機械"},
        {"id": "look", "name": "目で確かめる", "lane": "エージェント"},
        {"id": "judge", "name": "判断を返す", "lane": "読み手"},
        {"id": "apply", "name": "反映する", "lane": "エージェント"},
    ],
    "edges": [
        {"from": "write", "to": "build"},
        {"from": "build", "to": "check"},
        {"from": "check", "to": "look", "kind": "branch", "label": "合格"},
        {"from": "check", "to": "write", "kind": "back", "label": "不合格"},
        {"from": "look", "to": "judge"},
        {"from": "judge", "to": "apply"},
        {"from": "apply", "to": "write", "kind": "back", "label": "設計が変わる指摘"},
    ],
    "cases": [
        {"name": "一度で通る", "way": ["write", "build", "check", "look", "judge", "apply"], "outcome": "作り直しなしで、判断まで進む。"},
        {"name": "検査で落ちる", "way": ["write", "build", "check", "write", "build", "check", "look", "judge", "apply"],
         "outcome": "HTMLは直さず、IRに戻って作り直す。"},
    ],
}
_EVIDENCE = {"conclusion": "今四半期で開始", "evidence": [
    {"supports": "費用が増える", "note": "運用費が前年より増えた", "certainty": "confirmed", "source": "社内の月次集計",
     "graph": {"kind": "change", "percent": 18, "from": "前年", "to": "今年"}},
    {"supports": "時間がかかる", "note": "同規模の移行にかかる期間", "certainty": "inferred", "source": "公開事例",
     "graph": {"kind": "range", "low": 3, "high": 4, "unit": "ヶ月"}},
    {"supports": "障害が減る", "note": "移行後の月平均", "certainty": "unverified", "source": "見積もり",
     "graph": {"kind": "compare", "from": {"name": "前", "value": 12}, "to": {"name": "後", "value": 8}, "unit": "件"}},
]}
_ENUM = {"items": [
    {"name": "話し終わり", "value": "0.9", "unit": "秒", "note": "その後、音が小さいままだったとき"},
    {"name": "上限", "value": "15", "unit": "秒", "note": "話の途中でも強制的に区切る", "attention": True},
]}


def flow_section(sid: str = "sec-loop", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "flow", "claim": "検査に落ちたら必ずIRに戻って作り直す",
            "certainty": "confirmed", "flow": copy.deepcopy(_LOOP), **extra}


def evidence_section(sid: str = "sec-why", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "evidence-map", "claim": "移行は今四半期に始めるのがよい",
            "certainty": "inferred", "evidence-map": copy.deepcopy(_EVIDENCE), **extra}


def enumeration_section(sid: str = "sec-limits", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "enumeration", "claim": "録音は2つの条件のどちらかで終わる",
            "certainty": "confirmed", "enumeration": copy.deepcopy(_ENUM), **extra}


def points_section(sid: str = "sec-listen", **extra) -> dict:
    items = copy.deepcopy(_ENUM["items"])
    items[1].pop("attention")
    return {"kind": "points", "id": sid, "claim": "聞き取りは0.9秒の静けさで終わり、長くても15秒で区切る",
            "certainty": "confirmed", "items": items, **extra}


_MATRIX = {
    "rowAxis": "操作", "columns": ["ふだん", "危険を許す"],
    "rows": [
        {"name": "読むだけ", "cells": [{"mark": "yes", "text": "通す"}, {"mark": "yes", "text": "通す"}]},
        {"name": "取り消しにくい操作", "cells": [{"mark": "partial", "text": "毎回聞く", "note": "覚えない"},
                                         {"mark": "yes", "text": "通す"}]},
        {"name": "本人だけの操作", "cells": [{"mark": "no", "text": "必ず断る"}, {"mark": "no", "text": "必ず断る"}]},
    ],
    "highlight": {"column": "危険を許す"},
}


def matrix_section(sid: str = "sec-modes", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "matrix",
            "claim": "「危険を許す」だけが、取り消しにくい操作も聞かずに進める", "certainty": "confirmed",
            "matrix": copy.deepcopy(_MATRIX), **extra}


_CHEVRON = {
    "steps": [
        {"name": "名前を待つ", "note": "似た聞き間違いも名前とみなす", "handsOver": "呼ばれた合図"},
        {"name": "質問を聞く", "note": "0.9秒の静けさで終わりとみなす", "handsOver": "録音"},
        {"name": "文字にする", "note": "外の窓口が文字に直す", "handsOver": "文字"},
        {"name": "答えを考える", "note": "頭脳が一文ずつ答えを作る", "handsOver": "答えの文"},
        {"name": "読み上げる", "note": "声が聞こえたら一時停止する"},
    ],
    "loop": "続きの声がない",
}


def chevron_section(sid: str = "sec-talk", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "chevron", "claim": "声の会話は5段で一周し、続きがなければ名前待ちに戻る",
            "certainty": "confirmed", "chevron": copy.deepcopy(_CHEVRON), **extra}


_TREE = {
    "root": "速く安全に出す",
    "branches": [
        {"name": "本体の中の境目", "leaves": ["13の機能が、同じ状態を触っている", "1つ足すと、25以上のファイルに及ぶ"], "key": "いちばん効く"},
        {"name": "頭脳との境目", "leaves": ["橋に型の検査がない"]},
        {"name": "端末との境目", "leaves": ["声の処理が、すべて端末側にある", "音声を常に流す道がない"]},
        {"name": "部品と守り", "leaves": ["新しい部品は、ほぼ要らない"]},
    ],
}


def tree_section(sid: str = "sec-borders", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "logic-tree", "claim": "まず本体の中に境目を引くのが、いちばん効く",
            "certainty": "inferred", "logic-tree": copy.deepcopy(_TREE), **extra}


_GRID = {
    "nodes": [
        {"id": "mic", "name": "マイク", "cell": [1, 1]}, {"id": "ear", "name": "耳", "cell": [2, 1], "tone": "primary"},
        {"id": "stt", "name": "文字起こし窓口", "cell": [3, 1]}, {"id": "cloud", "name": "外の文字起こし", "cell": [5, 1]},
        {"id": "brain", "name": "頭脳", "cell": [3, 2], "tone": "primary"}, {"id": "gate", "name": "門", "cell": [4, 2], "tone": "warning"},
        {"id": "tts", "name": "声づくり窓口", "cell": [3, 3]}, {"id": "mouth", "name": "読み上げ", "cell": [2, 3], "tone": "primary"},
        {"id": "speaker", "name": "スピーカー", "cell": [1, 3]},
    ],
    "edges": [
        {"from": "mic", "to": "ear"}, {"from": "ear", "to": "stt", "label": "録音"}, {"from": "stt", "to": "cloud"},
        {"from": "stt", "to": "brain", "label": "文字"}, {"from": "brain", "to": "gate", "label": "操作"},
        {"from": "brain", "to": "tts", "label": "答え"}, {"from": "tts", "to": "mouth"}, {"from": "mouth", "to": "speaker"},
        {"from": "mouth", "to": "ear", "kind": "back", "label": "声が割り込んだ"},
    ],
    "regions": [{"name": "手元の端末", "from": [1, 1], "to": [2, 3]}, {"name": "本体", "from": [3, 1], "to": [4, 3]},
                {"name": "外部", "from": [5, 1], "to": [5, 3]}],
}


def grid_section(sid: str = "sec-map", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "grid-diagram", "claim": "聞く・考える・話すが分かれ、操作の前には必ず門を通る",
            "certainty": "confirmed", "grid-diagram": copy.deepcopy(_GRID), **extra}


_BARS = {
    "unit": "秒", "compare": {"base": "0回", "main": "3回以上"},
    "items": [{"name": "0回", "value": 5}, {"name": "1回", "value": 14}, {"name": "2回", "value": 22}, {"name": "3回以上", "value": 40}],
}


def bars_section(sid: str = "sec-waits", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "bars", "claim": "道具を3回以上使う回答は、使わない回答の8倍かかる",
            "certainty": "confirmed", "bars": copy.deepcopy(_BARS), **extra}


_KPI = {"items": [
    {"name": "試験の合格率", "value": 94, "unit": "%", "target": 90, "better": "up"},
    {"name": "返事が始まるまで", "value": 5, "unit": "秒", "target": 4, "better": "down"},
    {"name": "作り直しの回数", "value": 4, "unit": "回", "previous": 12, "better": "down"},
]}


def kpi_section(sid: str = "sec-goals", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "kpi", "claim": "品質は目標に届いたが、返事の速さはあと1秒足りない",
            "certainty": "confirmed", "kpi": copy.deepcopy(_KPI), **extra}


_SLOPE = {
    "from": "改良の前", "to": "改良の後", "unit": "秒", "highlight": "遅い1割の回答",
    "items": [{"name": "遅い1割の回答", "from": 50, "to": 40}, {"name": "ふつうの回答", "from": 15, "to": 14},
              {"name": "最初の一語", "from": 6, "to": 5}],
}


def slope_section(sid: str = "sec-change", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "slope", "claim": "いちばん縮んだのは、遅い1割の待ち時間",
            "certainty": "confirmed", "slope": copy.deepcopy(_SLOPE), **extra}


_WATERFALL = {
    "unit": "分", "start": {"name": "いまの時間", "value": 50}, "end": {"name": "見込み", "value": 21},
    "steps": [{"name": "待ちをなくす", "delta": -8},
              {"name": "転記をやめる", "delta": -20, "reason": "同じ表を二つの部署が作っていたため"},
              {"name": "並べて進める", "delta": -5}, {"name": "確認を足す", "delta": 4}],
}


def waterfall_section(sid: str = "sec-savings", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "waterfall", "claim": "転記をやめるだけで、減る時間の大半を占める",
            "certainty": "inferred", "waterfall": copy.deepcopy(_WATERFALL), **extra}


_STAIRS = {
    "now": "型を決める",
    "steps": [{"name": "各自で書く", "toNext": "書き方の見本を1つ選ぶ"}, {"name": "型を決める", "toNext": "型から外れたら出せなくする"},
              {"name": "必ず型に通す", "toNext": "直しの回数を数え始める"}, {"name": "数で見直す"}],
}


def stairs_section(sid: str = "sec-steps", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "stairs", "claim": "次の一歩は、型から外れた文書を出せなくすること",
            "certainty": "inferred", "stairs": copy.deepcopy(_STAIRS), **extra}


_PYRAMID = {
    "axis": "上ほど先に決める",
    "tiers": [{"name": "だれに届けるか", "why": "相手が違えば、書くことが全部変わる"}, {"name": "何を約束するか", "why": "約束がないと、機能を選べない"},
              {"name": "どう見せるか", "why": "中身が決まるまで、試しても捨てる"}],
}


def pyramid_section(sid: str = "sec-order", **extra) -> dict:
    return {"kind": "figure", "id": sid, "form": "pyramid", "claim": "相手を決めるのが先で、見せ方は最後でよい",
            "certainty": "inferred", "pyramid": copy.deepcopy(_PYRAMID), **extra}
