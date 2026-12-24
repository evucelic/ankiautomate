"""The app's own note types, and for any note type, which of the card's content goes in each of
its fields.

The content is named by the app's own note types' fields, so those map onto
themselves; "Audio" is the word's recording. A map reads {field: content}, "" for none.
"""

import re

# The note types the app creates and keeps in step with the cards in app/web/cards.
VOCAB = "Japanese vocabulary"
GRAMMAR = "Japanese grammar"

# Per note type: its fields, the ones a card may leave empty (a card can be made
# from the reference alone, so example-sentence fields may come in blank), the
# field the duplicate check matches on, and its card in app/web/cards. Shown is how
# many examples a review draws; blank shows them all.
MODELS = {
    VOCAB: {
        "fields": (
            "Vocabulary-Kanji",
            "Vocabulary-Furigana",
            "Vocabulary-Kana",
            "Vocabulary-Pos",
            "Vocabulary-English",
            "Expression",
            "Reading",
            "Sentence-Kana",
            "Sentence-English",
            "Shown",
        ),
        "optional": ("Expression", "Reading", "Sentence-Kana", "Sentence-English", "Shown"),
        "dupe": "Vocabulary-Kanji",
        "card": "vocab",
    },
    GRAMMAR: {
        "fields": ("Grammar", "Meaning", "Sentence_Japanese", "Sentence_English", "Formation", "Shown"),
        "optional": ("Sentence_Japanese", "Sentence_English", "Shown"),
        "dupe": "Grammar",
        "card": "grammar",
    },
}

CONTENT = {
    VOCAB: {
        "Vocabulary-Kanji": "Word",
        "Vocabulary-Furigana": "Word with furigana",
        "Vocabulary-Kana": "Reading",
        "Vocabulary-Pos": "Part of speech",
        "Vocabulary-English": "Meanings",
        "Expression": "Sentence",
        "Reading": "Sentence with furigana",
        "Sentence-Kana": "Sentence in kana",
        "Sentence-English": "Translation",
        "Shown": "Examples per review",
        "Audio": "Word audio",
    },
    GRAMMAR: {
        "Grammar": "Grammar point",
        "Meaning": "Meaning",
        "Sentence_Japanese": "Sentences",
        "Sentence_English": "Translations",
        "Formation": "Formation",
        "Shown": "Examples per review",
    },
}

# Guesses from a field's name, lowercased to letters, first match wins. A field
# about the example sentence is told apart first, since "Reading" or "Meaning"
# then means the sentence's.
SENTENCE = re.compile("sentence|example|context")
RULES = {
    VOCAB: [
        ("audio|sound", "Audio"),
        ("furigana", "Vocabulary-Furigana"),
        ("pos|partofspeech|wordtype", "Vocabulary-Pos"),
        ("reading|kana|yomi", "Vocabulary-Kana"),
        ("meaning|gloss|definition|english|back", "Vocabulary-English"),
        ("expression|word|vocab|kanji|japanese|term|query|front", "Vocabulary-Kanji"),
    ],
    GRAMMAR: [
        ("formation|structure|construction|connect", "Formation"),
        ("meaning|english|explanation|definition|back", "Meaning"),
        ("grammar|point|pattern|expression|front", "Grammar"),
    ],
}
SENTENCE_RULES = {
    VOCAB: [
        ("audio|sound", ""),
        ("english|meaning|translation", "Sentence-English"),
        ("kana", "Sentence-Kana"),
        ("furigana|reading", "Reading"),
        ("", "Expression"),
    ],
    GRAMMAR: [
        ("audio|sound", ""),
        ("english|meaning|translation", "Sentence_English"),
        ("", "Sentence_Japanese"),
    ],
}
# A note type sharing this many field names with the app's own is of its family,
# where a name means what it means there: a Core 2000 deck's Expression is the sentence.
FAMILY = 3


def guess(kind, fields):
    own = MODELS[kind]["fields"]
    if sum(field in own for field in fields) >= FAMILY:
        return {field: field if field in own else "" for field in fields}
    found = {}
    for field in fields:
        name = re.sub("[^a-z]", "", field.lower())
        rules = SENTENCE_RULES[kind] if SENTENCE.search(name) else RULES[kind]
        found[field] = next((source for pattern, source in rules if re.search(pattern, name)), "")
    return found


def apply(field_map, values):
    """The note type's fields filled from the card's content."""
    return {field: values.get(source, "") for field, source in field_map.items()}
