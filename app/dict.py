"""JMdict lookups."""

import sqlite3

DB = sqlite3.connect("file:data/jp.db?mode=ro", uri=True, check_same_thread=False)
DB.row_factory = sqlite3.Row

QUERY = """
SELECT s.seq, s.kanji, s.reading, s.pos, s.gloss
FROM forms f JOIN senses s ON s.seq = f.seq
WHERE f.text = :word
ORDER BY f.rank, (s.kanji <> :word AND s.reading <> :word), s.seq, s.ord
"""


def lookup(word):
    return [dict(row) for row in DB.execute(QUERY, {"word": word})]
