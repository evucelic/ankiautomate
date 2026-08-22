"""Assemble data/grammar.json from the three grammar sources.

Hanabira is downloaded here; Bunpro and DoJG are fetched by their own scripts and
folded in when their files are there. Sources are read in order of how well they
describe a point, and a point several of them cover offers all their examples.
"""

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
# A source writes its formation as one marked-up block, a rule to a line.
BREAK = re.compile(r"<br\s*/?>")
# One source's sentences carry the page's ad script along with them.
SCRIPT = re.compile(r"\(adsbygoogle.*", re.S)
# Bunpro writes readings after the word, as 私（わたし）.
READINGS = re.compile(r"（[ぁ-ゖー]+）")
# DoJG numbers its examples, as "(a).　" or "(ks).　".
NUMBERED = re.compile(r"^\([^)]{1,4}\)\.?\s*(.+)")
# Its connection table numbers each rule, in roman or arabic.
NUMBER = re.compile(r"^\((?:[ivx]+|\d+)\)\s*(.*)", re.I)
# DoJG's section headings; any of them ends the one before.
HEADINGS = ("解説", "意味", "例文A", "例文B", "接続")
JLPT = re.compile(r"^N[1-5]$")
# The fields a Yomitan term record uses, of the eight it holds.
HEADWORD, EXPRESSION, CONTENT, VOLUME = 0, 2, 5, 7


def tidy(written):
    """Prose with its line breaks kept and the rest of its padding dropped."""
    lines = TAGS.sub("", BREAK.sub("\n", written)).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def clean(example):
    """One example with its markup, embedded scripts and padding taken off."""
    return {
        side: " ".join(SCRIPT.sub("", TAGS.sub("", example[side])).split())
        for side in ("jp", "en")
    }


def point(source, name, meaning, formation, level, examples):
    """One grammar point in the shape the app reads.

    A title may cover every variant of a point, as "Verbる / Noun + 限り". The
    whole title stays searchable, but only the first variant becomes the pattern,
    which has to be text that really occurs.
    """
    name = grammar.name(name)
    pattern = grammar.pattern(name.split("/")[0])
    examples = [ex for ex in (clean(ex) for ex in examples) if ex["jp"]]
    return {
        "grammar": name,
        "meaning": tidy(meaning),
        "formation": tidy(formation),
        "level": level,
        "pattern": pattern,
        # The pattern read as kana, so きらいがある finds 嫌いがある.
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
    """Bunpro's library, if download_bunpro.py has fetched it."""
    if not BUNPRO.exists():
        return
    for record in json.loads(BUNPRO.read_text(encoding="utf-8")):
        r = record["reviewable"]
        examples = []
        for q in record["questions"]:
            answer = q.get("kanji_answer") or q.get("answer") or ""
            # Questions are cloze; the answer fills the blank back in.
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
    """A DoJG entry's text: one block written under bracketed headings."""
    return "".join(part for part in record[CONTENT] if isinstance(part, str))


def section(body, name):
    """The body under `name`'s heading, up to the next heading."""
    stop = "|".join(rf"\[\s*{other}\s*\]" for other in HEADINGS)
    found = re.search(rf"\[\s*{name}\s*\]\s*(.*?)(?={stop}|\Z)", body, re.S)
    return found.group(1).strip() if found else ""


def pairs(block):
    """DoJG lists a numbered Japanese sentence with its translation beneath."""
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
    """One row of the table: what the point attaches to, then the pattern."""
    attaches = cells[0]
    pattern = cells[1] if len(cells) > 1 else ""
    if not pattern:
        return attaches
    # A second cell in brackets qualifies the first rather than continuing it.
    return f"{attaches} {pattern}" if pattern.startswith("(") else f"{attaches} + {pattern}"


def formation(body):
    """DoJG's connection table, one rule to a line.

    The table numbers each way the point attaches and lists concrete examples
    under it, so only the numbered rows are rules. Where nothing is numbered,
    the rows that fill the first column are.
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
    """DoJG, if download_dojg.py has fetched it."""
    for bank in sorted(glob.glob(DOJG)):
        for record in json.loads(Path(bank).read_text(encoding="utf-8")):
            body = entry(record)
            yield point(
                "DoJG",
                record[EXPRESSION] or record[HEADWORD],
                section(body, "意味"),
                formation(body),
                # The volume the point appears in, as "DOJG基本".
                record[VOLUME].removeprefix("DOJG"),
                pairs(f"{section(body, '例文A')}\n{section(body, '例文B')}"),
            )


def merge(sources):
    """One point per pattern, described by the first source that has it.

    Later sources still fill anything that description lacks: DoJG grades a point
    by the volume it appears in, so its JLPT level comes from whoever knows it.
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
            # A later source may translate an example the first one left bare.
            kept["examples"] += [ex for ex in new["examples"] if ex["jp"] not in seen]
    return list(points.values())


def main():
    # Source names are Japanese; the Windows console default cannot print them.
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
