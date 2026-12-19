"""The cards in play, as the bot reads them: each card's note fields, per kind."""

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


def snapshot(col):
    cards = {}
    for kind, (search, order) in KINDS.items():
        notes = (col.get_card(card).note() for card in col.find_cards(search, order=order)[:CARDS])
        cards[kind] = [{name: value[:FIELD] for name, value in note.items() if value} for note in notes]
    return {"synced": time.time(), "cards": cards}
