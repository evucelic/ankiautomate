"""Tokenize Japanese text and emit Anki furigana markup."""

import re
import threading

from sudachipy import Dictionary, SplitMode

TOKENIZER = Dictionary(dict="core").tokenizer()
# The tokenizer serves one call at a time, and requests arrive on several threads.
LOCK = threading.Lock()

# CJK ideographs, plus the 々 repeat mark, which sits outside the block.
IDEOGRAPHS = "一-鿿々"
KANJI = re.compile(f"[{IDEOGRAPHS}]+")
# Splits a word into alternating stretches of kanji and of everything else:
# 申し込み becomes 申, し, 込, み.
RUNS = re.compile(f"[{IDEOGRAPHS}]+|[^{IDEOGRAPHS}]+")

def tokens(text, overrides=None):
    """Each token as (surface, reading, dictionary form), longest units first.

    `overrides` replaces the tokenizer's reading, keyed by either form, which is
    how a reading the user has corrected reaches the output. The tokenizer
    answers in katakana and an override may be written in either script; both
    reach the fields as hiragana.
    """
    overrides = overrides or {}
    out = []
    with LOCK:
        morphemes = TOKENIZER.tokenize(text, SplitMode.C)
    for m in morphemes:
        surface, base = m.surface(), m.dictionary_form()
        kana = overrides.get(surface) or overrides.get(base) or m.reading_form()
        out.append((surface, kana, base))
    return out


def index_forms(text):
    """Every dictionary form in `text`, compounds and the parts they split into.

    Normalized forms fold inflection and spelling together, so 重ねて, かさねる
    and 重ねる all give 重ねる. The A-mode split keeps 新聞社 findable as 新聞.
    """
    out = set()
    with LOCK:
        for m in TOKENIZER.tokenize(text, SplitMode.C):
            out.add(m.normalized_form())
            out.update(part.normalized_form() for part in m.split(SplitMode.A))
    return out


def index_form(word):
    """The form `word` is indexed under, None when it is more than one token."""
    with LOCK:
        found = TOKENIZER.tokenize(word, SplitMode.C)
    return found[0].normalized_form() if len(found) == 1 else None


def hiragana(kana):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in kana)


def markup(surface, kana):
    """`surface` with each run of kanji bolded and followed by its reading in brackets.

    The reading of a kanji run ends where the kana that follow it turn up in
    `kana`, except for a run at the end of the word, whose kana are matched
    against the end of the reading instead. Anything unalignable, 熟字訓 among
    it, falls back to bracketing the whole word.
    """
    runs = RUNS.findall(surface)
    if not kana or not any(KANJI.fullmatch(run) for run in runs):
        return surface

    reading = hiragana(kana)
    out, at = [], 0
    for i, run in enumerate(runs):
        if not KANJI.fullmatch(run):
            # Digits stand for several kana, so a run that is not in the reading
            # where it is written leaves nothing to align the rest against.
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
            end = reading.find(following, at)
        if end <= at:
            return f"<b>{surface}[{reading}]</b>"
        out.append(f"<b>{run}[{reading[at:end]}]</b>")
        at = end
    return "".join(out)


def sentence_markup(text, known=(), overrides=None):
    """`text` with furigana, except on words in `known`, which stay bare."""
    return "".join(
        surface if surface in known or base in known else markup(surface, kana)
        for surface, kana, base in tokens(text, overrides)
    )


def sentence_kana(text, overrides=None):
    """Reading of `text`, with tokens that have no kanji left as written.

    `known` has no say here: this field spells out the whole sentence.
    """
    return "".join(
        hiragana(kana) if KANJI.search(surface) and kana else surface
        for surface, kana, _ in tokens(text, overrides)
    )
