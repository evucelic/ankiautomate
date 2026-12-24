"""Grammar lookup, and the fields of a grammar note."""

import json
import re
from pathlib import Path

from app.core import furigana
from app.web import romaji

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
    """Searches names, patterns and meanings, in kana or romaji too, so きらい finds 嫌い and 原因
    finds せいで. Exact matches come first, then the start, then the middle, then meanings.
    """
    q = q.lower()
    literal = romaji.kana(q) or furigana.sentence_kana(pattern(q))

    def rank(point):
        if point["kana"] == literal:
            return 0
        if point["kana"].startswith(literal):
            return 1
        return 2 if literal in point["kana"] else 3

    found = [
        point
        for point in POINTS
        if q in point["grammar"].lower()
        or q in point["pattern"]
        or q in point["meaning"].lower()
        or (literal and literal in point["kana"])
        or any(q in e["meaning"] for e in point["explanations"])
    ]
    return sorted(found, key=rank)


def taken(name, names):
    """Compares without placeholders, so ～せい matches せいで."""
    literal = pattern(name)
    found = []
    for other in names:
        text = pattern(other)
        if min(len(text), len(literal)) > 1 and (text in literal or literal in text):
            found.append(other)
    return found


def lines(written):
    return written.replace("\n", "<br>")


def english(sentence):
    """With the nuance in brackets."""
    note = sentence.get("note", "").strip()
    return " ".join(filter(None, [sentence["en"], note and f"[{note}]"]))


def build(point, sentences=(), known=(), overrides=None):
    """The nth translation belongs to the nth sentence."""
    japanese = [e["formation"] for e in point.get("explanations", ()) if e.get("formation")]
    formation = dict.fromkeys(filter(None, [*japanese[:1], point["formation"]]))
    return {
        "Grammar": point["grammar"],
        "Meaning": lines(point["meaning"]),
        "Sentence_Japanese": "<br><br>".join(
            furigana.sentence_markup(s["jp"], known, overrides) for s in sentences
        ),
        "Sentence_English": "<br><br>".join(english(s) for s in sentences),
        "Formation": lines("\n\n".join(formation)),
    }
