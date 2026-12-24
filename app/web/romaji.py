"""Romaji typed as a lookup, read as kana."""

import re

ROWS = {
    "": "あいうえお",
    "k": "かきくけこ",
    "g": "がぎぐげご",
    "s": "さしすせそ",
    "z": "ざじずぜぞ",
    "t": "たちつてと",
    "d": "だぢづでど",
    "n": "なにぬねの",
    "h": "はひふへほ",
    "b": "ばびぶべぼ",
    "p": "ぱぴぷぺぽ",
    "m": "まみむめも",
    "r": "らりるれろ",
}
KANA = {consonant + vowel: kana for consonant, row in ROWS.items() for vowel, kana in zip("aiueo", row)}
KANA |= {
    "ya": "や", "yu": "ゆ", "yo": "よ", "wa": "わ", "wo": "を", "n'": "ん",
    "shi": "し", "chi": "ち", "tsu": "つ", "fu": "ふ", "ji": "じ", "-": "ー", " ": "",
}
# Contracted sounds: kya is きゃ, sha しゃ, ja じゃ.
for start, kana in {
    "ky": "き", "gy": "ぎ", "sh": "し", "j": "じ", "ch": "ち", "ny": "に", "hy": "ひ",
    "by": "び", "py": "ぴ", "my": "み", "ry": "り",
}.items():
    for vowel, small in zip("auo", "ゃゅょ"):
        KANA[start + vowel] = kana + small


def kana(text):
    """`text` as hiragana when all of it is romaji, as shinbun is しんぶん; otherwise None.

    A doubled consonant is a small っ, as is the t of tch, and an n that no vowel
    follows is ん.
    """
    text = text.lower()
    out = []
    at = 0
    while at < len(text):
        letter, after = text[at], text[at + 1 : at + 2]
        if (letter == after and letter not in "aiueon") or text.startswith("tch", at):
            out.append("っ")
            at += 1
            continue
        size = next((size for size in (3, 2, 1) if text[at : at + size] in KANA), 0)
        if size:
            out.append(KANA[text[at : at + size]])
            at += size
        elif letter == "n" and (not after or after not in "aiueoy"):
            out.append("ん")
            at += 1
        else:
            return None
    return "".join(out) or None


def spellings(text):
    """What romaji `text` may stand for: hiragana, then a loanword's katakana with each
    doubled vowel a ー, so koohii is also コーヒー. Empty when `text` is not romaji.
    """
    hiragana = kana(text)
    if not hiragana:
        return []
    loanword = kana(re.sub(r"([aiueo])\1", r"\1-", text.lower()))
    return [hiragana, "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in loanword)]
