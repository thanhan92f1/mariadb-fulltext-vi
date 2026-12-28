"""A small, curated Vietnamese stopword list.

The list was written by hand for this project (MIT licensed, see
``STOPWORDS.md``). It contains only *single syllables*, because MariaDB's
InnoDB full-text parser splits on whitespace and punctuation, so every index
token is one syllable. It is deliberately conservative: only function words
(conjunctions, prepositions, particles, aspect markers, classifiers and a few
very frequent verbs) whose removal rarely changes what a user is looking for.

Pronouns, numerals and negation (``không``) are *not* included: they are
meaningful in queries such as "tôi không nhận được mã".
"""

from __future__ import annotations

from .normalize import canonical

_GROUPS: dict[str, tuple[str, ...]] = {
    "conjunctions": (
        "và",
        "với",
        "hay",
        "hoặc",
        "nhưng",
        "mà",
        "thì",
        "nên",
        "vì",
        "nếu",
        "tuy",
        "song",
        "còn",
        "lẫn",
    ),
    "prepositions": (
        "của",
        "cho",
        "trong",
        "tại",
        "từ",
        "đến",
        "tới",
        "về",
        "theo",
        "bởi",
        "do",
        "qua",
    ),
    "aspect_and_modality": (
        "đã",
        "đang",
        "sẽ",
        "vừa",
        "từng",
        "cũng",
        "đều",
        "vẫn",
        "càng",
        "rất",
        "quá",
        "lắm",
        "hơn",
        "nhất",
    ),
    "particles": (
        "à",
        "ạ",
        "ư",
        "nhé",
        "nhỉ",
        "chứ",
        "đấy",
        "đây",
        "kia",
        "ấy",
        "này",
        "nọ",
        "đó",
        "thế",
        "vậy",
        "rồi",
        "luôn",
    ),
    "classifiers_and_quantifiers": (
        "các",
        "những",
        "mọi",
        "mỗi",
        "từng",
        "cái",
        "chiếc",
        "sự",
        "việc",
        "một",
        "vài",
    ),
    "frequent_verbs": ("là", "được", "bị", "có", "để"),
}


def _build() -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for words in _GROUPS.values():
        for word in words:
            seen.setdefault(canonical(word), None)
    return tuple(seen)


STOPWORDS: tuple[str, ...] = _build()
"""Canonical (NFC, new tone style, lower case) stopwords, in list order."""

STOPWORD_SET: frozenset[str] = frozenset(STOPWORDS)


def is_stopword(syllable: str) -> bool:
    """True if ``syllable`` (any normalisation) is in the curated list."""
    return canonical(syllable) in STOPWORD_SET
