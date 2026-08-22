import pytest

from app import grammar
from app.grammar import build, name, pattern

TITLES = [
    ("A が いちばん～ (A ga ichiban～)", "A が いちばん～"),
    ("～うちに (〜uchi ni)", "～うちに"),
    ("A とか B とか", "A とか B とか"),
    ("Noun + 中 (Noun + ちゅう)", "Noun + 中"),
    ("そんな (sonna) + Noun", "そんな + Noun"),
]


@pytest.mark.parametrize("title,expected", TITLES)
def test_name_strips_readings_and_romaji(title, expected):
    assert name(title) == expected


PATTERNS = [
    ("A が いちばん～", "がいちばん"),
    ("～うちに", "うちに"),
    ("A。おまけに B。", "おまけに"),
    ("そんな + Noun", "そんな"),
]


@pytest.mark.parametrize("grammar_name,expected", PATTERNS)
def test_pattern_keeps_only_the_literal_text(grammar_name, expected):
    assert pattern(grammar_name) == expected


SHIMAU = {
    "grammar": "～てしまう",
    "meaning": "Completion; regret; unintended action.",
    "formation": "Verb て-form + しまう",
    "level": "N4",
    "pattern": "てしまう",
    "kana": "てしまう",
    "examples": [{"jp": "宿題を忘れてしまった。", "en": "I forgot my homework."}],
}


@pytest.fixture(autouse=True)
def points(monkeypatch):
    monkeypatch.setattr(grammar, "POINTS", [SHIMAU])


@pytest.mark.parametrize("q", ["てしまう", "～てしまう", "Regret"])
def test_search_by_japanese_or_meaning(q):
    assert grammar.search(q) == [SHIMAU]


def test_search_misses():
    assert grammar.search("うちに") == []


KIRAI = dict(SHIMAU, grammar="Verbる 嫌いがある", pattern="る嫌いがある", kana="るきらいがある")


@pytest.mark.parametrize("q", ["きらいがある", "嫌いがある"])
def test_search_meets_the_query_in_kana(q, monkeypatch):
    monkeypatch.setattr(grammar, "POINTS", [KIRAI])
    assert grammar.search(q) == [KIRAI]


def test_build_fills_the_five_fields():
    built = build(SHIMAU, SHIMAU["examples"][0])
    assert built["Grammar"] == "～てしまう"
    assert built["Meaning"] == "Completion; regret; unintended action."
    assert built["Formation"] == "Verb て-form + しまう"
    assert "<b>宿題[しゅくだい]</b>" in built["Sentence_Japanese"]
    assert built["Sentence_English"] == "I forgot my homework."


def test_build_without_a_sentence():
    built = build(SHIMAU)
    assert built["Sentence_Japanese"] == ""
    assert built["Sentence_English"] == ""
