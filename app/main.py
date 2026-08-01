"""FastAPI app: routes wiring anki, dict, sentences, furigana."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")


@app.get("/api/health")
def health():
    return {"status": "ok"}
