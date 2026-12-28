import unicodedata

import pytest

from mariadb_fulltext_vi import canonical, fold_diacritics, folded, has_diacritics, nfc, place_tone
from mariadb_fulltext_vi.normalize import normalize_tones


def test_nfc_composes_decomposed_input() -> None:
    decomposed = unicodedata.normalize("NFD", "Tiếng Việt")
    assert decomposed != "Tiếng Việt"
    assert nfc(decomposed) == "Tiếng Việt"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Đà Nẵng", "Da Nang"),
        ("đường Nguyễn Trãi", "duong Nguyen Trai"),
        ("Thừa Thiên Huế", "Thua Thien Hue"),
        ("ăn ở", "an o"),
        ("plain ascii 123", "plain ascii 123"),
    ],
)
def test_fold_diacritics(text: str, expected: str) -> None:
    assert fold_diacritics(text) == expected
    assert fold_diacritics(unicodedata.normalize("NFD", text)) == expected


@pytest.mark.parametrize(
    ("old", "new"),
    [("hòa", "hoà"), ("khỏe", "khoẻ"), ("thủy", "thuỷ"), ("lòe", "loè"), ("Hòa", "Hoà")],
)
def test_old_and_new_tone_styles(old: str, new: str) -> None:
    assert place_tone(old, "new") == new
    assert place_tone(new, "old") == old
    assert place_tone(old, "old") == old
    assert place_tone(new, "new") == new


@pytest.mark.parametrize(
    "word",
    [
        "toán",
        "hoàng",
        "huýt",
        "người",
        "giường",
        "quả",
        "quý",
        "gì",
        "giá",
        "mùa",
        "khuỷu",
        "xoáy",
        "thuở",
        "Việt",
        "ĐỨC",
        "của",
        "tiếng",
    ],
)
def test_style_independent_syllables_are_stable(word: str) -> None:
    assert place_tone(word, "new") == word
    assert place_tone(word, "old") == word


def test_misplaced_tone_is_fixed() -> None:
    # Tone typed on the wrong vowel by a sloppy input method.
    assert place_tone("ngừơi") == "người"
    assert place_tone("tóan") == "toán"


def test_normalize_tones_in_sentence() -> None:
    assert normalize_tones("Hòa Bình, sức khỏe!") == "Hoà Bình, sức khoẻ!"
    assert normalize_tones("Hoà Bình", "old") == "Hòa Bình"


def test_canonical_and_folded() -> None:
    assert canonical("HÒA BÌNH") == "hoà bình"
    assert folded("HÒA BÌNH") == "hoa binh"


def test_has_diacritics() -> None:
    assert has_diacritics("Hà Nội")
    assert has_diacritics("dđ")
    assert not has_diacritics("Ha Noi")
