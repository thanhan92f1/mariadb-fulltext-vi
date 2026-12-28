"""End-to-end search tests against a real MariaDB server.

The server must run with ``--innodb-ft-min-token-size=1`` (see README).
Set MARIADB_HOST (and optionally MARIADB_PORT/USER/PASSWORD) to enable.
"""

from __future__ import annotations

import os
import unicodedata
from collections.abc import Iterator
from typing import Any

import pytest

from mariadb_fulltext_vi import build_query, prepare, schema_sql, stopword_table_sql

pymysql = pytest.importorskip("pymysql")

pytestmark = pytest.mark.integration

DB = "ftvi_test"

CORPUS: dict[int, str] = {
    1: "Thủ đô Hà Nội có nhiều hồ đẹp.",
    2: "Đà Nẵng là thành phố biển miền Trung.",
    3: "Hà Nam là một tỉnh ở đồng bằng sông Hồng.",
    4: "Hòa Bình có thủy điện lớn.",  # old tone style on purpose
    5: "Nội dung bài viết nói về Hà Giang.",
    6: "Sức khỏe là vàng.",
    7: "Cô giáo dạy tiếng Việt.",
    8: "In ấn tài liệu nhanh.",
    9: "Lá cây màu xanh.",
    10: unicodedata.normalize("NFD", "Huế mộng mơ."),  # decomposed input
}


def _connect(database: str | None = None) -> Any:
    host = os.environ.get("MARIADB_HOST")
    if not host:
        pytest.skip("MARIADB_HOST not set")
    return pymysql.connect(
        host=host,
        port=int(os.environ.get("MARIADB_PORT", "3306")),
        user=os.environ.get("MARIADB_USER", "root"),
        password=os.environ.get("MARIADB_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
        autocommit=True,
    )


def _run_script(cur: Any, script: str) -> None:
    for statement in script.split(";\n"):
        if statement.strip():
            cur.execute(statement)


@pytest.fixture(scope="module")
def conn() -> Iterator[Any]:
    admin = _connect()
    with admin.cursor() as cur:
        cur.execute("SELECT @@innodb_ft_min_token_size")
        if cur.fetchone()[0] > 1:
            pytest.fail("start MariaDB with --innodb-ft-min-token-size=1")
        cur.execute(f"DROP DATABASE IF EXISTS {DB}")
        cur.execute(f"CREATE DATABASE {DB} CHARACTER SET utf8mb4")
    admin.close()
    connection = _connect(DB)
    with connection.cursor() as cur:
        _run_script(cur, stopword_table_sql(DB))
        cur.execute(
            "CREATE TABLE docs (id INT PRIMARY KEY, body TEXT NOT NULL) "
            "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )
        _run_script(cur, schema_sql("docs", stopword_table=f"{DB}/vi_stopwords"))
        for doc_id, body in CORPUS.items():
            row = prepare(body)
            cur.execute(
                "INSERT INTO docs (id, body, body_norm, body_fold, body_shingles) "
                "VALUES (%s, %s, %s, %s, %s)",
                (doc_id, body, row.norm, row.fold, row.shingles),
            )
    yield connection
    connection.close()


def search(conn: Any, text: str, **kwargs: Any) -> set[int]:
    sql, params = build_query(text, **kwargs).to_sql("docs", select="id")
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return {row[0] for row in cur.fetchall()}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("ha noi", {1}),
        ("Hà Nội", {1}),
        ("HA NOI", {1}),
        ("da nang", {2}),
        ("Đà Nẵng", {2}),
        ("hoà bình", {4}),  # new style query, old style document
        ("hòa bình", {4}),
        ("thuỷ điện", {4}),
        ("sức khoẻ", {6}),
        ("suc khoe", {6}),
        ("hue", {10}),  # document was stored as NFD
        ("Huế", {10}),
    ],
)
def test_with_and_without_diacritics(conn: Any, query: str, expected: set[int]) -> None:
    assert search(conn, query) == expected


def test_phrase_requires_adjacent_syllables(conn: Any) -> None:
    # Document 5 has both "nội" and "hà" but not the word "Hà Nội".
    assert search(conn, "ha noi", phrase=False) == {1, 5}
    assert search(conn, "ha noi") == {1}


def test_short_syllables_are_indexed(conn: Any) -> None:
    assert search(conn, "hồ") == {1}
    assert search(conn, "ở") == {3}


def test_english_builtin_stopwords_are_not_used(conn: Any) -> None:
    assert search(conn, "in ấn") == {8}
    assert search(conn, "in an") == {8}


def test_accent_sensitive_search_separates_homographs(conn: Any) -> None:
    assert search(conn, "lá") == {9}
    assert search(conn, "cô giáo") == {7}
    # Without diacritics "co" is ambiguous: cô / có. Both documents match.
    assert search(conn, "co") == {1, 4, 7}


def test_stopwords_removed_from_accent_sensitive_index(conn: Any) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM docs WHERE MATCH(body_norm) AGAINST('+là' IN BOOLEAN MODE)"
        )
        assert cur.fetchone()[0] == 0
        cur.execute(
            "SELECT COUNT(*) FROM docs WHERE MATCH(body_fold) AGAINST('+la' IN BOOLEAN MODE)"
        )
        assert cur.fetchone()[0] == 4  # là x3 (docs 2, 3, 6) + lá (doc 9)


def test_ranking_prefers_phrase(conn: Any) -> None:
    sql, params = build_query("ha noi", phrase=False).to_sql("docs", select="id")
    with conn.cursor() as cur:
        cur.execute(sql, params)
        ranked = [row[0] for row in cur.fetchall()]
    assert ranked[0] == 1
