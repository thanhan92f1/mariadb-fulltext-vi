"""SQL generation: schema, stopword table, server advice and search queries.

Every identifier is validated and back-quoted; every user-supplied search
term is returned as a bind parameter, never interpolated into SQL.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from .normalize import ToneStyle, canonical, folded, has_diacritics
from .stopwords import STOPWORD_SET, STOPWORDS
from .text import SHINGLE_JOINER, syllables

AccentMode = Literal["auto", "exact", "fold"]

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
# Characters with a meaning in MATCH ... AGAINST (... IN BOOLEAN MODE).
_BOOLEAN_OPERATORS_RE = re.compile(r"[+\-<>()~*\"@]")


def ident(name: str) -> str:
    """Validate a plain SQL identifier and return it back-quoted."""
    if not _IDENT_RE.match(name):
        raise ValueError(f"invalid SQL identifier: {name!r}")
    return f"`{name}`"


def _literal(value: str) -> str:
    """Quote a trusted constant (stopwords) as a SQL string literal."""
    return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


@dataclass(frozen=True)
class Columns:
    """Names of the source column and of the three derived columns."""

    source: str = "body"
    norm: str = "body_norm"
    fold: str = "body_fold"
    shingles: str = "body_shingles"


def stopword_table_sql(database: str, table: str = "vi_stopwords") -> str:
    """SQL creating and filling an InnoDB stopword table.

    InnoDB requires a table with exactly one ``VARCHAR`` column named
    ``value``. ``utf8mb4_bin`` keeps ``là`` and ``lá`` distinct.
    """
    qualified = f"{ident(database)}.{ident(table)}"
    rows = ",\n".join(f"  ({_literal(word)})" for word in STOPWORDS)
    return (
        f"CREATE TABLE IF NOT EXISTS {qualified} (\n"
        "  value VARCHAR(30) NOT NULL\n"
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;\n"
        f"DELETE FROM {qualified};\n"
        f"INSERT INTO {qualified} (value) VALUES\n{rows};\n"
    )


def server_stopword_sql(database: str, table: str = "vi_stopwords") -> str:
    """Make the table the server-wide default for *new* full-text indexes."""
    ident(database)
    ident(table)
    return f"SET GLOBAL innodb_ft_server_stopword_table = '{database}/{table}';\n"


def schema_sql(
    table: str,
    columns: Columns = Columns(),
    stopword_table: str | None = None,
) -> str:
    """DDL for derived columns plus their FULLTEXT indexes.

    Stopwords are applied only to the accent-sensitive ``norm`` index, and
    only when ``stopword_table`` is given (otherwise InnoDB would fall back to
    its built-in *English* list, which removes Vietnamese words such as
    ``in``). In the
    folded index ``la`` could be ``là`` (stopword) or ``lá`` (leaf), so it is
    built with stopwords disabled. The stopword setting is captured when an
    index is created, so the session variables are set around each statement.

    ``stopword_table`` uses InnoDB's ``db_name/table_name`` form.
    """
    t = ident(table)
    c = columns
    norm_stopwords = (
        f"SET SESSION innodb_ft_enable_stopword = ON;\n"
        f"SET SESSION innodb_ft_user_stopword_table = '{_check_stopword_ref(stopword_table)}';\n"
        if stopword_table
        else "SET SESSION innodb_ft_enable_stopword = OFF;\n"
    )
    return (
        f"ALTER TABLE {t}\n"
        f"  ADD COLUMN {ident(c.norm)} MEDIUMTEXT COLLATE utf8mb4_bin NOT NULL DEFAULT '',\n"
        f"  ADD COLUMN {ident(c.fold)} MEDIUMTEXT COLLATE utf8mb4_bin NOT NULL DEFAULT '',\n"
        f"  ADD COLUMN {ident(c.shingles)} MEDIUMTEXT COLLATE utf8mb4_bin NOT NULL DEFAULT '';\n"
        f"{norm_stopwords}"
        f"CREATE FULLTEXT INDEX {ident('ft_' + c.norm)} ON {t} ({ident(c.norm)});\n"
        "SET SESSION innodb_ft_enable_stopword = OFF;\n"
        f"CREATE FULLTEXT INDEX {ident('ft_' + c.fold)} ON {t} ({ident(c.fold)});\n"
        f"CREATE FULLTEXT INDEX {ident('ft_' + c.shingles)} ON {t} ({ident(c.shingles)});\n"
        "SET SESSION innodb_ft_enable_stopword = DEFAULT;\n"
        "SET SESSION innodb_ft_user_stopword_table = DEFAULT;\n"
    )


def _check_stopword_ref(ref: str | None) -> str:
    if ref is None or ref.count("/") != 1:
        raise ValueError("stopword table must be given as 'db_name/table_name'")
    database, table = ref.split("/")
    ident(database)
    ident(table)
    return ref


SERVER_ADVICE = """\
# my.cnf / server.cnf snippet for Vietnamese full-text search (InnoDB).
[mariadb]
# Most Vietnamese syllables are short: "hà", "đi", "ăn", "ở", "ý".
# The InnoDB default (3) silently drops every 1-2 letter syllable from the
# index, so "Hà Nội" would only be findable via "nội". Requires a restart and
# a rebuild of existing FULLTEXT indexes (OPTIMIZE TABLE or drop/create).
innodb_ft_min_token_size = 1
# ft_min_word_len is the MyISAM/Aria equivalent; set it too if you use them.
ft_min_word_len = 1
# Optional: server-wide default stopword table (db_name/table_name). Without
# it InnoDB uses its built-in *English* list, which contains "a" and "i".
# innodb_ft_server_stopword_table = search/vi_stopwords
"""


@dataclass(frozen=True)
class SearchQuery:
    """A parsed user query, ready to be rendered to MATCH ... AGAINST."""

    terms: tuple[str, ...]
    """Normalised syllables (canonical or folded depending on ``accent``)."""
    accent: Literal["exact", "fold"]
    phrase: bool = True
    shingles: tuple[str, ...] = field(default=())

    @property
    def boolean_terms(self) -> str:
        """``+term`` for each syllable: all of them must be present."""
        return " ".join(f"+{term}" for term in self.terms)

    @property
    def boolean_shingles(self) -> str:
        return " ".join(f"+{shingle}" for shingle in self.shingles)

    def to_sql(
        self, table: str, columns: Columns = Columns(), select: str = "*", limit: int = 20
    ) -> tuple[str, list[str]]:
        """Return ``(sql, params)`` for a ranked search; params bind with ``%s``."""
        if not self.terms:
            raise ValueError("empty query")
        if limit < 1:
            raise ValueError("limit must be positive")
        column = ident(columns.norm if self.accent == "exact" else columns.fold)
        shingle_col = ident(columns.shingles)
        match_terms = f"MATCH({column}) AGAINST(%s IN BOOLEAN MODE)"
        match_shingles = f"MATCH({shingle_col}) AGAINST(%s IN BOOLEAN MODE)"
        if self.shingles:
            score = f"{match_terms} + 2 * {match_shingles}"
            where = f"{match_terms} AND {match_shingles}" if self.phrase else match_terms
            params = [self.boolean_terms, self.boolean_shingles, self.boolean_terms]
            if self.phrase:
                params.append(self.boolean_shingles)
        else:
            score, where = match_terms, match_terms
            params = [self.boolean_terms, self.boolean_terms]
        sql = (
            f"SELECT {select}, {score} AS score FROM {ident(table)} "
            f"WHERE {where} ORDER BY score DESC LIMIT {int(limit)}"
        )
        return sql, params


def build_query(
    user_input: str,
    accent: AccentMode = "auto",
    phrase: bool = True,
    drop_stopwords: bool = True,
    style: ToneStyle = "new",
) -> SearchQuery:
    """Turn free text typed by a user into a :class:`SearchQuery`.

    * ``accent="auto"``: accent-sensitive if the user typed any diacritic,
      otherwise accent-insensitive ("ha noi" finds "Hà Nội").
    * ``phrase=True``: adjacent syllables must also be adjacent in the
      document (via the shingle column), like a quoted phrase.
    * Boolean-mode operators typed by the user are removed, never interpreted.
    """
    cleaned = _BOOLEAN_OPERATORS_RE.sub(" ", user_input)
    auto_mode: Literal["exact", "fold"] = "exact" if has_diacritics(cleaned) else "fold"
    mode = auto_mode if accent == "auto" else accent
    all_terms = syllables(canonical(cleaned, style) if mode == "exact" else folded(cleaned))
    terms = all_terms
    if drop_stopwords and mode == "exact":
        kept = [t for t in all_terms if t not in STOPWORD_SET]
        terms = kept or all_terms
    folded_terms = syllables(folded(cleaned))
    bigrams = tuple(
        SHINGLE_JOINER.join(folded_terms[i : i + 2]) for i in range(len(folded_terms) - 1)
    )
    return SearchQuery(terms=tuple(terms), accent=mode, phrase=phrase, shingles=bigrams)
