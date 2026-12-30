"""The passages marked as read."""

import html
from collections import Counter
from dataclasses import fields
from datetime import date
from pathlib import Path

from app.bot import today
from app.bot.media import Context

READ = Path("data/read.json")
# a message holds 4096 characters and 100 links
LISTED, TITLE = 60, 30


def load():
    """In the order they were read."""
    return today.load(READ) or []


def same(a, b):
    return (a["word"], a["url"]) == (b["word"], b["url"])


def has(entry):
    return any(same(entry, old) for old in load())


def toggle(entry, when):
    entries = load()
    kept = [old for old in entries if not same(entry, old)]
    today.save(kept if len(kept) < len(entries) else [*kept, {"read": when, **entry}], READ)


def of(word):
    return [Context(**{field.name: entry[field.name] for field in fields(Context)}) for entry in load() if entry["word"] == word]


def months():
    """Like 2026-12, oldest first."""
    return sorted({entry["read"][:7] for entry in load()})


def line(entry):
    title = entry["title"] or entry["source"]
    short = title if len(title) <= TITLE else title[:TITLE] + "…"
    link = f'<a href="{html.escape(entry["url"])}">{html.escape(short)}</a>'
    return f'{int(entry["read"][8:10])} · {html.escape(entry["word"])} · {link}'


def report(month, names):
    """A month's passages, the latest first, under how many came from each source."""
    entries = [entry for entry in load() if entry["read"].startswith(month)][::-1]
    counts = Counter(entry["unit"] for entry in entries)
    totals = ", ".join(f"{names[unit]} {n}" for unit, n in counts.most_common())
    more = [f"<i>and {len(entries) - LISTED} earlier</i>"] if len(entries) > LISTED else []
    return "\n".join([f"<b>{date.fromisoformat(month + '-01'):%B %Y}</b>", f"<i>{len(entries)} read · {totals}</i>", "",
                      *map(line, entries[:LISTED]), *more])
