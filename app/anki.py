"""Talks to Anki through AnkiConnect."""

import base64
import re
from pathlib import Path

import httpx

URL = "http://127.0.0.1:8765"
UNREACHABLE = f"AnkiConnect unreachable on {URL}. Start Anki with the AnkiConnect add-on."
# shared, a new client takes half a second
CLIENT = httpx.Client(timeout=10)

VOCAB = "Japanese vocabulary"
GRAMMAR = "Japanese grammar"
CARDS = Path("app/cards")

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
    script = f"<script>{(CARDS / 'random.js').read_text(encoding='utf-8')}</script>"
    return {
        side.title(): (CARDS / f"{name}-{side}.html").read_text(encoding="utf-8") + script
        for side in ("front", "back")
    }


def install():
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
    present = call("modelNames")
    gaps = {}
    for model, spec in MODELS.items():
        names = call("modelFieldNames", modelName=model) if model in present else ()
        gaps[model] = [field for field in spec["fields"] if field not in names]
    return gaps


def literal(text):
    """Escapes wildcards and quotes."""
    return re.sub(r'([\\"*_])', r"\\\1", text)


def holding(fields, value):
    return " OR ".join(f'"{field}:{literal(value)}"' for field in fields)


def deck_model(deck):
    """From its newest note, None for an empty deck."""
    notes = call("findNotes", query=f'"deck:{literal(deck)}"')
    return call("notesInfo", notes=[max(notes)])[0]["modelName"] if notes else None


def duplicates(fields, value):
    return call("findNotes", query=holding(fields, value))


def field_names(model):
    return call("modelFieldNames", modelName=model)


def template(model):
    name, card = next(iter(call("modelTemplates", modelName=model).items()))
    css = call("modelStyling", modelName=model)["css"]
    return {"card": name, "front": card["Front"], "back": card["Back"], "css": css}


def browse(note):
    call("guiBrowse", query=f"nid:{note}")


def names(fields):
    notes = call("notesInfo", notes=call("findNotes", query=" OR ".join(f'"{field}:_*"' for field in fields)))
    return [note["fields"][field]["value"] for note in notes for field in fields if field in note["fields"]]


def missing(model, fields):
    """Anki only checks the first field, so the others are checked here."""
    spec = MODELS[model]
    return [name for name in spec["fields"] if name not in spec["optional"] and not fields.get(name, "").strip()]


def add_note(deck, model, fields, media):
    first = field_names(model)[0]
    if not fields[first].strip():
        raise RuntimeError(f"{first}, the first field of {model}, is empty, and Anki needs it filled.")
    # the page already warns about duplicates
    note = {"deckName": deck, "modelName": model, "fields": fields, "options": {"allowDuplicate": True}}
    (verdict,) = call("canAddNotesWithErrorDetail", notes=[note])
    if not verdict["canAdd"]:
        raise RuntimeError(verdict["error"])
    for name, data in media.items():
        call("storeMediaFile", filename=name, data=base64.b64encode(data).decode())
    return call("addNote", note=note)
