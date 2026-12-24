"""JMdict lookups."""

import sqlite3

from app.web import romaji

DB = sqlite3.connect("file:data/jp.db?mode=ro", uri=True, check_same_thread=False)
DB.row_factory = sqlite3.Row

QUERY = """
SELECT s.seq, s.kanji, s.reading, s.pos, s.gloss
FROM forms f JOIN senses s ON s.seq = f.seq
WHERE f.text = :word
ORDER BY f.rank, (s.kanji <> :word AND s.reading <> :word), s.seq, s.ord
"""

FORMS = "SELECT text FROM forms WHERE seq = :seq ORDER BY rank, rowid"


def lookup(word):
    """All entries with this spelling, so よむ gives 読む and 詠む, common ones first. Romaji works
    too.
    """
    for form in romaji.spellings(word) or [word]:
        rows = DB.execute(QUERY, {"word": form}).fetchall()
        if rows:
            return [dict(row) for row in rows]
    return []


def spellings(seq):
    """Most common first, so とても comes before 迚も."""
    return [row["text"] for row in DB.execute(FORMS, {"seq": seq})]
