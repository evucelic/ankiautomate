"""FastAPI app: API routes and the static page."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import anki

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


# A mount at "/" matches every path, so it goes after the routes it would shadow.
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
