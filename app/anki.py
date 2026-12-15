"""The app's own note types, and AnkiConnect."""

import base64
import re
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


def literal(text):
    """`text` as an Anki search matches it, its wildcards and quotes taken as written."""
    return re.sub(r'([\\"*_])', r"\\\1", text)


def holding(fields, value):
    """A search for notes holding `value` in any of `fields`."""
    return " OR ".join(f'"{field}:{literal(value)}"' for field in fields)


def deck_model(deck):
    """The note type of the deck's newest note, None for an empty deck."""
    notes = call("findNotes", query=f'"deck:{literal(deck)}"')
    return call("notesInfo", notes=[max(notes)])[0]["modelName"] if notes else None


def duplicates(fields, value):
    """Ids of notes of any type holding `value` in one of `fields`."""
    return call("findNotes", query=holding(fields, value))


def field_names(model):
    return call("modelFieldNames", modelName=model)


def template(model):
    """The note type's first card, front and back, with its styling."""
    name, card = next(iter(call("modelTemplates", modelName=model).items()))
    css = call("modelStyling", modelName=model)["css"]
    return {"card": name, "front": card["Front"], "back": card["Back"], "css": css}


def browse(note):
    """Open Anki's browser on one note."""
    call("guiBrowse", query=f"nid:{note}")


def names(fields):
    """What every note holds in any of `fields`, across the note types that have one."""
    notes = call("notesInfo", notes=call("findNotes", query=" OR ".join(f'"{field}:_*"' for field in fields)))
    return [note["fields"][field]["value"] for note in notes for field in fields if field in note["fields"]]


def missing(model, fields):
    """Fields of the app's own `model` left blank that may not be.

    Anki judges a note empty by its first field alone, so a card missing any of
    the others would be added without complaint.
    """
    spec = MODELS[model]
    return [name for name in spec["fields"] if name not in spec["optional"] and not fields.get(name, "").strip()]


def add_note(deck, model, fields, media):
    """Add `fields` to `deck` as a `model` note, with the `media` files it plays."""
    first = field_names(model)[0]
    if not fields[first].strip():
        raise RuntimeError(f"{first}, the first field of {model}, is empty, and Anki needs it filled.")
    # A second note for the same word is the page's warning to give, not Anki's refusal.
    note = {"deckName": deck, "modelName": model, "fields": fields, "options": {"allowDuplicate": True}}
    (verdict,) = call("canAddNotesWithErrorDetail", notes=[note])
    if not verdict["canAdd"]:
        raise RuntimeError(verdict["error"])
    for name, data in media.items():
        call("storeMediaFile", filename=name, data=base64.b64encode(data).decode())
    return call("addNote", note=note)
