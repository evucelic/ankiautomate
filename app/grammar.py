"""Grammar lookup, and the fields of a grammar note."""

import json
import re
from pathlib import Path

from app import furigana

DATA = Path("data/grammar.json")

# titles look like "A が いちばん～ (A ga ichiban～)", some with romaji in the middle
READING = re.compile(r"\s*[(（][^)）(（]*[)）]\s*$")
ROMAJI = re.compile(r"\s*[(（](?![^)）]*[ぁ-ヺ一-鿯])[^)）]*[)）]")
NOISE = re.compile(r"[A-Za-z0-9\s～〜。、．，.,?？!！「」()（）+/／・]")


def name(title):
    """Without the reading and romaji."""
    return ROMAJI.sub("", READING.sub("", title)).strip()


def pattern(grammar_name):
    """Without placeholders, spaces and punctuation."""
    return NOISE.sub("", grammar_name)


# the download script imports this before the file exists
POINTS = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []


def search(q):
    q = q.lower()
    kana = furigana.sentence_kana(q)
    return [
        point
        for point in POINTS
        if q in point["grammar"].lower()
        or q in point["pattern"]
        or q in point["meaning"].lower()
        or kana in point["kana"]
    ]


def lines(written):
    return written.replace("\n", "<br>")


def build(point, sentence=None, known=(), overrides=None):
    japanese = sentence["jp"] if sentence else ""
    return {
        "Grammar": point["grammar"],
        "Meaning": lines(point["meaning"]),
        "Sentence_Japanese": furigana.sentence_markup(japanese, known, overrides),
        "Sentence_English": sentence["en"] if sentence else "",
        "Formation": lines(point["formation"]),
    }
