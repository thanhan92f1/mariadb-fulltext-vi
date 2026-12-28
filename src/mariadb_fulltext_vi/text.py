"""Syllables, shingles and the index-ready representation of a document.

Vietnamese words are often several syllables long (``Hà Nội``, ``cơ sở dữ
liệu``) but MariaDB only indexes single tokens; it has no n-gram parser for
InnoDB. We therefore store an extra column of *syllable bigrams* joined by
``_`` (``ha_noi``). InnoDB treats ``_`` as a word character, so each bigram is
a single index token that can be required (``+ha_noi``) and gets its own IDF
weight in relevance ranking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .normalize import ToneStyle, canonical, folded

SHINGLE_JOINER = "_"

# A "segment" is a run of syllables not interrupted by punctuation; shingles
# never cross a comma or full stop. Digits count as syllables ("covid 19").
_SEGMENT_SPLIT_RE = re.compile(r"[^\w\s]|_", re.UNICODE)
_SYLLABLE_RE = re.compile(r"[^\W_]+", re.UNICODE)


def syllables(text: str) -> list[str]:
    """Split ``text`` into syllable tokens (letters/digits, no ``_``)."""
    return _SYLLABLE_RE.findall(text)


def segments(text: str) -> list[list[str]]:
    """Split ``text`` at punctuation and return the syllables of each part."""
    parts = (syllables(chunk) for chunk in _SEGMENT_SPLIT_RE.split(text))
    return [part for part in parts if part]


def shingles(text: str, size: int = 2) -> list[str]:
    """Return syllable n-grams of ``folded(text)`` joined with ``_``.

    >>> shingles("Thủ đô Hà Nội.")
    ['thu_do', 'do_ha', 'ha_noi']
    """
    if size < 2:
        raise ValueError("shingle size must be >= 2")
    result: list[str] = []
    for segment in segments(folded(text)):
        result.extend(
            SHINGLE_JOINER.join(segment[i : i + size]) for i in range(len(segment) - size + 1)
        )
    return result


@dataclass(frozen=True)
class IndexedText:
    """The three column values to store next to the original text."""

    norm: str
    """NFC, canonical tone placement, lower case: accent-sensitive search."""
    fold: str
    """Diacritics removed, ``đ`` → ``d``, lower case: accent-insensitive search."""
    shingles: str
    """Space-separated folded syllable bigrams: phrase-like matching."""


def prepare(text: str, style: ToneStyle = "new") -> IndexedText:
    """Compute the index columns for one document."""
    return IndexedText(
        norm=" ".join(syllables(canonical(text, style))),
        fold=" ".join(syllables(folded(text))),
        shingles=" ".join(shingles(text)),
    )
