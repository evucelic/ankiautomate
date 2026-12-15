"""Any note type: which of the card's content goes in each of its fields.

The content is named by the app's own note types' fields, so those map onto
themselves; "Audio" is the word's recording. A map reads {field: content}, "" for none.
"""

import re

from app import anki

CONTENT = {
    anki.VOCAB: {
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
    anki.GRAMMAR: {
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
    anki.VOCAB: [
        ("audio|sound", "Audio"),
        ("furigana", "Vocabulary-Furigana"),
        ("pos|partofspeech|wordtype", "Vocabulary-Pos"),
        ("reading|kana|yomi", "Vocabulary-Kana"),
        ("meaning|gloss|definition|english|back", "Vocabulary-English"),
        ("expression|word|vocab|kanji|japanese|term|query|front", "Vocabulary-Kanji"),
    ],
    anki.GRAMMAR: [
        ("formation|structure|construction|connect", "Formation"),
        ("meaning|english|explanation|definition|back", "Meaning"),
        ("grammar|point|pattern|expression|front", "Grammar"),
    ],
}
SENTENCE_RULES = {
    anki.VOCAB: [
        ("audio|sound", ""),
        ("english|meaning|translation", "Sentence-English"),
        ("kana", "Sentence-Kana"),
        ("furigana|reading", "Reading"),
        ("", "Expression"),
    ],
    anki.GRAMMAR: [
        ("audio|sound", ""),
        ("english|meaning|translation", "Sentence_English"),
        ("", "Sentence_Japanese"),
    ],
}
# A note type sharing this many field names with the app's own is of its family,
# where a name means what it means there: a Core 2000 deck's Expression is the sentence.
FAMILY = 3


def guess(kind, fields):
    own = anki.MODELS[kind]["fields"]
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
