"""Turn dictionary senses and an example sentence into the note's content fields."""

from app.core import furigana

POS = {
    "noun (common) (futsuumeishi)": "noun",
    "noun or participle which takes the aux. verb suru": "suru verb",
    "adjectival nouns or quasi-adjectives (keiyodoshi)": "na-adjective",
    "adjective (keiyoushi)": "i-adjective",
    "adverb (fukushi)": "adverb",
    "nouns which may take the genitive case particle 'no'": "noun which may take 'no'",
}


def pos_labels(pos):
    """JMdict's POS labels for one sense, in the deck's shorter vocabulary."""
    labels = []
    for label in pos.split("; "):
        if label.startswith(("Godan verb", "Ichidan verb")):
            label = "verb"
        labels.append(POS.get(label, label))
    return labels


def short_pos(pos):
    return ", ".join(dict.fromkeys(pos_labels(pos)))


def glosses(senses):
    """One sense reads as it stands; several are numbered onto their own lines."""
    if len(senses) == 1:
        return senses[0]["gloss"]
    return "<br>".join(f"{n}. {sense['gloss']}" for n, sense in enumerate(senses, 1))


def build(senses, sentences=(), known=(), overrides=None, written=None):
    """The content fields for `senses`, illustrated by `sentences`.

    `written` is the spelling the card teaches, the first sense's own when not
    given; the other senses contribute their glosses and parts of speech.
    Several sentences stand a blank line apart in each sentence field, the nth
    reading and translation matching the nth sentence. Without one the four
    sentence fields come back empty, which `anki.missing` allows.

    `known` only spares words in the sentences. The card's own word is always
    glossed, since that is what the card teaches.
    """
    first = senses[0]
    word = written or first["kanji"] or first["reading"]
    # A kana spelling is its own reading, so the kana repeats across the fields.
    reading = first["reading"] if furigana.KANJI.search(word) else word
    labels = [label for sense in senses for label in pos_labels(sense["pos"])]
    japanese = [s["jp"] for s in sentences]
    apart = "<br><br>".join
    return {
        "Vocabulary-Kanji": word,
        "Vocabulary-Furigana": furigana.markup(word, reading),
        "Vocabulary-Kana": reading,
        "Vocabulary-Pos": ", ".join(dict.fromkeys(labels)),
        "Vocabulary-English": glosses(senses),
        "Expression": apart(japanese),
        "Reading": apart(furigana.sentence_markup(jp, known, overrides) for jp in japanese),
        "Sentence-Kana": apart(furigana.sentence_kana(jp, overrides) for jp in japanese),
        "Sentence-English": apart(s["en"] for s in sentences),
    }
