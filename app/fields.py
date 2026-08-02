"""Turn a dictionary sense and an example sentence into the note's content fields."""

from app import furigana

POS = {
    "noun (common) (futsuumeishi)": "noun",
    "noun or participle which takes the aux. verb suru": "suru verb",
    "adjectival nouns or quasi-adjectives (keiyodoshi)": "na-adjective",
    "adjective (keiyoushi)": "i-adjective",
    "adverb (fukushi)": "adverb",
    "nouns which may take the genitive case particle 'no'": "noun which may take 'no'",
}


def short_pos(pos):
    """JMdict's POS labels in the deck's shorter vocabulary."""
    labels = []
    for label in pos.split("; "):
        if label.startswith(("Godan verb", "Ichidan verb")):
            label = "verb"
        labels.append(POS.get(label, label))
    return ", ".join(dict.fromkeys(labels))


def build(sense, sentence, known=(), overrides=None):
    """The nine content fields for `sense` as illustrated by `sentence`.

    `known` only spares words in the sentence. The card's own word is always
    glossed, since that is what the card teaches.
    """
    word = sense["kanji"] or sense["reading"]
    return {
        "Vocabulary-Kanji": word,
        "Vocabulary-Furigana": furigana.markup(word, sense["reading"]),
        "Vocabulary-Kana": sense["reading"],
        "Vocabulary-Pos": short_pos(sense["pos"]),
        "Vocabulary-English": sense["gloss"],
        "Expression": sentence["jp"],
        "Reading": furigana.sentence_markup(sentence["jp"], known, overrides),
        "Sentence-Kana": furigana.sentence_kana(sentence["jp"], overrides),
        "Sentence-English": sentence["en"],
    }
