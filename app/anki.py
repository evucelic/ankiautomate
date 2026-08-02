"""AnkiConnect client."""

import httpx

URL = "http://127.0.0.1:8765"
UNREACHABLE = f"AnkiConnect unreachable on {URL}. Start Anki with the AnkiConnect add-on."

MODEL = "Core 2000 type beat"
INDEX = "Optimized-Voc-Index"
FIELDS = (
    INDEX,
    "Vocabulary-Kanji",
    "Vocabulary-Furigana",
    "Vocabulary-Kana",
    "Vocabulary-Pos",
    "Vocabulary-English",
    "Expression",
    "Reading",
    "Sentence-Kana",
    "Sentence-English",
)
MODEL_QUERY = f'note:"{MODEL}"'
# A card may be made from the dictionary alone, so these four may come in empty.
SENTENCE_FIELDS = ("Expression", "Reading", "Sentence-Kana", "Sentence-English")


def call(action, **params):
    try:
        response = httpx.post(
            URL, json={"action": action, "version": 6, "params": params}, timeout=10
        ).json()
    except httpx.RequestError as e:
        raise RuntimeError(UNREACHABLE) from e
    if response["error"]:
        raise RuntimeError(f"{action}: {response['error']}")
    return response["result"]


def decks():
    return call("deckNames")


def missing_fields():
    """Names in FIELDS the note type lacks; empty when it can hold a card."""
    names = call("modelFieldNames", modelName=MODEL)
    return [field for field in FIELDS if field not in names]


def duplicates(word):
    """Ids of notes already mined for `word`."""
    return call("findNotes", query=f'{MODEL_QUERY} "Vocabulary-Kanji:{word}"')


def next_index():
    """One past the highest index the note type uses."""
    notes = call("notesInfo", notes=call("findNotes", query=MODEL_QUERY))
    used = (note["fields"][INDEX]["value"] for note in notes)
    return max((int(value) for value in used if value.isdigit()), default=0) + 1


def missing(fields):
    """Fields left blank that may not be. A card without an example is allowed."""
    return [
        name
        for name, value in fields.items()
        if not value.strip() and name not in SENTENCE_FIELDS
    ]


def add_note(deck, fields):
    """Add the nine content `fields` to `deck` under an allocated index.

    Anki reads a note whose first field is blank as empty and refuses it, and the
    first field here is the index, so `add_note` fills it rather than the caller.
    It judges emptiness by that field alone, so a card missing any of the others
    is added without complaint; the check below is the one that catches those.
    """
    blank = missing(fields)
    if blank:
        raise RuntimeError(f"empty fields: {', '.join(blank)}")

    note = {
        "deckName": deck,
        "modelName": MODEL,
        "fields": {INDEX: str(next_index()), **fields},
    }
    (verdict,) = call("canAddNotesWithErrorDetail", notes=[note])
    if not verdict["canAdd"]:
        raise RuntimeError(verdict["error"])
    return call("addNote", note=note)
