"""AnkiConnect client."""

import httpx

URL = "http://127.0.0.1:8765"
UNREACHABLE = f"AnkiConnect unreachable on {URL}. Start Anki with the AnkiConnect add-on."
# Shared, since setting up a client takes about half a second.
CLIENT = httpx.Client(timeout=10)

VOCAB = "Core 2000 type beat"
GRAMMAR = "grammar"
INDEX = "Optimized-Voc-Index"

# Per note type: its fields, the ones a card may leave empty (a card can be made
# from the reference alone, so example-sentence fields may come in blank), and
# the field the duplicate check matches on.
MODELS = {
    VOCAB: {
        "fields": (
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
        ),
        "optional": ("Expression", "Reading", "Sentence-Kana", "Sentence-English"),
        "dupe": "Vocabulary-Kanji",
    },
    GRAMMAR: {
        "fields": ("Grammar", "Meaning", "Sentence_Japanese", "Sentence_English", "Formation"),
        "optional": ("Sentence_Japanese", "Sentence_English"),
        "dupe": "Grammar",
    },
}


def call(action, **params):
    try:
        response = CLIENT.post(
            URL, json={"action": action, "version": 6, "params": params}
        ).json()
    except httpx.RequestError as e:
        raise RuntimeError(UNREACHABLE) from e
    if response["error"]:
        raise RuntimeError(f"{action}: {response['error']}")
    return response["result"]


def decks():
    return call("deckNames")


def missing_fields():
    """Missing note-type fields per model; a model Anki lacks misses them all."""
    present = call("modelNames")
    gaps = {}
    for model, spec in MODELS.items():
        names = call("modelFieldNames", modelName=model) if model in present else ()
        gaps[model] = [field for field in spec["fields"] if field not in names]
    return gaps


def duplicates(model, value):
    """Ids of `model` notes already made for `value`."""
    return call("findNotes", query=f'note:"{model}" "{MODELS[model]["dupe"]}:{value}"')


def template(model):
    """The note type's first card, front and back, with its styling."""
    card = next(iter(call("modelTemplates", modelName=model).values()))
    css = call("modelStyling", modelName=model)["css"]
    return {"front": card["Front"], "back": card["Back"], "css": css}


def browse(note):
    """Open Anki's browser on one note."""
    call("guiBrowse", query=f"nid:{note}")


def names(model):
    """What every `model` note holds in the field the duplicate check matches on."""
    field = MODELS[model]["dupe"]
    notes = call("notesInfo", notes=call("findNotes", query=f'note:"{model}"'))
    return [note["fields"][field]["value"] for note in notes]


def next_index():
    """One past the highest index the vocabulary note type uses."""
    notes = call("notesInfo", notes=call("findNotes", query=f'note:"{VOCAB}"'))
    used = (note["fields"][INDEX]["value"] for note in notes)
    return max((int(value) for value in used if value.isdigit()), default=0) + 1


def missing(model, fields):
    """Fields left blank that may not be."""
    optional = MODELS[model]["optional"]
    return [
        name
        for name, value in fields.items()
        if not value.strip() and name not in optional
    ]


def add_note(deck, model, fields):
    """Add the content `fields` to `deck` as a `model` note.

    Anki reads a note whose first field is blank as empty and refuses it, and the
    vocabulary type's first field is the index, so `add_note` fills it rather
    than the caller. Anki judges emptiness by that field alone, so a card missing
    any of the others is added without complaint; the check below catches those.
    """
    blank = missing(model, fields)
    if blank:
        raise RuntimeError(f"empty fields: {', '.join(blank)}")

    if INDEX in MODELS[model]["fields"]:
        fields = {INDEX: str(next_index()), **fields}
    note = {"deckName": deck, "modelName": model, "fields": fields}
    (verdict,) = call("canAddNotesWithErrorDetail", notes=[note])
    if not verdict["canAdd"]:
        raise RuntimeError(verdict["error"])
    return call("addNote", note=note)
