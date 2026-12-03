import pytest

from app import anki

FILLED = {name: "x" for name in anki.MODELS[anki.VOCAB]["fields"]}
GRAMMAR_FILLED = {name: "x" for name in anki.MODELS[anki.GRAMMAR]["fields"]}


def test_nothing_missing_when_all_filled():
    assert anki.missing(anki.VOCAB, FILLED) == []


def test_a_card_may_have_no_example_sentence():
    blank = dict(FILLED, **{name: "" for name in anki.MODELS[anki.VOCAB]["optional"]})
    assert anki.missing(anki.VOCAB, blank) == []


def test_a_vocabulary_field_may_not_be_blank():
    assert anki.missing(anki.VOCAB, dict(FILLED, **{"Vocabulary-Kanji": ""})) == ["Vocabulary-Kanji"]


def test_spaces_do_not_count_as_filled():
    assert anki.missing(anki.VOCAB, dict(FILLED, **{"Vocabulary-English": "   "})) == ["Vocabulary-English"]


def test_every_offender_is_named():
    empty = dict(FILLED, **{"Vocabulary-Kana": "", "Vocabulary-Pos": ""})
    assert anki.missing(anki.VOCAB, empty) == ["Vocabulary-Kana", "Vocabulary-Pos"]


def test_a_grammar_card_may_have_no_example_sentence():
    blank = dict(GRAMMAR_FILLED, Sentence_Japanese="", Sentence_English="")
    assert anki.missing(anki.GRAMMAR, blank) == []


def test_a_grammar_field_may_not_be_blank():
    assert anki.missing(anki.GRAMMAR, dict(GRAMMAR_FILLED, Formation="")) == ["Formation"]


def test_add_note_refuses_before_reaching_anki():
    with pytest.raises(RuntimeError, match="Vocabulary-Kanji"):
        anki.add_note("Default", anki.VOCAB, dict(FILLED, **{"Vocabulary-Kanji": ""}))


def test_an_owned_card_draws_its_examples_on_both_sides():
    for name in ("vocab", "grammar"):
        sides = anki.card(name)
        assert sides["Back"].count('id="answer"') == 1
        assert all(side.endswith("</script>") for side in sides.values())
