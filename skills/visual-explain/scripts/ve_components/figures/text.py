"""Text width estimates and line breaking for figure labels.

Widths are estimated on the safe side in integer hundredths of an em, so the
same text always yields the same integer pixels. Lines break only between two
characters where at least one is full-width, or after a space, a hyphen or a
slash; a Latin word is never split.
"""
from __future__ import annotations

import unicodedata

_NARROW = frozenset(" iIl.,:;'|!")
_WIDE_LATIN = frozenset("WMmw@%")
_NO_LINE_START = frozenset("、。，．」』）】〕！？：；ー々・…ぁぃぅぇぉっゃゅょァィゥェォッャュョ)],.!?:;%％")
_NO_LINE_END = frozenset("「『（【〔([")
_CLAUSE_END = frozenset("、。，．")
_BREAK_AFTER = frozenset(" 　-/")


def _is_full_width(ch: str) -> bool:
    return not ch.isascii()


def _em_hundredths(ch: str) -> int:
    if _is_full_width(ch):
        return 100
    if ch in _NARROW:
        return 35
    if ch in _WIDE_LATIN:
        return 95
    return 75 if ch.isupper() else 62


def text_width(text: str, font: int, *, bold: bool = False) -> int:
    """Estimated width in px, rounded up."""
    total = sum(_em_hundredths(ch) for ch in text) * font * (105 if bold else 100)
    return -(-total // 10000)


def _script(ch: str) -> str:
    if ch.isascii():
        return "latin"
    name = unicodedata.name(ch, "")
    for script in ("HIRAGANA", "KATAKANA", "CJK"):
        if name.startswith(script):
            return script
    return "other"


def _can_break(before: str, after: str) -> bool:
    if after in _NO_LINE_START or before in _NO_LINE_END or after in " 　":
        return False
    if before in _BREAK_AFTER:
        return True
    if before.isdigit() and _is_full_width(after):
        return False                                    # a number stays with its unit
    return _is_full_width(before) or _is_full_width(after)


def _splits_a_word(before: str, after: str) -> bool:
    """True when the break falls inside a run of one script or before okurigana."""
    if before in _BREAK_AFTER or before in _NO_LINE_START and _script(before) == "other":
        return False
    return _script(before) == _script(after) or _script(after) == "HIRAGANA"


def wrap_text(text: str, max_width: int, font: int, *, max_lines: int, bold: bool = False) -> tuple[str, ...] | None:
    """Break into as few lines as fit, preferring word boundaries, then the place after a comma, then even widths.

    Returns None when the text needs more than ``max_lines`` or holds an
    unbreakable run wider than ``max_width``.
    """
    text = text.strip()
    breaks = [i for i in range(1, len(text)) if _can_break(text[i - 1], text[i])]

    def lines_of(count: int, start: int) -> list[tuple[tuple[int, int, int], tuple[str, ...]]]:
        if count == 1:
            line = text[start:]
            width = text_width(line, font, bold=bold)
            return [((0, 0, width), (line,))] if width <= max_width else []
        found = []
        for at in breaks:
            if at <= start:
                continue
            line = text[start:at].rstrip(" 　")
            width = text_width(line, font, bold=bold)
            if width > max_width:
                break
            cost = 1 if _splits_a_word(text[at - 1], text[at]) else 0
            mid_clause = 0 if text[at - 1] in _CLAUSE_END else 1
            found.extend(((cost + rest_cost, mid_clause + rest_mid, max(width, rest_width)), (line,) + rest)
                         for (rest_cost, rest_mid, rest_width), rest in lines_of(count - 1, at))
        return found

    for count in range(1, max_lines + 1):
        options = lines_of(count, 0)
        if options:
            return min(options, key=lambda option: option[0])[1]
    return None
