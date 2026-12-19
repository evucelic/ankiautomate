"""The cards in play, as the bot reads them: each card's note fields, per kind, and how
many reviews and new notes each day had."""

import time

# Each kind: its search, and the order its cards go out in, most useful first. A new
# card's due is its place in the queue.
KINDS = {
    "missed": ("rated:2:1 -is:suspended", "c.id desc"),
    "learned": ("introduced:2 -is:suspended", "c.id desc"),
    "due": ("prop:due<=1 -is:new -is:suspended", "c.lapses desc"),
    "next": ("is:new -is:suspended", "c.due asc"),
    "recent": ("introduced:14 -is:suspended", "c.id desc"),
}
# At most this many cards of a kind, and this much of a field, as app/today.py accepts.
CARDS, FIELD = 200, 200
# Days of history, by Anki's days, enough for a long streak. A review log entry with no
# ease is a reschedule, not a review.
DAYS = 365
COUNTED = {"reviews": "revlog where ease > 0", "added": "notes where 1"}


def snapshot(col):
    cards = {}
    for kind, (search, order) in KINDS.items():
        notes = (col.get_card(card).note() for card in col.find_cards(search, order=order)[:CARDS])
        cards[kind] = [{name: value[:FIELD] for name, value in note.items() if value} for note in notes]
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
