import glob
import json
import re
import sys
from pathlib import Path

import httpx

from app import furigana, grammar

COMMIT = "e52ba79d6f5daf96d552024c084a1fa8dfc2a363"
HANABIRA = (
    "https://raw.githubusercontent.com/tristcoil/hanabira.org/"
    f"{COMMIT}/backend/express/json_data/grammar_ja_JLPT_%s_0001.json"
)
BUNPRO = Path("data/bunpro.json")
DOJG = "data/dojg/term_bank_*.json"
DEST = Path("data/grammar.json")

TAGS = re.compile(r"<[^>]+>")
# one block, a rule per line
BREAK = re.compile(r"<br\s*/?>")
# one source has ad scripts in its sentences
SCRIPT = re.compile(r"\(adsbygoogle.*", re.S)
# Bunpro: 私（わたし）
READINGS = re.compile(r"（[ぁ-ゖー]+）")
# DoJG: "(a).　" or "(ks).　"
NUMBERED = re.compile(r"^\([^)]{1,4}\)\.?\s*(.+)")
# roman or arabic numbers in its table
NUMBER = re.compile(r"^\((?:[ivx]+|\d+)\)\s*(.*)", re.I)
# DoJG headings, each ends the section before it
HEADINGS = ("解説", "意味", "例文A", "例文B", "接続")
JLPT = re.compile(r"^N[1-5]$")
# the ones used of a Yomitan record's eight fields
HEADWORD, EXPRESSION, CONTENT, VOLUME = 0, 2, 5, 7


def tidy(written):
    lines = TAGS.sub("", BREAK.sub("\n", written)).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def clean(example):
    return {
        side: " ".join(SCRIPT.sub("", TAGS.sub("", example[side])).split())
        for side in ("jp", "en")
    }


def point(source, name, meaning, formation, level, examples):
    name = grammar.name(name)
    pattern = grammar.pattern(name.split("/")[0])
    examples = [ex for ex in (clean(ex) for ex in examples) if ex["jp"]]
    return {
        "grammar": name,
        "meaning": tidy(meaning),
        "formation": tidy(formation),
        "level": level,
        "pattern": pattern,
        # in kana, so きらいがある finds 嫌いがある
        "kana": furigana.sentence_kana(pattern) if pattern else "",
        "source": source,
        "examples": examples,
    }


def hanabira():
    for level in ("N5", "N4", "N3", "N2", "N1"):
        response = httpx.get(HANABIRA % level, timeout=60)
        response.raise_for_status()
        for record in response.json():
            yield point(
                "Hanabira",
                record["title"],
                record["short_explanation"],
                record["formation"],
                record["p_tag"].removeprefix("JLPT_"),
                [{"jp": ex["jp"], "en": ex["en"]} for ex in record["examples"]],
            )


def bunpro():
    """Needs download_bunpro.py."""
    if not BUNPRO.exists():
        return
    for record in json.loads(BUNPRO.read_text(encoding="utf-8")):
        r = record["reviewable"]
        examples = []
        for q in record["questions"]:
            answer = q.get("kanji_answer") or q.get("answer") or ""
            # questions have a blank, put the answer back
            jp = READINGS.sub("", q.get("content", "").replace("____", answer))
            examples.append({"jp": jp, "en": q.get("translation") or ""})
        yield point(
            "Bunpro",
            r["title"],
            r.get("meaning") or "",
            r.get("casual_structure") or r.get("polite_structure") or "",
            (r.get("level") or "").replace("JLPT", "N"),
            examples,
        )


def entry(record):
    return "".join(part for part in record[CONTENT] if isinstance(part, str))


def section(body, name):
    stop = "|".join(rf"\[\s*{other}\s*\]" for other in HEADINGS)
    found = re.search(rf"\[\s*{name}\s*\]\s*(.*?)(?={stop}|\Z)", body, re.S)
    return found.group(1).strip() if found else ""


def pairs(block):
    """A numbered sentence, then its translation."""
    lines = [line.strip() for line in block.splitlines()]
    found = []
    for i, line in enumerate(lines):
        numbered = NUMBERED.match(line)
        if not numbered:
            continue
        after = [n for n in lines[i + 1 : i + 3] if n and not NUMBERED.match(n)]
        found.append({"jp": numbered.group(1).strip(), "en": after[0] if after else ""})
    return found


def rule(cells):
    attaches = cells[0]
    pattern = cells[1] if len(cells) > 1 else ""
    if not pattern:
        return attaches
    # a second cell in brackets belongs to the first
    return f"{attaches} {pattern}" if pattern.startswith("(") else f"{attaches} + {pattern}"


def formation(body):
    """Only numbered rows are rules, or the rows with a first column when nothing is numbered.
    """
    lines = [line.strip() for line in section(body, "接続").splitlines() if line.strip()]
    numbered = [NUMBER.match(line) for line in lines]
    if any(numbered):
        rows = [found.group(1) for found in numbered if found]
    else:
        rows = [line for line in lines if not line.startswith("|")]
    cells = ([cell.strip() for cell in row.split("|")] for row in rows)
    return "\n".join(rule(row) for row in cells if any(row[:2]))


def dojg():
    for bank in sorted(glob.glob(DOJG)):
        for record in json.loads(Path(bank).read_text(encoding="utf-8")):
            body = entry(record)
            yield point(
                "DoJG",
                record[EXPRESSION] or record[HEADWORD],
                section(body, "意味"),
                formation(body),
                # the volume, like "DOJG基本"
                record[VOLUME].removeprefix("DOJG"),
                pairs(f"{section(body, '例文A')}\n{section(body, '例文B')}"),
            )


def merge(sources):
    """One point per pattern, from the first source that has it. Later sources fill the gaps,
    like the JLPT level, which DoJG doesn't have.
    """
    points = {}
    for source in sources:
        for new in source:
            if not new["pattern"]:
                continue
            kept = points.setdefault(new["kana"], new)
            if kept is not new:
                if not JLPT.match(kept["level"]) and JLPT.match(new["level"]):
                    kept["level"] = new["level"]
                for field in ("meaning", "formation"):
                    kept[field] = kept[field] or new[field]
            seen = {ex["jp"] for ex in kept["examples"]}
            # a later source can have the missing translation
            kept["examples"] += [ex for ex in new["examples"] if ex["jp"] not in seen]
    return list(points.values())


def main():
    # the Windows console can't print Japanese by default
    sys.stdout.reconfigure(encoding="utf-8")
    DEST.parent.mkdir(exist_ok=True)
    points = merge([bunpro(), dojg(), hanabira()])
    DEST.write_text(json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")

    counted = {}
    for p in points:
        counted[p["source"]] = counted.get(p["source"], 0) + 1
    for source, n in counted.items():
        print(f"  {source}: {n}")
    print(f"saved {DEST}: {len(points)} grammar points")


if __name__ == "__main__":
    main()
