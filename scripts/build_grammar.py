"""Builds data/grammar.json from Hanabira, Bunpro and the Yomitan dictionaries. The best
source for a point describes it, the others add examples.
"""

import glob
import json
import re
import sys
import unicodedata
from pathlib import Path

import httpx

from app.core import furigana
from app.web import grammar

COMMIT = "e52ba79d6f5daf96d552024c084a1fa8dfc2a363"
HANABIRA = (
    "https://raw.githubusercontent.com/tristcoil/hanabira.org/"
    f"{COMMIT}/backend/express/json_data/grammar_ja_JLPT_%s_0001.json"
)
BUNPRO = Path("data/bunpro.json")
YOMITAN = "data/yomitan/%s/term_bank_*.json"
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
LEVEL = re.compile(r"N[0-5]")
JAPANESE = re.compile("[ぁ-ゖァ-ヺ一-鿿]")
KANA = re.compile("[ぁ-ゖァ-ヺ]")
# 〜くらい③（程度） has a name, 〜ように② only a number
USAGE = re.compile(r"[①-⑳]?\s*(?:[(（]([^)）]+)[)）])?\s*$")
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


def point(source, name, meaning, formation, level, examples, usage="", explanation=None):
    """The whole title is searchable, but the pattern is its first variant, because it has to
    occur in real text.
    """
    name = grammar.name(name)
    pattern = grammar.pattern(re.split("[/／]", name)[0])
    examples = [dict(ex, source=source) for ex in map(clean, examples) if ex["jp"]]
    for ex in examples:
        if usage:
            ex["note"] = usage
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
        "explanations": [explanation] if explanation else [],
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


def text(content):
    """Without links."""
    if isinstance(content, str):
        return content.replace("\xa0", " ")
    if isinstance(content, list):
        return "".join(map(text, content))
    return "" if content.get("tag") == "a" else text(content.get("content", ""))


def link(content):
    if isinstance(content, list):
        return next(filter(None, map(link, content)), "")
    if isinstance(content, dict):
        return content.get("href") or link(content.get("content", ""))
    return ""


def entry(record):
    """Headings differ by dictionary."""
    return text(record[CONTENT])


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


def yomitan(folder):
    """Needs download_yomitan.py."""
    for bank in sorted(glob.glob(YOMITAN % folder)):
        yield from json.loads(Path(bank).read_text(encoding="utf-8"))


def dojg():
    for record in yomitan("dojg"):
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


def headed(body, heading):
    """A repeated heading keeps its first text, later ones are related points."""
    parts = re.split(heading, body)
    found = {}
    for name, block in zip(parts[1::2], parts[2::2]):
        found.setdefault(name, block.strip())
    return found


def lines(block):
    return [line.strip() for line in block.splitlines() if line.strip()]


def first_paragraph(block):
    return "\n".join(lines(re.split(r"\n\s*\n", block.strip())[0])) if block.strip() else ""


def japanese(source, record, sections, meaning, detail, examples, english=""):
    body = entry(record)
    name, usage = record[EXPRESSION], ""
    found = USAGE.search(name)
    name, usage = name[: found.start()], found.group(1) or ""
    level = LEVEL.search(unicodedata.normalize("NFKC", body.lstrip().split("\n")[0]))
    formation = "\n".join(lines(sections.get("接続", "")))
    return point(
        source,
        name.lstrip("・"),
        english,
        formation,
        level.group() if level else "",
        examples,
        usage,
        {
            "source": source,
            "usage": usage,
            "meaning": meaning,
            "detail": detail,
            "formation": formation,
            "url": link(record[CONTENT]),
        },
    )


def nihongo_net():
    """[意味] in Japanese, [英訳] in English. Uses the last 例文, earlier ones can belong to a
    related point.
    """
    heading = r"(?m)^\s*\[?\s*(意味|英訳|接続|JLPT レベル|備考|例文)\s*\]?\s*$"
    for record in yomitan("nihongo_kyoushi"):
        body = entry(record)
        sections = headed(body, heading)
        examples = []
        # the English is on the line below
        blocks = re.split(r"(?m)^\s*\[?\s*例文\s*\]?\s*$", body)
        for line in lines(blocks[-1] if len(blocks) > 1 else ""):
            if "adsbygoogle" in line or line.startswith(("類似文型", "関連記事")):
                break
            if JAPANESE.search(line):
                examples.append({"jp": line.lstrip("・"), "en": ""})
            elif examples and not examples[-1]["en"]:
                examples[-1]["en"] = line
        english = lines(sections.get("英訳", "")) or [""]
        yield japanese(
            "日本語NET",
            record,
            sections,
            "\n".join(lines(sections.get("意味", ""))),
            first_paragraph(sections.get("備考", "")),
            examples,
            english[0].strip('"'),
        )


def edewakaru():
    """【意味】 and 【説明】, examples are numbered ① and rephrased after →."""
    heading = r"(?m)^【(接続|意味|例文|説明)】\s*$"
    for record in yomitan("edewakaru"):
        sections = headed(entry(record), heading)
        examples = []
        for chunk in re.split(r"(?m)^[①-⑳]", sections.get("例文", ""))[1:]:
            said = [line for line in lines(chunk) if not line.startswith("→")]
            if said:
                examples.append({"jp": " ".join(said), "en": ""})
        yield japanese(
            "絵でわかる",
            record,
            sections,
            "\n".join(lines(sections.get("意味", ""))),
            first_paragraph(sections.get("説明", "")),
            examples,
        )


def nihongo_no_sensei():
    """意味 mixes Chinese and Japanese, only the Japanese is kept."""
    heading = r"(?m)^(接続|意味|解説|例文|備考)\s*$"
    for record in yomitan("nihongo_no_sensei"):
        sections = headed(entry(record), heading)
        numbered = (re.match(r"（[0-9０-９]+）\s*(.+)", line) for line in lines(sections.get("例文", "")))
        yield japanese(
            "日本語の先生",
            record,
            sections,
            "\n".join(line for line in lines(sections.get("意味", "")) if KANA.search(line)),
            "\n".join(lines(sections.get("解説", ""))),
            [{"jp": found.group(1), "en": ""} for found in numbered if found],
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
            # the same page can be filed under each variant
            known = {(e["url"], e["meaning"]) for e in kept["explanations"]}
            kept["explanations"] += [
                e for e in new["explanations"] if (e["url"], e["meaning"]) not in known
            ]
            seen = {ex["jp"] for ex in kept["examples"]}
            # a later source can have the missing translation
            kept["examples"] += [ex for ex in new["examples"] if ex["jp"] not in seen]
    return list(points.values())


def main():
    # the Windows console can't print Japanese by default
    sys.stdout.reconfigure(encoding="utf-8")
    DEST.parent.mkdir(exist_ok=True)
    points = merge([bunpro(), dojg(), hanabira(), nihongo_net(), edewakaru(), nihongo_no_sensei()])
    DEST.write_text(json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")

    counted = {}
    for p in points:
        counted[p["source"]] = counted.get(p["source"], 0) + 1
    for source, n in counted.items():
        print(f"  {source}: {n}")
    print(f"saved {DEST}: {len(points)} grammar points")


if __name__ == "__main__":
    main()
