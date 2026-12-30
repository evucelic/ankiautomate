"""Picks the day's words and passages, and counts the streak."""

import html
import json
import math
import random
import re
from dataclasses import asdict
from pathlib import Path

from sudachipy import SplitMode

from app.bot import media
from app.bot.cards import DAYS
from app.core import furigana, notetypes

SNAPSHOT = Path("data/anki.json")
# one file for each list of words, named by its time
FOUND = Path("data/found")
# every deck if there is no file
DECKS = Path("data/decks.json")
# the kinds of words in a digest and their headings; "recent" is the last two weeks
KINDS = (("due", "Due"), ("new", "New"))
# where the words of each kind come from
POOLS = {"due": ("hard", "due"), "new": ("new",)}
# a blog without votes counts like 1,000, above most bookmarks, which are often about tech
UNCOUNTED = 2
# political posts argue more than they show the word
POLITICS = re.compile("総理|首相|政権|内閣|政党|与党|野党|議員|自民|立憲|維新|公明|共産党|国民民主|参政党|れいわ|トランプ")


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
    return {"word": word, "deck": card["deck"], "reading": reading, "meaning": meaning,
            "answers": card.get("answers", [0] * 4)} if len(word) > 1 else None


def candidates(snapshot, pool, decks=None):
    """None means every deck."""
    found, seen = [], set()
    for card in snapshot["cards"].get(pool, []):
        item = entry(card)
        if item and item["word"] not in seen and (decks is None or card["deck"] in decks):
            seen.add(item["word"])
            found.append(item)
    return found


def decks(snapshot):
    return sorted({item["deck"] for pools in POOLS.values() for pool in pools for item in candidates(snapshot, pool)})


def weight(item):
    """One more for each time Hard was pressed."""
    return 1 + item["answers"][1]


def weighted(items, weight):
    """A random order, likelier to start with a heavy item: Efraimidis and Spirakis, 2006."""
    return sorted(items, key=lambda item: random.random() ** (1 / weight(item)), reverse=True)


def shuffled(items):
    """One deck after another, by how many words each has here, and the words of each by weight."""
    by_deck = {}
    for item in items:
        by_deck.setdefault(item["deck"], []).append(item)
    return [item for deck in weighted(by_deck, lambda deck: len(by_deck[deck])) for item in weighted(by_deck[deck], weight)]


def shown(days):
    """Words of the last `days` days that have a list."""
    paths = sorted(FOUND.glob("*.json"), reverse=True)
    dates = list(dict.fromkeys(path.stem[:10] for path in paths))[:days]
    return {item["word"] for path in paths if path.stem[:10] in dates for item in load(path)["words"]}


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
        whole = len(c.passage) >= media.FULL and not c.passage.endswith(("...", "…"))
        fit = (1 if whole else 0.6) * (0.5 if POLITICS.search(c.passage) else 1)
        extra = 0.5 * len((others - {form(word)}) & furigana.index_forms(c.passage))
        worth = UNCOUNTED if c.votes is None else math.log10(1 + c.votes / 10)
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
