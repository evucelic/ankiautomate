"""Grammar reference: lookup and the grammar note's fields."""

import json
import re
from pathlib import Path

from app import furigana

DATA = Path("data/grammar.json")

# A title reads "A が いちばん～ (A ga ichiban～)": placeholders around the
# pattern, the reading in a trailing parenthesis. A few titles also carry a
# romaji parenthesis mid-title, recognisable by holding no Japanese.
READING = re.compile(r"\s*[(（][^)）(（]*[)）]\s*$")
ROMAJI = re.compile(r"\s*[(（](?![^)）]*[ぁ-ヺ一-鿯])[^)）]*[)）]")
NOISE = re.compile(r"[A-Za-z0-9\s～〜。、．，.,?？!！「」()（）+/／・]")


def name(title):
    """The grammar point's Japanese name, reading and romaji stripped."""
    return ROMAJI.sub("", READING.sub("", title)).strip()


def pattern(grammar_name):
    """The point's literal text: placeholders, spaces and punctuation go."""
    return NOISE.sub("", grammar_name)


# The download script imports this module before the file exists.
POINTS = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []


def search(q):
    """Points whose name, pattern or meaning contains `q`, case-insensitively.

    The query and the patterns also meet as kana, so きらいがある finds a point
    spelled 嫌いがある and the other way round.
    """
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
    """Text for a field, whose lines the card only keeps as breaks."""
    return written.replace("\n", "<br>")


def build(point, sentence=None, known=(), overrides=None):
    """The grammar note's fields, illustrated by `sentence` if there is one."""
    japanese = sentence["jp"] if sentence else ""
    return {
        "Grammar": point["grammar"],
        "Meaning": lines(point["meaning"]),
        "Sentence_Japanese": furigana.sentence_markup(japanese, known, overrides),
        "Sentence_English": sentence["en"] if sentence else "",
        "Formation": lines(point["formation"]),
    }
