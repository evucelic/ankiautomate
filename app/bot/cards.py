"""The cards the bot can use, as text, and the reviews per day."""

import re

from anki.utils import ids2str

# how often Again, Hard, Good and Easy were pressed on each card
ANSWERS = "select cid, sum(ease = 1), sum(ease = 2), sum(ease = 3), sum(ease = 4) from revlog group by cid"
# the search for each kind, most useful first; a new card's due is its place in the queue
KINDS = {
    "hard": ("prop:due<=1 -is:new -is:suspended rated:90:2", "(select count() from revlog where cid = c.id and ease = 2) desc"),
    "due": ("prop:due<=1 -is:new -is:suspended introduced:30 -rated:90:2", "c.id desc"),
    "new": ("is:new -is:suspended", "c.due asc"),
    "recent": ("introduced:14 -is:suspended", "c.id desc"),
}
# limits per deck, in total, and for the length of a field
PER_DECK, CARDS, FIELD = 20, 200, 200
# days of history; a review without an ease is a reschedule
DAYS = 365
COUNTED = {"reviews": "revlog where ease > 0", "added": "notes where 1"}
# markup, and Yomitan's style sheets and meaning lists
MARKUP = re.compile(r"<style.*?</style>|<[^>]+>", re.S)
GLOSSARY = re.compile(r'<ul[^>]*data-sc-content="glossary"[^>]*>(.*?)</ul>', re.S)


def text(value):
    """Only the meanings of a Yomitan entry: "bay, gulf; inlet"."""
    meanings = [re.sub(r"</li>\s*<li[^>]*>", ", ", found) for found in GLOSSARY.findall(value)]
    return re.sub(r" ([,;])", r"\1", " ".join(MARKUP.sub(" ", "; ".join(meanings) or value).split()))[:FIELD]


def snapshot(col):
    cards, answers = {}, {card: counts for card, *counts in col.db.all(ANSWERS)}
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
            {"deck": col.decks.name(decks[card]), "answers": answers.get(card, [0] * 4),
             "fields": {name: text(value) for name, value in col.get_card(card).note().items() if text(value)}}
            for card in kept
        ]
    return {"cards": cards, "stats": stats(col)}


def stats(col):
    """Oldest first, and when the last day ends."""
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
