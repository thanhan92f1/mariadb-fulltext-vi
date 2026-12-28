"""Vietnamese full-text search helpers for MariaDB (InnoDB FULLTEXT)."""

from .normalize import (
    canonical,
    fold_diacritics,
    folded,
    has_diacritics,
    nfc,
    normalize_tones,
    place_tone,
)
from .sql import (
    SERVER_ADVICE,
    Columns,
    SearchQuery,
    build_query,
    schema_sql,
    server_stopword_sql,
    stopword_table_sql,
)
from .stopwords import STOPWORDS, is_stopword
from .text import IndexedText, prepare, shingles, syllables

__version__ = "0.1.0"

__all__ = [
    "SERVER_ADVICE",
    "STOPWORDS",
    "Columns",
    "IndexedText",
    "SearchQuery",
    "build_query",
    "canonical",
    "fold_diacritics",
    "folded",
    "has_diacritics",
    "is_stopword",
    "nfc",
    "normalize_tones",
    "place_tone",
    "prepare",
    "schema_sql",
    "server_stopword_sql",
    "shingles",
    "stopword_table_sql",
    "syllables",
]
