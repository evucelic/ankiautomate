"""FastAPI app: API routes and the static page."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import anki, fields, furigana, grammar, prefs, sentences
# Imported as functions: `dict` as a module name would shadow the builtin that
# every request body below is annotated with.
from app.dict import lookup, spellings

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


@app.get("/api/template")
def template(model: str):
    return anki.template(model)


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
def find_duplicates(model: str, q: str):
    """Names of notes already made for `q`."""
    if model == anki.GRAMMAR:
        return grammar.taken(q, anki.names(model))
    return [q] if anki.duplicates(model, q) else []


@app.get("/api/grammar")
def find_grammar(q: str):
    return grammar.search(q)


@app.post("/api/fields")
def build_fields(body: dict):
    return fields.build(
        body["senses"],
        body.get("sentences", ()),
        prefs.known(),
        prefs.readings(),
        body.get("written"),
    )


@app.post("/api/grammar/fields")
def build_grammar_fields(body: dict):
    return grammar.build(
        body["point"], body.get("sentences", ()), prefs.known(), prefs.readings()
    )


@app.post("/api/note")
def add_note(body: dict):
    try:
        return {"id": anki.add_note(body["deck"], body["model"], body["fields"])}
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
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
