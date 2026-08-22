"""Download Hanabira's JLPT grammar data and normalize it into data/grammar.json."""

import json
from pathlib import Path

import httpx

from app import furigana, grammar

COMMIT = "e52ba79d6f5daf96d552024c084a1fa8dfc2a363"
URL = (
    "https://raw.githubusercontent.com/tristcoil/hanabira.org/"
    f"{COMMIT}/backend/express/json_data/grammar_ja_JLPT_%s_0001.json"
)
DEST = Path("data/grammar.json")


def normalize(record):
    name = grammar.name(record["title"])
    pattern = grammar.pattern(name)
    return {
        "grammar": name,
        "meaning": record["short_explanation"],
        "formation": record["formation"],
        "level": record["p_tag"].removeprefix("JLPT_"),
        "pattern": pattern,
        # The pattern read as kana, so きらいがある finds 嫌いがある.
        "kana": furigana.sentence_kana(pattern),
        "examples": [{"jp": ex["jp"], "en": ex["en"]} for ex in record["examples"]],
    }


def main():
    DEST.parent.mkdir(exist_ok=True)
    records = []
    for level in ("N5", "N4", "N3", "N2", "N1"):
        response = httpx.get(URL % level, timeout=60)
        response.raise_for_status()
        records += response.json()
    points = [normalize(record) for record in records]
    DEST.write_text(json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved {DEST}: {len(points)} grammar points")


if __name__ == "__main__":
    main()
