"""Tatoeba example-sentence queries."""

import sqlite3
from itertools import islice, zip_longest

DB = sqlite3.connect("file:data/jp.db?mode=ro", uri=True, check_same_thread=False)
DB.row_factory = sqlite3.Row

QUERY = "SELECT jp, en FROM sentences WHERE instr(jp, :word) > 0"


def anchors(lengths):
    """Lower quartile, median and upper quartile of `lengths`, already sorted."""
    return [lengths[len(lengths) * quarter // 4] for quarter in (1, 2, 3)]


def trim(rows):
    """Drop the shortest and longest tenth, whose lengths make poor cards."""
    lengths = sorted(len(row["jp"]) for row in rows)
    cut = len(lengths) // 10
    low, high = lengths[cut], lengths[-1 - cut]
    return [row for row in rows if low <= len(row["jp"]) <= high]


def spread(rows, mark):
    """`rows` nearest `mark` first, cycling through lengths so they keep varying."""
    lengths = {}
    for row in sorted(rows, key=lambda row: (abs(len(row["jp"]) - mark), len(row["jp"]), row["jp"])):
        lengths.setdefault(len(row["jp"]), []).append(row)
    return [row for cycle in zip_longest(*lengths.values()) for row in cycle if row]


def search(word, limit=40):
    """Sentences containing `word`, a spread of lengths, shown shortest first.

    Which sentences make the list and how they are shown are separate. To choose
    them, the quartiles of the matching lengths become three marks, each sentence
    joins its nearest, and the groups are read round-robin so the selection spans
    whatever range the word occurs in. The list is then sorted by length, which
    is the order it is easiest to read.

    When there is more to show than room for it, the shortest and longest tenth
    go first: without that the round-robin runs out of sensible lengths and
    starts offering three-character fragments.

    `word` matches as written, so 預ける finds neither 預けた nor 預けます.
    """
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
