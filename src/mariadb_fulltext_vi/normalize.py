"""Unicode normalisation for Vietnamese text.

Vietnamese letters can be typed in several byte-different but visually
identical ways:

* precomposed (NFC) vs decomposed (NFD, common on macOS input methods);
* "old" vs "new" tone-mark placement (``hòa`` vs ``hoà``, ``thủy`` vs ``thuỷ``).

A full-text index sees bytes, so all of these must be mapped to one canonical
form before indexing *and* before querying.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

ToneStyle = Literal["new", "old"]

# Combining tone marks (thanh điệu): huyền, sắc, hỏi, ngã, nặng.
TONE_MARKS = frozenset("\u0300\u0301\u0309\u0303\u0323")
# Vowel-quality marks: breve (ă), circumflex (â ê ô), horn (ơ ư).
QUALITY_MARKS = frozenset("\u0306\u0302\u031b")
VOWELS = frozenset("aeiouy")

_SYLLABLE_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def nfc(text: str) -> str:
    """Return ``text`` in Unicode Normalization Form C."""
    return unicodedata.normalize("NFC", text)


def fold_diacritics(text: str) -> str:
    """Remove every Vietnamese diacritic, mapping ``đ``/``Đ`` to ``d``/``D``.

    ``"Đà Nẵng"`` becomes ``"Da Nang"``. Case is preserved.
    """
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return unicodedata.normalize("NFC", stripped.replace("đ", "d").replace("Đ", "D"))


def _split_letters(syllable: str) -> tuple[list[tuple[str, str]], str | None]:
    """Split an NFD syllable into (base letter, quality marks) and its tone mark."""
    letters: list[tuple[str, str]] = []
    tone: str | None = None
    for ch in syllable:
        if ch in TONE_MARKS:
            tone = ch
        elif unicodedata.combining(ch) and letters:
            base, marks = letters[-1]
            letters[-1] = (base, marks + ch)
        else:
            letters.append((ch, ""))
    return letters, tone


def _nucleus(letters: list[tuple[str, str]]) -> tuple[int, int]:
    """Return [start, end) indexes of the vowel nucleus of a syllable."""
    lowered = [base.lower() for base, _ in letters]
    start = next((i for i, ch in enumerate(lowered) if ch in VOWELS), -1)
    if start < 0:
        return 0, 0
    end = start
    while end < len(lowered) and lowered[end] in VOWELS:
        end += 1
    onset = "".join(lowered[:start])
    has_glide = end - start > 1
    # "qu" and "gi": the u / i belongs to the onset, not to the nucleus.
    if has_glide and (
        (onset == "q" and lowered[start] == "u") or (onset == "g" and lowered[start] == "i")
    ):
        start += 1
    return start, end


def _tone_position(letters: list[tuple[str, str]], start: int, end: int, style: ToneStyle) -> int:
    nucleus = letters[start:end]
    has_coda = end < len(letters)
    # 1. A vowel carrying a quality mark always takes the tone (ơ wins in "ươ").
    marked = [i for i, (_, marks) in enumerate(nucleus) if marks]
    if marked:
        return start + marked[-1]
    if len(nucleus) == 1:
        return start
    if len(nucleus) >= 3:
        return start + 1
    # Two plain vowels.
    if has_coda:
        return start + 1
    pair = "".join(base.lower() for base, _ in nucleus)
    if style == "new" and pair in {"oa", "oe", "uy"}:
        return start + 1
    return start


def place_tone(syllable: str, style: ToneStyle = "new") -> str:
    """Move the tone mark of a single syllable to its canonical vowel.

    ``style="new"`` (kiểu mới) gives ``hoà``, ``khoẻ``, ``thuỷ``;
    ``style="old"`` (kiểu cũ) gives ``hòa``, ``khỏe``, ``thủy``.
    Both styles agree on every other syllable (``toán``, ``người``, ``quả``).
    """
    letters, tone = _split_letters(unicodedata.normalize("NFD", syllable))
    if tone is None:
        return nfc(syllable)
    start, end = _nucleus(letters)
    if start == end:
        return nfc(syllable)
    target = _tone_position(letters, start, end, style)
    parts = [
        base + marks + (tone if i == target else "") for i, (base, marks) in enumerate(letters)
    ]
    return nfc("".join(parts))


def normalize_tones(text: str, style: ToneStyle = "new") -> str:
    """Apply :func:`place_tone` to every syllable in ``text``."""
    return _SYLLABLE_RE.sub(lambda m: place_tone(m.group(0), style), nfc(text))


def canonical(text: str, style: ToneStyle = "new") -> str:
    """NFC + canonical tone placement + lower case: the form to index."""
    return normalize_tones(text, style).lower()


def folded(text: str) -> str:
    """Lower-case, diacritic-free form: the accent-insensitive form to index."""
    return fold_diacritics(nfc(text)).lower()


def has_diacritics(text: str) -> bool:
    """True if ``text`` contains any Vietnamese diacritic or ``đ``."""
    return folded(text) != nfc(text).lower()
