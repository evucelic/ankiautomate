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

# guesses from the field name, first match wins; sentence fields first, because "Reading" can be the sentence's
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
# with this many names in common it's probably the same kind of note type, like Core 2000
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
    return {field: values.get(source, "") for field, source in field_map.items()}
