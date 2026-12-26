"""Splits Japanese text and adds furigana in Anki's format."""

import re
import threading

from sudachipy import Dictionary, SplitMode

TOKENIZER = Dictionary(dict="core").tokenizer()
# the tokenizer handles one call at a time
LOCK = threading.Lock()

# kanji, and 々, which is outside that range
IDEOGRAPHS = "一-鿿々"
KANJI = re.compile(f"[{IDEOGRAPHS}]+")
# 申し込み to 申, し, 込, み
RUNS = re.compile(f"[{IDEOGRAPHS}]+|[^{IDEOGRAPHS}]+")
# the tokenizer reads numbers digit by digit, 10万 as イチレイマン
NUMBER = re.compile(r"\d{2,}")
DIGITS = "レイ イチ ニ サン ヨン ゴ ロク ナナ ハチ キュウ".split()


def tokens(text, overrides=None):
    """(surface, reading, dictionary form) per word. `overrides` are the readings the user
    corrected.
    """
    overrides = overrides or {}
    out = []
    with LOCK:
        morphemes = TOKENIZER.tokenize(text, SplitMode.C)
    for m in morphemes:
        surface, base = m.surface(), m.dictionary_form()
        kana = m.reading_form()
        if number := NUMBER.match(surface):
            spoken = "".join(DIGITS[int(digit)] for digit in number[0])
            if kana.startswith(spoken):
                kana = number[0] + kana.removeprefix(spoken)
        kana = overrides.get(surface) or overrides.get(base) or kana
        out.append((surface, kana, base))
    return out


def index_forms(text):
    """Compounds and their parts, so 新聞社 is also found as 新聞. Spelling and inflection don't
    matter: 重ねて and かさねる both give 重ねる.
    """
    out = set()
    with LOCK:
        for m in TOKENIZER.tokenize(text, SplitMode.C):
            out.add(m.normalized_form())
            out.update(part.normalized_form() for part in m.split(SplitMode.A))
    return out


def index_form(word):
    """None when it's more than one token."""
    with LOCK:
        found = TOKENIZER.tokenize(word, SplitMode.C)
    return found[0].normalized_form() if len(found) == 1 else None


def hiragana(kana):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in kana)


def markup(surface, kana):
    """Each run of kanji in bold with its reading. If the reading can't be split, as in 熟字訓,
    the whole word gets it.
    """
    runs = RUNS.findall(surface)
    if not kana or not any(KANJI.fullmatch(run) for run in runs):
        return surface

    reading = hiragana(kana)
    out, at = [], 0
    for i, run in enumerate(runs):
        if not KANJI.fullmatch(run):
            # a digit is several kana, so the rest can't be lined up
            if reading[at : at + len(run)] != hiragana(run):
                return f"<b>{surface}[{reading}]</b>"
            out.append(run)
            at += len(run)
            continue
        following = hiragana(runs[i + 1]) if i + 1 < len(runs) else ""
        if not following:
            end = len(reading)
        elif i + 2 == len(runs):
            end = len(reading) - len(following)
        else:
            end = reading.find(following, at + 1)
        if end <= at:
            return f"<b>{surface}[{reading}]</b>"
        out.append(f"<b>{run}[{reading[at:end]}]</b>")
        at = end
    return "".join(out)


def sentence_markup(text, known=(), overrides=None):
    """Words in `known` get no furigana."""
    return "".join(
        surface if surface in known or base in known else markup(surface, kana)
        for surface, kana, base in tokens(text, overrides)
    )


def sentence_kana(text, overrides=None):
    """The whole sentence in kana, also the words in `known`."""
    return "".join(
        hiragana(kana) if KANJI.search(surface) and kana else surface
        for surface, kana, _ in tokens(text, overrides)
    )
