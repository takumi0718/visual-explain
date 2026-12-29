"""Reads the fields every figure shares and reports what to change, under one path."""
from __future__ import annotations

from decimal import Decimal

from ..diagnostics import FIGURE_CONTRACT_VIOLATION, DiagnosticCollector
from ..numeric import is_numeric, to_decimal

CERTAINTIES = ("confirmed", "inferred", "unverified")
MAX_CLAIM = 40
MAX_NAME = 12
MAX_NOTE = 30
MAX_AXIS = 8
MAX_SOURCE = 24
MAX_UNIT = 6
SHORTEN = "短くする、details へ移す、図を分ける のどれかで直してください"
_SENTENCE_END = "。！？!?"


class Reader:
    """Reads one section and reports every violation under its path."""

    def __init__(self, path: str, col: DiagnosticCollector) -> None:
        self.path = path
        self.col = col

    def fail(self, message: str) -> None:
        self.col.add(FIGURE_CONTRACT_VIOLATION, message, self.path)

    def keys(self, raw: dict, allowed: set[str], where: str) -> None:
        for key in raw:
            if key not in allowed:
                self.fail(f"{where} に不正なフィールド '{key}'")

    def text(self, raw: dict, key: str, where: str, limit: int | None = None, *, required: bool = True,
             quoted: bool = False) -> str:
        value = raw.get(key)
        name = f"{where} {key}".strip()
        if value is None and not required:
            return ""
        if not isinstance(value, str) or not value.strip():
            self.fail(f"{name} は空にできません")
            return ""
        value = value.strip()
        if limit is not None and len(value) > limit:
            name = f"{name} の「{value}」" if quoted else name
            self.fail(f"{name} は{limit}字以内です（{len(value)}字）。{SHORTEN}")
        return value

    def sentence(self, raw: dict, key: str, where: str) -> str:
        value = self.text(raw, key, where, MAX_NOTE)
        if any(ch in _SENTENCE_END for ch in value[:-1]):
            self.fail(f"{where} {key} は1文で書いてください"
                      f"（途中の「。」をやめて「、」でつなぐか、後ろの文を details へ移す）: 「{value}」")
        return value

    def short_sentence(self, raw: dict, key: str, where: str, limit: int) -> str:
        """Words that stand outside the picture, so there is no figure to split and no details to move them to."""
        value = self.text(raw, key, where)
        if len(value) > limit:
            self.fail(f"{where} {key} は{limit}字以内です（{len(value)}字）。短くしてください")
        if any(ch in _SENTENCE_END for ch in value[:-1]):
            self.fail(f"{where} {key} は1文で書いてください（途中の「。」をやめて「、」でつないでください）: 「{value}」")
        return value

    def certainty(self, raw: dict, where: str = "") -> str:
        value = raw.get("certainty")
        if value not in CERTAINTIES:
            self.fail(f"{where} certainty は confirmed / inferred / unverified のどれかが必要です".strip())
            return ""
        return value

    def objects(self, raw: object, where: str) -> list[dict]:
        if not isinstance(raw, list):
            self.fail(f"{where} は配列である必要があります")
            return []
        if any(not isinstance(item, dict) for item in raw):
            self.fail(f"{where} の各要素はオブジェクトである必要があります")
            return []
        return raw

    def names(self, raw: list, kind: str, key: str) -> list[str]:
        """Names that tell the parts of one figure apart, so none may appear twice."""
        names: list[str] = []
        for value in raw:
            name = self.text({key: value}, key, "", MAX_NAME, quoted=True)
            if name and name in names:
                self.fail(f"{kind} '{name}' が重複しています")
            names.append(name)
        return names

    def number(self, raw: object, where: str, low: int = 0) -> Decimal | None:
        if not is_numeric(raw) or not to_decimal(raw).is_finite() or to_decimal(raw) < low:
            self.fail(f"{where} は{low}以上の数値である必要があります")
            return None
        return to_decimal(raw)
