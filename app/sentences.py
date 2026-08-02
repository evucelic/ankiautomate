"""Tatoeba example-sentence queries."""

import sqlite3
from itertools import islice, zip_longest

DB = sqlite3.connect("file:data/jp.db?mode=ro", uri=True, check_same_thread=False)
DB.row_factory = sqlite3.Row

QUERY = "SELECT jp, en FROM sentences WHERE instr(jp, :word) > 0"


def anchors(lengths):
    """Lower quartile, median and upper quartile of `lengths`, already sorted."""
    return [lengths[len(lengths) * quarter // 4] for quarter in (1, 2, 3)]


def spread(rows, mark):
    """`rows` nearest `mark` first, cycling through lengths so they keep varying."""
    lengths = {}
    for row in sorted(rows, key=lambda row: (abs(len(row["jp"]) - mark), len(row["jp"]), row["jp"])):
        lengths.setdefault(len(row["jp"]), []).append(row)
    return [row for cycle in zip_longest(*lengths.values()) for row in cycle if row]


def search(word, limit=30):
    """Sentences containing `word`, cycling through short, middling and long.

    The three lengths offered are the quartiles of the matching sentences
    themselves, so the list spans whatever range the word actually occurs in
    rather than a fixed idea of card length. Each sentence goes to its nearest
    quartile and the three groups are read round-robin, so the first three
    results are a short, a middling and a long one.

    `word` matches as written, so 預ける finds neither 預けた nor 預けます.
    """
    rows = DB.execute(QUERY, {"word": word}).fetchall()
    if not rows:
        return []

    marks = anchors(sorted(len(row["jp"]) for row in rows))
    groups = [[], [], []]
    for row in rows:
        gaps = [abs(len(row["jp"]) - mark) for mark in marks]
        groups[gaps.index(min(gaps))].append(row)

    ordered = [spread(group, mark) for group, mark in zip(groups, marks)]
    mixed = (row for cycle in zip_longest(*ordered) for row in cycle if row)
    return [dict(row) for row in islice(mixed, limit)]
