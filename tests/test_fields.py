from app.web.fields import build, glosses, short_pos

READ = {"seq": 1, "kanji": "読む", "reading": "よむ", "pos": "Godan verb with 'mu' ending", "gloss": "to read"}
RECITE = dict(READ, pos="Godan verb with 'mu' ending; transitive verb", gloss="to recite; to chant")
SENTENCE = {"jp": "彼は本を読む。", "en": "He reads a book."}


def test_one_sense_reads_as_it_stands():
    assert glosses([READ]) == "to read"


def test_several_senses_are_numbered_onto_their_own_lines():
    assert glosses([READ, RECITE]) == "1. to read<br>2. to recite; to chant"


def test_parts_of_speech_merge_without_repeating():
    built = build([READ, RECITE], [SENTENCE])
    assert built["Vocabulary-Pos"] == "verb, transitive verb"


def test_the_word_comes_from_the_first_sense():
    built = build([READ, RECITE])
    assert built["Vocabulary-Kanji"] == "読む"
    assert built["Vocabulary-Furigana"] == "<b>読[よ]</b>む"


def test_without_a_sentence_those_fields_are_empty():
    built = build([READ])
    assert built["Expression"] == ""
    assert built["Reading"] == ""
    assert built["Sentence-Kana"] == ""
    assert built["Sentence-English"] == ""
    assert built["Vocabulary-Kanji"] == "読む"


def test_with_a_sentence_they_are_filled():
    built = build([READ], [SENTENCE])
    assert built["Expression"] == "彼は本を読む。"
    assert built["Sentence-English"] == "He reads a book."
    assert "<b>読[よ]</b>" in built["Reading"]


def test_several_sentences_stand_a_blank_line_apart_in_step():
    other = {"jp": "新聞を読む。", "en": "I read the paper."}
    built = build([READ], [SENTENCE, other])
    assert built["Expression"] == "彼は本を読む。<br><br>新聞を読む。"
    assert built["Sentence-English"] == "He reads a book.<br><br>I read the paper."
    assert built["Reading"].count("<br><br>") == 1


def test_a_kana_only_entry_falls_back_to_its_reading():
    built = build([{"seq": 2, "kanji": "", "reading": "テレビ", "pos": "noun (common) (futsuumeishi)", "gloss": "television"}])
    assert built["Vocabulary-Kanji"] == "テレビ"
    assert built["Vocabulary-Furigana"] == "テレビ"


def test_a_chosen_spelling_replaces_the_entry_s_own():
    built = build([READ], written="讀む")
    assert built["Vocabulary-Kanji"] == "讀む"
    assert built["Vocabulary-Furigana"] == "<b>讀[よ]</b>む"
    assert built["Vocabulary-Kana"] == "よむ"


def test_a_kana_spelling_repeats_across_the_three_fields():
    built = build([READ], written="よむ")
    assert built["Vocabulary-Kanji"] == "よむ"
    assert built["Vocabulary-Furigana"] == "よむ"
    assert built["Vocabulary-Kana"] == "よむ"


def test_short_pos_is_unchanged_for_one_sense():
    assert short_pos("noun (common) (futsuumeishi); transitive verb") == "noun, transitive verb"
