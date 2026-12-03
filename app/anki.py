"""AnkiConnect client."""

from pathlib import Path

import httpx

URL = "http://127.0.0.1:8765"
UNREACHABLE = f"AnkiConnect unreachable on {URL}. Start Anki with the AnkiConnect add-on."
# Shared, since setting up a client takes about half a second.
CLIENT = httpx.Client(timeout=10)

# The note types the app creates and keeps in step with the cards in app/cards.
VOCAB = "Japanese vocabulary"
GRAMMAR = "Japanese grammar"
CARDS = Path("app/cards")

# Per note type: its fields, the ones a card may leave empty (a card can be made
# from the reference alone, so example-sentence fields may come in blank), the
# field the duplicate check matches on, and its card in app/cards. Shown is how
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


def card(name):
    """A card's front and back, each ending in the script that draws its examples."""
    script = f"<script>{(CARDS / 'random.js').read_text(encoding='utf-8')}</script>"
    return {
        side.title(): (CARDS / f"{name}-{side}.html").read_text(encoding="utf-8") + script
        for side in ("front", "back")
    }


def install():
    """Create the note types, or bring their card and styling in step with app/cards."""
    present = call("modelNames")
    css = (CARDS / "card.css").read_text(encoding="utf-8")
    for model, spec in MODELS.items():
        templates = {"Recognition": card(spec["card"])}
        if model not in present:
            call(
                "createModel",
                modelName=model,
                inOrderFields=list(spec["fields"]),
                css=css,
                cardTemplates=[{"Name": "Recognition", **templates["Recognition"]}],
            )
            continue
        if call("modelTemplates", modelName=model) != templates:
            call("updateModelTemplates", model={"name": model, "templates": templates})
        if call("modelStyling", modelName=model)["css"] != css:
            call("updateModelStyling", model={"name": model, "css": css})


def missing_fields():
    """Missing note-type fields per model; a model Anki lacks misses them all."""
    present = call("modelNames")
    gaps = {}
    for model, spec in MODELS.items():
        names = call("modelFieldNames", modelName=model) if model in present else ()
        gaps[model] = [field for field in spec["fields"] if field not in names]
    return gaps


def duplicates(model, value):
    """Ids of notes of any type already made for `value` in `model`'s duplicate field."""
    return call("findNotes", query=f'"{MODELS[model]["dupe"]}:{value}"')


def template(model):
    """The note type's first card, front and back, with its styling."""
    card = next(iter(call("modelTemplates", modelName=model).values()))
    css = call("modelStyling", modelName=model)["css"]
    return {"front": card["Front"], "back": card["Back"], "css": css}


def browse(note):
    """Open Anki's browser on one note."""
    call("guiBrowse", query=f"nid:{note}")


def names(model):
    """What every note holds in `model`'s duplicate field, across the types that have it."""
    field = MODELS[model]["dupe"]
    notes = call("notesInfo", notes=call("findNotes", query=f'"{field}:_*"'))
    return [note["fields"][field]["value"] for note in notes]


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

    Anki judges a note empty by its first field alone, so a card missing any of
    the others is added without complaint; the check below catches those.
    """
    blank = missing(model, fields)
    if blank:
        raise RuntimeError(f"empty fields: {', '.join(blank)}")

    # A second note for the same word is the page's warning to give, not Anki's refusal.
    note = {"deckName": deck, "modelName": model, "fields": fields, "options": {"allowDuplicate": True}}
    (verdict,) = call("canAddNotesWithErrorDetail", notes=[note])
    if not verdict["canAdd"]:
        raise RuntimeError(verdict["error"])
    return call("addNote", note=note)
