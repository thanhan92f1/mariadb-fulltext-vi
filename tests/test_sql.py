import pytest

from mariadb_fulltext_vi import (
    Columns,
    build_query,
    schema_sql,
    server_stopword_sql,
    stopword_table_sql,
)
from mariadb_fulltext_vi.sql import ident


def test_ident_rejects_injection() -> None:
    assert ident("docs") == "`docs`"
    for bad in ["a`b", "x; DROP TABLE y", "", "1abc", "a" * 65]:
        with pytest.raises(ValueError):
            ident(bad)


def test_stopword_table_sql() -> None:
    sql = stopword_table_sql("search")
    assert "CREATE TABLE IF NOT EXISTS `search`.`vi_stopwords`" in sql
    assert "value VARCHAR(30)" in sql
    assert "('và')" in sql
    assert "utf8mb4_bin" in sql
    assert server_stopword_sql("search") == (
        "SET GLOBAL innodb_ft_server_stopword_table = 'search/vi_stopwords';\n"
    )


def test_schema_sql_disables_stopwords_for_folded_index() -> None:
    sql = schema_sql("docs", stopword_table="search/vi_stopwords")
    norm_at = sql.index("CREATE FULLTEXT INDEX `ft_body_norm`")
    off_at = sql.index("innodb_ft_enable_stopword = OFF")
    fold_at = sql.index("CREATE FULLTEXT INDEX `ft_body_fold`")
    assert sql.index("innodb_ft_user_stopword_table = 'search/vi_stopwords'") < norm_at
    assert norm_at < off_at < fold_at


def test_schema_sql_without_stopword_table_never_uses_builtin_list() -> None:
    sql = schema_sql("docs")
    assert sql.index("innodb_ft_enable_stopword = OFF") < sql.index("ft_body_norm")


def test_schema_sql_rejects_bad_stopword_ref() -> None:
    with pytest.raises(ValueError):
        schema_sql("docs", stopword_table="no_slash")


def test_auto_accent_detection() -> None:
    assert build_query("ha noi").accent == "fold"
    assert build_query("Hà Nội").accent == "exact"


def test_query_terms_and_shingles() -> None:
    q = build_query("Hòa Bình và Hà Nội")
    assert q.terms == ("hoà", "bình", "hà", "nội")  # "và" is a stopword
    assert q.shingles == ("hoa_binh", "binh_va", "va_ha", "ha_noi")
    assert q.boolean_terms == "+hoà +bình +hà +nội"


def test_boolean_operators_are_stripped() -> None:
    q = build_query('+ha -noi "abc" (x*) ~y <z> @3')
    assert all(ch not in '+-"()*~<>@' for term in q.terms for ch in term)
    assert q.terms == ("ha", "noi", "abc", "x", "y", "z", "3")


def test_to_sql_binds_parameters() -> None:
    q = build_query("ha noi")
    sql, params = q.to_sql("docs", Columns(), select="id", limit=5)
    assert "MATCH(`body_fold`) AGAINST(%s IN BOOLEAN MODE)" in sql
    assert "MATCH(`body_shingles`) AGAINST(%s IN BOOLEAN MODE)" in sql
    assert sql.endswith("LIMIT 5")
    assert params == ["+ha +noi", "+ha_noi", "+ha +noi", "+ha_noi"]
    assert sql.count("%s") == len(params)


def test_to_sql_single_term_and_any_order() -> None:
    sql, params = build_query("Huế").to_sql("docs")
    assert "body_norm" in sql and "body_shingles" not in sql
    assert params == ["+huế", "+huế"]
    sql, params = build_query("ha noi", phrase=False).to_sql("docs")
    assert sql.count("%s") == len(params) == 3


def test_to_sql_rejects_empty_and_bad_limit() -> None:
    with pytest.raises(ValueError):
        build_query("+-*").to_sql("docs")
    with pytest.raises(ValueError):
        build_query("ha").to_sql("docs", limit=0)
