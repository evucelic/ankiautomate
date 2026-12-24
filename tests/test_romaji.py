import pytest

from app.web import romaji


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("shinbun", "しんぶん"),
        ("Taberu", "たべる"),
        ("konnichiwa", "こんにちわ"),
        ("kin'en", "きんえん"),
        ("kitte", "きって"),
        ("matcha", "まっちゃ"),
        ("gyuunyuu", "ぎゅうにゅう"),
        ("ni yotte", "によって"),
    ],
)
def test_romaji_reads_as_hiragana(text, expected):
    assert romaji.kana(text) == expected


@pytest.mark.parametrize("text", ["book", "by", "新聞", ""])
def test_anything_else_is_not_romaji(text):
    assert romaji.kana(text) is None


def test_a_doubled_vowel_is_also_a_loanword_long_vowel():
    assert romaji.spellings("koohii") == ["こおひい", "コーヒー"]


def test_no_spellings_for_what_is_not_romaji():
    assert romaji.spellings("新聞") == []
