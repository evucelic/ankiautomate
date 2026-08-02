"""FastAPI app: API routes and the static page."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import anki, fields, prefs, sentences

app = FastAPI()


@app.get("/api/health")
def health():
    try:
        return {"anki": True, "model": anki.MODEL, "missing_fields": anki.missing_fields()}
    except RuntimeError as e:
        return {"anki": False, "detail": str(e)}


@app.get("/api/decks")
def decks():
    return anki.decks()


@app.get("/api/sentences")
def find_sentences(q: str):
    return sentences.search(q)


@app.post("/api/fields")
def build_fields(body: dict):
    return fields.build(body["sense"], body["sentence"], prefs.known(), prefs.readings())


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
