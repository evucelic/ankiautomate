"""The app's note types, and which content goes in which field of any note type."""

import re

# created by the app and kept in line with app/web/cards
VOCAB = "Japanese vocabulary"
GRAMMAR = "Japanese grammar"

# fields, the ones that can be empty, the one checked for duplicates, the card in app/web/cards, and how many
# examples a review shows (blank for all)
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

# guesses from the field name, first match wins; sentence fields first, because "Reading" can be the sentence's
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
# with this many names in common it's probably the same kind of note type, like Core 2000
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
    return {field: values.get(source, "") for field, source in field_map.items()}
