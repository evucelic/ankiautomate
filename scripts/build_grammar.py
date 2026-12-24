"""Assemble data/grammar.json from the grammar sources.

Hanabira is downloaded here; Bunpro and the Yomitan dictionaries are fetched by
their own scripts and folded in when their files are there. Sources are read in
order of how well they describe a point, and a point several of them cover offers
all their examples and Japanese explanations.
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
LEVEL = re.compile(r"N[0-5]")
JAPANESE = re.compile("[ぁ-ゖァ-ヺ一-鿿]")
KANA = re.compile("[ぁ-ゖァ-ヺ]")
# A usage named after the point, as 〜くらい③（程度）; the number alone, as 〜ように②.
USAGE = re.compile(r"[①-⑳]?\s*(?:[(（]([^)）]+)[)）])?\s*$")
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


def point(source, name, meaning, formation, level, examples, usage="", explanation=None):
    """One grammar point in the shape the app reads.

    A title may cover every variant of a point, as "Verbる / Noun + 限り". The
    whole title stays searchable, but only the first variant becomes the pattern,
    which has to be text that really occurs.

    Examples remember their source, and the `usage` their entry is about becomes
    each one's nuance. `explanation` is the source's own Japanese account of it.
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
        # The pattern read as kana, so きらいがある finds 嫌いがある.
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


def text(content):
    """Structured content as plain text, its links left out."""
    if isinstance(content, str):
        return content.replace("\xa0", " ")
    if isinstance(content, list):
        return "".join(map(text, content))
    return "" if content.get("tag") == "a" else text(content.get("content", ""))


def link(content):
    """The first link in structured content."""
    if isinstance(content, list):
        return next(filter(None, map(link, content)), "")
    if isinstance(content, dict):
        return content.get("href") or link(content.get("content", ""))
    return ""


def entry(record):
    """An entry's text, written under headings that vary by dictionary."""
    return text(record[CONTENT])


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


def yomitan(folder):
    """A Yomitan dictionary's records, if download_yomitan.py has fetched it."""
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
            # The volume the point appears in, as "DOJG基本".
            record[VOLUME].removeprefix("DOJG"),
            pairs(f"{section(body, '例文A')}\n{section(body, '例文B')}"),
        )


def headed(body, heading):
    """`body` split at the lines `heading` matches, as {heading: text under it}.

    A heading that repeats keeps the text under its first occurrence; later ones
    head lists of related points.
    """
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
    """A point from one of the Japanese-language dictionaries."""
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
    """日本語NET: [意味] in Japanese, [英訳] in English, examples a line each.

    A page may quote a related point's 例文 before its own, so its examples are
    the ones under the last such heading.
    """
    heading = r"(?m)^\s*\[?\s*(意味|英訳|接続|JLPT レベル|備考|例文)\s*\]?\s*$"
    for record in yomitan("nihongo_kyoushi"):
        body = entry(record)
        sections = headed(body, heading)
        examples = []
        # Translated examples put the English on the line under the Japanese.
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
    """絵でわかる日本語: 【意味】 and 【説明】, examples numbered ① and rephrased after →."""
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
    """日本語の先生: 意味 mixes Chinese with Japanese, of which only the Japanese is kept."""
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
            # A dictionary may file one page under each of its variants.
            known = {(e["url"], e["meaning"]) for e in kept["explanations"]}
            kept["explanations"] += [
                e for e in new["explanations"] if (e["url"], e["meaning"]) not in known
            ]
            seen = {ex["jp"] for ex in kept["examples"]}
            # A later source may translate an example the first one left bare.
            kept["examples"] += [ex for ex in new["examples"] if ex["jp"] not in seen]
    return list(points.values())


def main():
    # Source names are Japanese; the Windows console default cannot print them.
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
