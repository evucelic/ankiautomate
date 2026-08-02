"""Example sentences from Tatoeba."""

import sqlite3
from itertools import islice, zip_longest

DB = sqlite3.connect("file:data/jp.db?mode=ro", uri=True, check_same_thread=False)
DB.row_factory = sqlite3.Row

QUERY = "SELECT jp, en FROM sentences WHERE instr(jp, :word) > 0"


def anchors(lengths):
    """Lower quartile, median and upper quartile."""
    return [lengths[len(lengths) * quarter // 4] for quarter in (1, 2, 3)]


def trim(rows):
    """Without the shortest and longest tenth."""
    lengths = sorted(len(row["jp"]) for row in rows)
    cut = len(lengths) // 10
    low, high = lengths[cut], lengths[-1 - cut]
    return [row for row in rows if low <= len(row["jp"]) <= high]


def spread(rows, mark):
    """Nearest to `mark` first, with varying lengths."""
    lengths = {}
    for row in sorted(rows, key=lambda row: (abs(len(row["jp"]) - mark), len(row["jp"]), row["jp"])):
        lengths.setdefault(len(row["jp"]), []).append(row)
    return [row for cycle in zip_longest(*lengths.values()) for row in cycle if row]


def search(word, limit=40):
    rows = DB.execute(QUERY, {"word": word}).fetchall()
    if not rows:
        return []
    if len(rows) > limit:
        rows = trim(rows)

    marks = anchors(sorted(len(row["jp"]) for row in rows))
    groups = [[], [], []]
    for row in rows:
        gaps = [abs(len(row["jp"]) - mark) for mark in marks]
        groups[gaps.index(min(gaps))].append(row)

    ordered = [spread(group, mark) for group, mark in zip(groups, marks)]
    mixed = (row for cycle in zip_longest(*ordered) for row in cycle if row)
    chosen = sorted(islice(mixed, limit), key=lambda row: (len(row["jp"]), row["jp"]))
    return [dict(row) for row in chosen]
