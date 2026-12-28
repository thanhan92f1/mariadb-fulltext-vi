import json

import pytest

from mariadb_fulltext_vi.cli import run


def test_tones(capsys: pytest.CaptureFixture[str]) -> None:
    run(["tones", "hòa thủy"])
    assert capsys.readouterr().out == "hoà thuỷ\n"
    run(["tones", "--style", "old", "hoà"])
    assert capsys.readouterr().out == "hòa\n"


def test_fold_and_shingles(capsys: pytest.CaptureFixture[str]) -> None:
    run(["fold", "Đà Nẵng"])
    run(["shingles", "Đà Nẵng"])
    assert capsys.readouterr().out == "Da Nang\nda_nang\n"


def test_prepare_json(capsys: pytest.CaptureFixture[str]) -> None:
    run(["prepare", "Hà Nội"])
    row = json.loads(capsys.readouterr().out)
    assert row == {"norm": "hà nội", "fold": "ha noi", "shingles": "ha_noi"}


def test_sql_commands(capsys: pytest.CaptureFixture[str]) -> None:
    run(["stopwords-sql", "--database", "search", "--server-default"])
    run(["schema-sql", "--table", "docs", "--column", "content"])
    run(["advice"])
    out = capsys.readouterr().out
    assert "innodb_ft_server_stopword_table = 'search/vi_stopwords'" in out
    assert "`content_fold`" in out
    assert "innodb_ft_min_token_size = 1" in out


def test_query(capsys: pytest.CaptureFixture[str]) -> None:
    run(["query", "--table", "docs", "ha noi"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["params"][0] == "+ha +noi"
