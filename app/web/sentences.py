"""Tatoeba example-sentence queries."""

import sqlite3
from itertools import islice, zip_longest

from app.core import furigana

DB = sqlite3.connect("file:data/jp.db?mode=ro", uri=True, check_same_thread=False)
DB.row_factory = sqlite3.Row

BY_FORM = """
SELECT s.jp, s.en FROM tokens t JOIN sentences s ON s.id = t.id WHERE t.form = :form
"""
CONTAINING = "SELECT jp, en FROM sentences WHERE instr(jp, :word) > 0"


def matching(word):
    """Sentences using `word`, whatever its inflection or spelling.

    A word the tokenizer reads as one token is looked up by its dictionary form,
    so 重ねる finds 重ねて and かさねる finds the same set. A phrase, or a form
    with no dictionary entry, matches as written instead.
    """
    form = furigana.index_form(word)
    rows = DB.execute(BY_FORM, {"form": form}).fetchall() if form else []
    return rows or DB.execute(CONTAINING, {"word": word}).fetchall()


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
    """Sentences using `word`, a spread of lengths, shown shortest first.

    Which sentences make the list and how they are shown are separate. To choose
    them, the quartiles of the matching lengths become three marks, each sentence
    joins its nearest, and the groups are read round-robin so the selection spans
    whatever range the word occurs in. The list is then sorted by length, which
    is the order it is easiest to read.

    When there is more to show than room for it, the shortest and longest tenth
    go first: without that the round-robin runs out of sensible lengths and
    starts offering three-character fragments.
    """
    rows = matching(word)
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
