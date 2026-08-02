import pytest

from app import anki

FILLED = {name: "x" for name in anki.FIELDS if name != anki.INDEX}


def test_nothing_missing_when_all_filled():
    assert anki.missing(FILLED) == []


def test_a_card_may_have_no_example_sentence():
    blank_sentence = dict(FILLED, **{name: "" for name in anki.SENTENCE_FIELDS})
    assert anki.missing(blank_sentence) == []


def test_a_vocabulary_field_may_not_be_blank():
    assert anki.missing(dict(FILLED, **{"Vocabulary-Kanji": ""})) == ["Vocabulary-Kanji"]


def test_spaces_do_not_count_as_filled():
    assert anki.missing(dict(FILLED, **{"Vocabulary-English": "   "})) == ["Vocabulary-English"]


def test_every_offender_is_named():
    empty = dict(FILLED, **{"Vocabulary-Kana": "", "Vocabulary-Pos": ""})
    assert anki.missing(empty) == ["Vocabulary-Kana", "Vocabulary-Pos"]


def test_add_note_refuses_before_reaching_anki():
    with pytest.raises(RuntimeError, match="Vocabulary-Kanji"):
        anki.add_note("Default", dict(FILLED, **{"Vocabulary-Kanji": ""}))
