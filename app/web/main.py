"""FastAPI app: API routes and the static page."""

import re

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.core import furigana, notetypes
from app.web import anki, audio, fields, grammar, prefs, sentences
# Imported as functions: `dict` as a module name would shadow the builtin that
# every request body below is annotated with.
from app.web.dict import lookup, spellings

app = FastAPI()


@app.exception_handler(RuntimeError)
def unreachable(request, e):
    """Anki's failures reach the page as JSON it can read the reason out of."""
    return JSONResponse({"detail": str(e)}, status_code=503)


@app.get("/api/health")
def health():
    try:
        anki.install()
        return {"anki": True, "models": anki.missing_fields()}
    except RuntimeError as e:
        return {"anki": False, "detail": str(e)}


@app.get("/api/decks")
def decks():
    return anki.decks()


def target(deck, kind):
    """The note type `deck` takes `kind` cards in, and the content for each of its fields.

    A field the saved map lacks, being new to the note type, gets a guess.
    """
    model = anki.deck_model(deck) or kind
    names = anki.field_names(model)
    guessed = notetypes.guess(kind, names)
    saved = prefs.field_map(model, kind)
    return model, {name: saved.get(name, guessed[name]) for name in names}


@app.get("/api/target")
def get_target(deck: str, kind: str):
    model, field_map = target(deck, kind)
    return {"model": model, "map": field_map, "content": notetypes.CONTENT[kind], **anki.template(model)}


@app.post("/api/map")
def save_map(body: dict):
    prefs.set_field_map(body["model"], body["kind"], body["map"])


@app.get("/api/media/{name}")
def media(name: str):
    if name not in audio.FILES:
        raise HTTPException(404)
    return Response(audio.FILES[name], media_type="audio/mpeg")


@app.get("/api/lookup")
def look_up(q: str):
    return lookup(q)


@app.get("/api/forms")
def forms(seq: int):
    return spellings(seq)


@app.get("/api/kana")
def kana(q: str):
    """A first guess at the reading of a word written by hand."""
    return furigana.sentence_kana(q, prefs.readings())


@app.get("/api/sentences")
def find_sentences(q: str):
    return sentences.search(q)


@app.get("/api/duplicates")
def find_duplicates(deck: str, kind: str, q: str):
    """Names of notes already made for `q`, in the field the deck's note type keeps it in
    or the app's own."""
    key = notetypes.MODELS[kind]["dupe"]
    _, field_map = target(deck, kind)
    names = [key, *(field for field, source in field_map.items() if source == key)]
    if kind == notetypes.GRAMMAR:
        return grammar.taken(q, anki.names(names))
    return [q] if anki.duplicates(names, q) else []


@app.get("/api/grammar")
def find_grammar(q: str):
    return grammar.search(q)


@app.post("/api/fields")
def build_fields(body: dict):
    built = fields.build(
        body["senses"],
        body.get("sentences", ()),
        prefs.known(),
        prefs.readings(),
        body.get("written"),
    )
    return {**built, "Audio": audio.tag(built["Vocabulary-Kanji"], built["Vocabulary-Kana"])}


@app.post("/api/grammar/fields")
def build_grammar_fields(body: dict):
    return grammar.build(
        body["point"], body.get("sentences", ()), prefs.known(), prefs.readings()
    )


@app.post("/api/note")
def add_note(body: dict):
    """Add the card's content, `fields`, to `deck` in the note type it takes."""
    deck, kind, values = body["deck"], body["kind"], body["fields"]
    if blank := anki.missing(kind, values):
        raise HTTPException(400, f"Empty: {', '.join(blank)}.")
    model, field_map = target(deck, kind)
    note = notetypes.apply(field_map, values)
    played = re.findall(r"\[sound:(.+?)\]", "".join(note.values()))
    try:
        return {"id": anki.add_note(deck, model, note, {name: audio.FILES[name] for name in played if name in audio.FILES})}
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/browse")
def browse(body: dict):
    anki.browse(body["id"])


@app.get("/api/prefs")
def get_prefs():
    return {"known": sorted(prefs.known()), "readings": prefs.readings()}


@app.post("/api/known")
def add_known(body: dict):
    prefs.add_known(body["word"])
    return sorted(prefs.known())


@app.delete("/api/known/{word}")
def remove_known(word: str):
    prefs.remove_known(word)
    return sorted(prefs.known())


@app.post("/api/readings")
def add_reading(body: dict):
    prefs.add_reading(body["word"], body["kana"])
    return prefs.readings()


@app.delete("/api/readings/{word}")
def remove_reading(word: str):
    prefs.remove_reading(word)
    return prefs.readings()


# A mount at "/" matches every path, so it goes after the routes it would shadow.
app.mount("/", StaticFiles(directory="app/web/static", html=True), name="static")
