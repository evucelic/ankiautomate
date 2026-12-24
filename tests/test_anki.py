from app.core import notetypes
from app.web import anki

FILLED = {name: "x" for name in notetypes.MODELS[notetypes.VOCAB]["fields"]}
GRAMMAR_FILLED = {name: "x" for name in notetypes.MODELS[notetypes.GRAMMAR]["fields"]}


def test_nothing_missing_when_all_filled():
    assert anki.missing(notetypes.VOCAB, FILLED) == []


def test_a_card_may_have_no_example_sentence():
    blank = dict(FILLED, **{name: "" for name in notetypes.MODELS[notetypes.VOCAB]["optional"]})
    assert anki.missing(notetypes.VOCAB, blank) == []


def test_a_vocabulary_field_may_not_be_blank():
    assert anki.missing(notetypes.VOCAB, dict(FILLED, **{"Vocabulary-Kanji": ""})) == ["Vocabulary-Kanji"]


def test_spaces_do_not_count_as_filled():
    assert anki.missing(notetypes.VOCAB, dict(FILLED, **{"Vocabulary-English": "   "})) == ["Vocabulary-English"]


def test_every_offender_is_named():
    empty = dict(FILLED, **{"Vocabulary-Kana": "", "Vocabulary-Pos": ""})
    assert anki.missing(notetypes.VOCAB, empty) == ["Vocabulary-Kana", "Vocabulary-Pos"]


def test_a_grammar_card_may_have_no_example_sentence():
    blank = dict(GRAMMAR_FILLED, Sentence_Japanese="", Sentence_English="")
    assert anki.missing(notetypes.GRAMMAR, blank) == []


def test_a_grammar_field_may_not_be_blank():
    assert anki.missing(notetypes.GRAMMAR, dict(GRAMMAR_FILLED, Formation="")) == ["Formation"]


def test_content_beyond_the_note_type_is_not_checked():
    assert anki.missing(notetypes.VOCAB, dict(FILLED, Audio="")) == []


def test_an_owned_card_draws_its_examples_on_both_sides():
    for name in ("vocab", "grammar"):
        sides = anki.card(name)
        assert sides["Back"].count('id="answer"') == 1
        assert all(side.endswith("</script>") for side in sides.values())
