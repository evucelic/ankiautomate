"""Builds data/jp.db from JMdict and Tatoeba."""

import csv
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

from app.core import furigana

JMDICT = Path("data/JMdict_e.xml")
TATOEBA = Path("data/jpn-eng.tsv")
DB = Path("data/jp.db")

# searchable but never shown
SEARCH_ONLY_KANJI = "search-only kanji form"
SEARCH_ONLY_KANA = "search-only kana form"

# for words outside the nf01-nf48 ranking
OTHER_PRIORITY = 50
PLAIN = 60
CAVEATED = 70

SCHEMA = """
CREATE TABLE senses (
  seq     INTEGER NOT NULL,
  ord     INTEGER NOT NULL,
  kanji   TEXT NOT NULL,
  reading TEXT NOT NULL,
  pos     TEXT NOT NULL,
  gloss   TEXT NOT NULL
);
CREATE TABLE forms (
  text TEXT NOT NULL,
  seq  INTEGER NOT NULL,
  rank INTEGER NOT NULL
);
CREATE TABLE sentences (
  id INTEGER PRIMARY KEY,
  jp TEXT NOT NULL,
  en TEXT NOT NULL
);
CREATE TABLE tokens (
  form TEXT NOT NULL,
  id   INTEGER NOT NULL
);
"""

INDEXES = """
CREATE INDEX forms_text ON forms(text);
CREATE INDEX forms_seq ON forms(seq);
CREATE INDEX senses_seq ON senses(seq);
CREATE INDEX tokens_form ON tokens(form);
"""


def iter_entries():
    """Drops each entry after use, the file is large."""
    events = ET.iterparse(JMDICT, events=("start", "end"))
    _, root = next(events)
    for event, elem in events:
        if event == "end" and elem.tag == "entry":
            yield elem
            root.clear()


def primary_form(elements, text_tag, inf_tag, search_only):
    for el in elements:
        if all(inf.text != search_only for inf in el.findall(inf_tag)):
            return el.findtext(text_tag)
    return ""


def form_ranks(elements, text_tag, inf_tag, pri_tag, ranks):
    """Lower is more common: JMdict's nf01 to nf48, then the bands above. Rare and irregular
    forms come last.
    """
    for el in elements:
        nf = [int(p.text[2:]) for p in el.findall(pri_tag) if p.text.startswith("nf")]
        if nf:
            rank = min(nf)
        elif el.find(pri_tag) is not None:
            rank = OTHER_PRIORITY
        elif el.find(inf_tag) is not None:
            rank = CAVEATED
        else:
            rank = PLAIN
        text = el.findtext(text_tag)
        ranks[text] = min(rank, ranks.get(text, rank))


def load_jmdict(db):
    for entry in iter_entries():
        seq = int(entry.findtext("ent_seq"))
        kanji = primary_form(entry.findall("k_ele"), "keb", "ke_inf", SEARCH_ONLY_KANJI)
        reading = primary_form(entry.findall("r_ele"), "reb", "re_inf", SEARCH_ONLY_KANA)

        senses, pos = [], ""
        for ord_, sense in enumerate(entry.findall("sense")):
            # a sense without a part of speech uses the previous one's
            pos = "; ".join(p.text for p in sense.findall("pos")) or pos
            gloss = "; ".join(g.text for g in sense.findall("gloss"))
            senses.append((seq, ord_, kanji, reading, pos, gloss))

        ranks = {}
        form_ranks(entry.findall("k_ele"), "keb", "ke_inf", "ke_pri", ranks)
        form_ranks(entry.findall("r_ele"), "reb", "re_inf", "re_pri", ranks)

        db.executemany("INSERT INTO senses VALUES (?, ?, ?, ?, ?, ?)", senses)
        db.executemany(
            "INSERT INTO forms VALUES (?, ?, ?)", [(t, seq, r) for t, r in ranks.items()]
        )


def load_sentences(db):
    with TATOEBA.open(encoding="utf-8-sig", newline="") as f:
        # quotes are part of the sentences
        reader = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        rows = ((int(jp_id), jp, en) for jp_id, jp, _, en in reader)
        # keeps the first translation
        db.executemany("INSERT OR IGNORE INTO sentences VALUES (?, ?, ?)", rows)


def load_tokens(db):
    """So that inflected words are found."""
    rows = db.execute("SELECT id, jp FROM sentences").fetchall()
    db.executemany(
        "INSERT INTO tokens VALUES (?, ?)",
        ((form, id_) for id_, jp in rows for form in furigana.index_forms(jp)),
    )


def main():
    DB.unlink(missing_ok=True)
    db = sqlite3.connect(DB)
    db.executescript(SCHEMA)
    load_jmdict(db)
    load_sentences(db)
    load_tokens(db)
    db.executescript(INDEXES)
    db.commit()

    for table in ("senses", "forms", "sentences", "tokens"):
        count = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"{table}: {count}")
    print(f"saved {DB}")


if __name__ == "__main__":
    main()
