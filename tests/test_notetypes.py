from app.core import notetypes


def test_a_yomitan_note_takes_the_word_where_its_names_say():
    fields = ["Expression", "Reading", "Sentence", "Glossary", "Query", "Audio"]
    assert notetypes.guess(notetypes.VOCAB, fields) == {
        "Expression": "Vocabulary-Kanji",
        "Reading": "Vocabulary-Kana",
        "Sentence": "Expression",
        "Glossary": "Vocabulary-English",
        "Query": "Vocabulary-Kanji",
        "Audio": "Audio",
    }


def test_a_note_type_of_the_apps_family_maps_names_onto_themselves():
    fields = ["Optimized-Voc-Index", "Vocabulary-Kanji", "Vocabulary-Kana", "Expression", "Reading", "Notes"]
    assert notetypes.guess(notetypes.VOCAB, fields) == {
        "Optimized-Voc-Index": "",
        "Vocabulary-Kanji": "Vocabulary-Kanji",
        "Vocabulary-Kana": "Vocabulary-Kana",
        "Expression": "Expression",
        "Reading": "Reading",
        "Notes": "",
    }


def test_a_sentence_field_is_told_apart_from_the_words():
    fields = ["Japanese", "Reading", "Meaning", "Sentence", "SentenceMeaning", "SentenceAudio", "Link"]
    assert notetypes.guess(notetypes.VOCAB, fields) == {
        "Japanese": "Vocabulary-Kanji",
        "Reading": "Vocabulary-Kana",
        "Meaning": "Vocabulary-English",
        "Sentence": "Expression",
        "SentenceMeaning": "Sentence-English",
        "SentenceAudio": "",
        "Link": "",
    }


def test_the_apps_own_note_types_map_onto_themselves():
    for kind, spec in notetypes.MODELS.items():
        assert notetypes.guess(kind, list(spec["fields"])) == {field: field for field in spec["fields"]}


def test_a_grammar_note_type_by_other_names():
    fields = ["Pattern", "English", "Example", "ExampleTranslation", "Structure"]
    assert notetypes.guess(notetypes.GRAMMAR, fields) == {
        "Pattern": "Grammar",
        "English": "Meaning",
        "Example": "Sentence_Japanese",
        "ExampleTranslation": "Sentence_English",
        "Structure": "Formation",
    }


def test_apply_fills_each_field_and_leaves_the_unmapped_blank():
    field_map = {"Expression": "Vocabulary-Kanji", "Audio": "Audio", "Notes": ""}
    values = {"Vocabulary-Kanji": "重ねる", "Audio": "[sound:a.mp3]"}
    assert notetypes.apply(field_map, values) == {"Expression": "重ねる", "Audio": "[sound:a.mp3]", "Notes": ""}


def test_a_basic_note_type_takes_the_word_on_the_front_and_its_meaning_on_the_back():
    assert notetypes.guess(notetypes.VOCAB, ["Front", "Back"]) == {"Front": "Vocabulary-Kanji", "Back": "Vocabulary-English"}
    assert notetypes.guess(notetypes.GRAMMAR, ["Front", "Back"]) == {"Front": "Grammar", "Back": "Meaning"}
