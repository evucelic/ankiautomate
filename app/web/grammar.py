"""Grammar reference: lookup and the grammar note's fields."""

import json
import re
from pathlib import Path

from app.core import furigana
from app.web import romaji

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
    spelled 嫌いがある and the other way round, and so does romaji: yotte finds
    によって. Meanings include the Japanese explanations, so 原因 finds せいで.

    The point spelled as asked comes first, then those starting with it, then
    those containing it, then the ones only their meaning matched.
    """
    q = q.lower()
    # As kana and without placeholders, so ～せい and 嫌い meet せいで and きらい.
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
    """Those of `names` that look like the point `name`.

    Names vary in their placeholders and endings, so ～せい counts for せいで:
    either one's literal text holds the other's.
    """
    literal = pattern(name)
    found = []
    for other in names:
        text = pattern(other)
        if min(len(text), len(literal)) > 1 and (text in literal or literal in text):
            found.append(other)
    return found


def lines(written):
    """Text for a field, whose lines the card only keeps as breaks."""
    return written.replace("\n", "<br>")


def english(sentence):
    """The translation, followed by the nuance the sentence shows in brackets."""
    note = sentence.get("note", "").strip()
    return " ".join(filter(None, [sentence["en"], note and f"[{note}]"]))


def build(point, sentences=(), known=(), overrides=None):
    """The grammar note's fields, illustrated by `sentences`.

    Several sentences stand a blank line apart in both sentence fields, the nth
    translation matching the nth sentence. The formation leads with the first
    Japanese dictionary's 接続, the point's own rules a blank line below.
    """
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
