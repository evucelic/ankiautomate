"""Fills the note's fields from the dictionary and the examples."""

from app import furigana

POS = {
    "noun (common) (futsuumeishi)": "noun",
    "noun or participle which takes the aux. verb suru": "suru verb",
    "adjectival nouns or quasi-adjectives (keiyodoshi)": "na-adjective",
    "adjective (keiyoushi)": "i-adjective",
    "adverb (fukushi)": "adverb",
    "nouns which may take the genitive case particle 'no'": "noun which may take 'no'",
}


def pos_labels(pos):
    labels = []
    for label in pos.split("; "):
        if label.startswith(("Godan verb", "Ichidan verb")):
            label = "verb"
        labels.append(POS.get(label, label))
    return labels


def short_pos(pos):
    return ", ".join(dict.fromkeys(pos_labels(pos)))


def glosses(senses):
    """Numbered when there are several."""
    if len(senses) == 1:
        return senses[0]["gloss"]
    return "<br>".join(f"{n}. {sense['gloss']}" for n, sense in enumerate(senses, 1))


def build(senses, sentence=None, known=(), overrides=None, written=None):
    first = senses[0]
    word = written or first["kanji"] or first["reading"]
    # a kana spelling is its own reading
    reading = first["reading"] if furigana.KANJI.search(word) else word
    labels = [label for sense in senses for label in pos_labels(sense["pos"])]
    japanese = sentence["jp"] if sentence else ""
    return {
        "Vocabulary-Kanji": word,
        "Vocabulary-Furigana": furigana.markup(word, reading),
        "Vocabulary-Kana": reading,
        "Vocabulary-Pos": ", ".join(dict.fromkeys(labels)),
        "Vocabulary-English": glosses(senses),
        "Expression": japanese,
        "Reading": furigana.sentence_markup(japanese, known, overrides),
        "Sentence-Kana": furigana.sentence_kana(japanese, overrides),
        "Sentence-English": sentence["en"] if sentence else "",
    }
