"""The cards in play, as the bot reads them: each card's deck and note fields as text, per
kind, and how many reviews and new notes each day had."""

import re
import time

from anki.utils import ids2str

# Each kind: its search, and the order its cards go out in, most useful first. Due cards
# are those first studied in the last month. A new card's due is its place in the queue.
KINDS = {
    "due": ("prop:due<=1 -is:new -is:suspended introduced:30", "c.lapses desc"),
    "new": ("is:new -is:suspended", "c.due asc"),
    "recent": ("introduced:14 -is:suspended", "c.id desc"),
}
# At most this many cards of a kind from each deck, and of a kind in all, and this much of a
# field's text, as app/bot/today.py accepts.
PER_DECK, CARDS, FIELD = 20, 200, 200
# Days of history, by Anki's days, enough for a long streak. A review log entry with no
# ease is a reschedule, not a review.
DAYS = 365
COUNTED = {"reviews": "revlog where ease > 0", "added": "notes where 1"}
# Markup, and the style sheets a Yomitan glossary carries. Its meanings are in lists of their
# own, among forms, examples and notes.
MARKUP = re.compile(r"<style.*?</style>|<[^>]+>", re.S)
GLOSSARY = re.compile(r'<ul[^>]*data-sc-content="glossary"[^>]*>(.*?)</ul>', re.S)


def text(value):
    """A field's text, of a Yomitan glossary its meanings alone, "bay, gulf; inlet"."""
    meanings = [re.sub(r"</li>\s*<li[^>]*>", ", ", found) for found in GLOSSARY.findall(value)]
    return re.sub(r" ([,;])", r"\1", " ".join(MARKUP.sub(" ", "; ".join(meanings) or value).split()))[:FIELD]


def snapshot(col):
    cards = {}
    for kind, (search, order) in KINDS.items():
        found = col.find_cards(search, order=order)
        decks = dict(col.db.all(f"select id, did from cards where id in {ids2str(found)}"))
        kept, taken = [], {}
        for card in found:
            did = decks[card]
            if taken.get(did, 0) < PER_DECK and len(kept) < CARDS:
                taken[did] = taken.get(did, 0) + 1
                kept.append(card)
        cards[kind] = [
            {"deck": col.decks.name(decks[card]),
             "fields": {name: text(value) for name, value in col.get_card(card).note().items() if text(value)}}
            for card in kept
        ]
    return {"synced": time.time(), "cards": cards, "stats": stats(col)}


def stats(col):
    """Per day, the oldest first, how many reviews and new notes it had, and when the last
    of those days ends."""
    cutoff = col.sched.day_cutoff
    start = cutoff - DAYS * 86400
    out = {"cutoff": cutoff}
    for name, rows in COUNTED.items():
        counts = [0] * DAYS
        query = f"select (id / 1000 - ?) / 86400, count() from {rows} and id >= ? group by 1"
        for day, n in col.db.all(query, start, start * 1000):
            if day < DAYS:
                counts[day] = n
        out[name] = counts
    return out
