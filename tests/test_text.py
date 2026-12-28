from mariadb_fulltext_vi import STOPWORDS, is_stopword, prepare, shingles, syllables
from mariadb_fulltext_vi.normalize import canonical
from mariadb_fulltext_vi.text import segments


def test_syllables_split_on_punctuation_and_underscore() -> None:
    assert syllables("Hà Nội, 2026_v1") == ["Hà", "Nội", "2026", "v1"]


def test_segments_break_at_punctuation() -> None:
    assert segments("a b. c d") == [["a", "b"], ["c", "d"]]


def test_shingles_do_not_cross_punctuation() -> None:
    assert shingles("Thủ đô Hà Nội. Đà Nẵng") == ["thu_do", "do_ha", "ha_noi", "da_nang"]
    assert shingles("một") == []


def test_trigram_shingles() -> None:
    assert shingles("cơ sở dữ liệu", size=3) == ["co_so_du", "so_du_lieu"]


def test_prepare_columns() -> None:
    row = prepare("Hòa Bình \u2013 Hà Nội")
    assert row.norm == "hoà bình hà nội"
    assert row.fold == "hoa binh ha noi"
    assert row.shingles == "hoa_binh ha_noi"


def test_stopwords_are_canonical_single_syllables() -> None:
    assert len(STOPWORDS) == len(set(STOPWORDS)) > 50
    for word in STOPWORDS:
        assert word == canonical(word)
        assert syllables(word) == [word]


def test_stopword_lookup_any_form() -> None:
    assert is_stopword("Và")
    assert is_stopword("của")
    assert not is_stopword("không")
    assert not is_stopword("lá")
