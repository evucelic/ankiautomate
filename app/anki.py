import httpx

URL = "http://127.0.0.1:8765"
UNREACHABLE = f"AnkiConnect unreachable on {URL}. Start Anki with the AnkiConnect add-on."
# shared, a new client takes half a second
CLIENT = httpx.Client(timeout=10)

VOCAB = "Core 2000 type beat"
GRAMMAR = "grammar"
INDEX = "Optimized-Voc-Index"

# fields, the ones that can be empty, the one checked for duplicates, the card in app/web/cards, and how many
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
    present = call("modelNames")
    gaps = {}
    for model, spec in MODELS.items():
        names = call("modelFieldNames", modelName=model) if model in present else ()
        gaps[model] = [field for field in spec["fields"] if field not in names]
    return gaps


def duplicates(model, value):
    return call("findNotes", query=f'note:"{model}" "{MODELS[model]["dupe"]}:{value}"')


def template(model):
    card = next(iter(call("modelTemplates", modelName=model).values()))
    css = call("modelStyling", modelName=model)["css"]
    return {"front": card["Front"], "back": card["Back"], "css": css}


def browse(note):
    call("guiBrowse", query=f"nid:{note}")


def names(model):
    field = MODELS[model]["dupe"]
    notes = call("notesInfo", notes=call("findNotes", query=f'note:"{model}"'))
    return [note["fields"][field]["value"] for note in notes]


def next_index():
    notes = call("notesInfo", notes=call("findNotes", query=f'note:"{VOCAB}"'))
    used = (note["fields"][INDEX]["value"] for note in notes)
    return max((int(value) for value in used if value.isdigit()), default=0) + 1


def missing(model, fields):
    optional = MODELS[model]["optional"]
    return [
        name
        for name, value in fields.items()
        if not value.strip() and name not in optional
    ]


def add_note(deck, model, fields):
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
