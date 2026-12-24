"""Picks the day's words and passages, and counts the streak."""

import html
import json
import math
import re
from dataclasses import asdict
from pathlib import Path

from sudachipy import SplitMode

from app.core import furigana, notetypes

SNAPSHOT = Path("data/anki.json")
# one file a day
FOUND = Path("data/found")
# every deck if there is no file
DECKS = Path("data/decks.json")
KINDS = (("due", "Due"), ("new", "New"))
CARDS, FIELD = 200, 200
DAYS = 365
SCALE = {"likes": 10, "bookmarks": 10, "hearts": 10}
WEIGHT = {"likes": 0.8, "bookmarks": 1, "hearts": 0.9}
NEWS = 1.5
FULL = 120
# political posts argue more than they show the word
POLITICS = re.compile("総理|首相|政権|内閣|政党|与党|野党|議員|自民|立憲|維新|公明|共産党|国民民主|参政党|れいわ|トランプ")


def checked(snapshot):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("synced"), (int, float)):
        raise ValueError("not a snapshot")
    cards = snapshot.get("cards")
    if not isinstance(cards, dict) or not set(cards) <= {kind for kind, _ in KINDS} | {"recent"}:
        raise ValueError("unknown kinds of cards")
    for found in cards.values():
        if not isinstance(found, list) or len(found) > CARDS or not all(map(well_formed, found)):
            raise ValueError("malformed cards")
    stats = snapshot.get("stats")
    if not isinstance(stats, dict) or not isinstance(stats.get("cutoff"), int) or not all(
        counts(stats.get(name)) for name in ("reviews", "added")
    ):
        raise ValueError("malformed stats")
    return snapshot


def counts(found):
    return isinstance(found, list) and len(found) == DAYS and all(isinstance(n, int) and n >= 0 for n in found)


def well_formed(card):
    return (
        isinstance(card, dict) and isinstance(card.get("deck"), str) and isinstance(card.get("fields"), dict)
        and all(isinstance(k, str) and isinstance(v, str) and len(v) <= FIELD for k, v in card["fields"].items())
    )


def save(data, path):
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, default=asdict), encoding="utf-8")
    temporary.replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def history(stats, now):
    """Oldest first, with zeros for days the snapshot doesn't have."""
    late = max(0, int((now - stats["cutoff"]) // 86400) + 1)
    return {name: (stats[name] + [0] * late)[-DAYS:] for name in ("reviews", "added")}


def streak(reviews):
    """Counts from yesterday until today's first review."""
    run = 0
    for n in reversed(reviews if reviews[-1] else reviews[:-1]):
        if not n:
            break
        run += 1
    return run


def clean(value):
    return " ".join(html.unescape(re.sub(r"<br\s*/?>|<[^>]+>", " ", value)).split())


def bare(word):
    """現[あらわ]れる to 現れる."""
    return re.sub(r"\[[^\]]*\]|\s", "", word)


def point(title):
    """たとえ〜ても to たとえ, for searching."""
    first = re.split("[・／/]", title)[0]
    return max((re.sub("[^ぁ-ヺ一-鿯々]", "", part) for part in re.split("[〜～]", first)), key=len)


def note_fields(card, kind=notetypes.VOCAB):
    """Guessed from the field names."""
    guessed = notetypes.guess(kind, list(card["fields"]))
    out = {}
    for field, value in card["fields"].items():
        if guessed[field] and guessed[field] not in out and clean(value):
            out[guessed[field]] = clean(value)
    return out


def entry(card):
    """None for a single character, which is a kanji card. A grammar point is searched by its
    longest part.
    """
    if any("grammar" in name.lower() for name in card["fields"]):
        mapped = note_fields(card, notetypes.GRAMMAR)
        reading = mapped.get("Grammar", "")
        word, meaning = point(reading), mapped.get("Meaning", "")
    else:
        mapped = note_fields(card)
        word = bare(mapped.get("Vocabulary-Kanji", ""))
        reading, meaning = mapped.get("Vocabulary-Kana", ""), mapped.get("Vocabulary-English", "")
    return {"word": word, "deck": card["deck"], "reading": reading, "meaning": meaning} if len(word) > 1 else None


def candidates(snapshot, kind, decks=None):
    """None means every deck."""
    found, seen = [], set()
    for card in snapshot["cards"].get(kind, []):
        item = entry(card)
        if item and item["word"] not in seen and (decks is None or card["deck"] in decks):
            seen.add(item["word"])
            found.append({**item, "kind": kind})
    return found


def decks(snapshot):
    return sorted({item["deck"] for kind, _ in KINDS for item in candidates(snapshot, kind)})


def shown(days):
    return {item["word"] for path in sorted(FOUND.glob("*.json"))[-days:] for item in load(path)["words"]}


def form(word):
    """The dictionary form, or the word itself if it's more than one token."""
    return furigana.index_form(word) or word


def recent(snapshot):
    """First studied in the last two weeks."""
    return {form(item["word"]) for item in map(entry, snapshot["cards"].get("recent", [])) if item}


def ranked(word, contexts, others=frozenset()):
    """One per page. Prefers news, popular and longer ones, other studied words, and no
    politics.
    """
    def score(c):
        whole = len(c.passage) >= FULL and not c.passage.endswith(("...", "…"))
        fit = (1 if whole else 0.6) * (0.5 if POLITICS.search(c.passage) else 1)
        extra = 0.5 * len((others - {form(word)}) & furigana.index_forms(c.passage))
        worth = NEWS if c.unit == "news" else math.log10(1 + c.votes / SCALE[c.unit]) * WEIGHT[c.unit]
        return worth * fit + extra
    best = {}
    for c in sorted(contexts, key=score, reverse=True):
        best.setdefault(c.url, c)
    return list(best.values())


def marked(word, passage, others=frozenset()):
    """HTML with `word` in bold and `others` underlined."""
    own = furigana.index_form(word)
    out = []
    with furigana.LOCK:
        morphemes = list(furigana.TOKENIZER.tokenize(passage, SplitMode.C))
    for m in morphemes:
        forms = {m.normalized_form(), *(p.normalized_form() for p in m.split(SplitMode.A))}
        surface = html.escape(m.surface())
        out.append(f"<b>{surface}</b>" if own in forms else f"<u>{surface}</u>" if forms & others else surface)
    text = "".join(out)
    return text if own else text.replace(html.escape(word), f"<b>{html.escape(word)}</b>")
