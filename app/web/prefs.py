"""Known words, corrected readings and field maps. Not in jp.db, which build_db.py rebuilds."""

import json
import sqlite3
from pathlib import Path

SEED = ["私", "彼", "日本", "今日", "今", "前", "時", "自分", "話", "国", "多い", "立つ"]
SEED_READINGS = {"私": "わたし"}

Path("data").mkdir(exist_ok=True)
DB = sqlite3.connect("data/user.db", check_same_thread=False)
DB.executescript("""
CREATE TABLE IF NOT EXISTS known (word TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS readings (word TEXT PRIMARY KEY, kana TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS maps (model TEXT, kind TEXT, map TEXT NOT NULL, PRIMARY KEY (model, kind));
""")
if not DB.execute("SELECT count(*) FROM known").fetchone()[0]:
    DB.executemany("INSERT INTO known VALUES (?)", [(word,) for word in SEED])
    DB.executemany("INSERT INTO readings VALUES (?, ?)", SEED_READINGS.items())
DB.commit()


def known():
    return {word for (word,) in DB.execute("SELECT word FROM known")}


def readings():
    return dict(DB.execute("SELECT word, kana FROM readings"))


def add_known(word):
    DB.execute("INSERT OR IGNORE INTO known VALUES (?)", (word,))
    DB.commit()


def remove_known(word):
    DB.execute("DELETE FROM known WHERE word = ?", (word,))
    DB.commit()


def add_reading(word, kana):
    DB.execute("INSERT OR REPLACE INTO readings VALUES (?, ?)", (word, kana))
    DB.commit()


def remove_reading(word):
    DB.execute("DELETE FROM readings WHERE word = ?", (word,))
    DB.commit()


def field_map(model, kind):
    """Empty until one is set."""
    row = DB.execute("SELECT map FROM maps WHERE model = ? AND kind = ?", (model, kind)).fetchone()
    return json.loads(row[0]) if row else {}


def set_field_map(model, kind, field_map):
    DB.execute("INSERT OR REPLACE INTO maps VALUES (?, ?, ?)", (model, kind, json.dumps(field_map)))
    DB.commit()
