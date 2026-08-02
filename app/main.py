"""The app's API and page."""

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


# last, because "/" matches everything
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
