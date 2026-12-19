"""The words Anki has in play, from the add-on's latest snapshot, and the best real
passage for each."""

import html
import json
import math
import re
from pathlib import Path

from sudachipy import SplitMode

from app import anki, furigana, notetypes

SNAPSHOT = Path("data/anki.json")
# Each kind of word the add-on sends, how many go in a digest, and its heading. "recent",
# the words first studied in the last two weeks, is marked wherever a passage uses them.
KINDS = (
    ("missed", 4, "Missed"),
    ("learned", 3, "Just learned"),
    ("due", 2, "Due"),
    ("next", 2, "Coming up"),
)
TOTAL = 8
# The add-on sends at most this many cards of a kind, and a field at most this long, as
# addon/cards.py sends them.
CARDS, FIELD = 200, 200
# How many of a unit make one step of popularity, and how much a passage from there is
# worth: articles (bookmarked or hearted) first, then posts.
SCALE = {"likes": 10, "bookmarks": 10, "hearts": 10}
WEIGHT = {"likes": 0.8, "bookmarks": 1, "hearts": 0.9}
# A passage this long reads as a piece of writing; a shorter one counts for less.
FULL = 120
# Politics ranks low, as the posts about it argue more than they show the word.
POLITICS = re.compile("総理|首相|政権|内閣|政党|与党|野党|議員|自民|立憲|維新|公明|共産党|国民民主|参政党|れいわ|トランプ")


def checked(snapshot):
    """`snapshot` if it has the shape the add-on sends, else ValueError: {"synced": time,
    "cards": {kind: [{field name: value}]}}."""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("synced"), (int, float)):
        raise ValueError("not a snapshot")
    cards = snapshot.get("cards")
    if not isinstance(cards, dict) or not set(cards) <= {kind for kind, _, _ in KINDS} | {"recent"}:
        raise ValueError("unknown kinds of cards")
    for found in cards.values():
        if not isinstance(found, list) or len(found) > CARDS or not all(map(well_formed, found)):
            raise ValueError("malformed cards")
    return snapshot


def well_formed(fields):
    return isinstance(fields, dict) and all(
        isinstance(k, str) and isinstance(v, str) and len(v) <= FIELD for k, v in fields.items()
    )


def save(snapshot):
    temporary = SNAPSHOT.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    temporary.replace(SNAPSHOT)


def load():
    """The latest snapshot, None before the add-on has sent one."""
    return json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.exists() else None


def clean(value):
    """A field's text without markup, on one line."""
    return " ".join(html.unescape(re.sub(r"<br\s*/?>|<[^>]+>", " ", value)).split())


def bare(word):
    """A word without its furigana brackets, 現[あらわ]れる as 現れる."""
    return re.sub(r"\[[^\]]*\]|\s", "", word)


def note_fields(card):
    """The card's content by the app's vocabulary names, guessed from its field names."""
    guessed = notetypes.guess(anki.VOCAB, list(card))
    out = {}
    for field, value in card.items():
        if guessed[field] and guessed[field] not in out and clean(value):
            out[guessed[field]] = clean(value)
    return out


def word_of(card):
    """The card's word, "" for none or a lone character, which is a kanji card's."""
    word = bare(note_fields(card).get("Vocabulary-Kanji", ""))
    return word if len(word) > 1 else ""


def words(snapshot):
    """Up to TOTAL words as {word, kind, reading, meaning}, the more urgent kinds first."""
    found, seen = [], set()
    for kind, limit, _ in KINDS:
        taken = 0
        # Words in kana alone, ところ or やる, turn up in any text, so a word in kanji goes first.
        cards = sorted(snapshot["cards"].get(kind, []), key=lambda c: not furigana.KANJI.search(word_of(c)))
        for card in cards:
            word = word_of(card)
            if taken == limit or len(found) == TOTAL:
                break
            if word and word not in seen:
                seen.add(word)
                taken += 1
                mapped = note_fields(card)
                found.append({"word": word, "kind": kind, "reading": mapped.get("Vocabulary-Kana", ""),
                              "meaning": mapped.get("Vocabulary-English", "")})
    return found


def form(word):
    """What a word is matched by in a passage: its dictionary form, or itself when it is
    more than one token."""
    return furigana.index_form(word) or word


def recent(snapshot):
    """The forms of the words first studied in the last two weeks."""
    return {form(word) for word in map(word_of, snapshot["cards"].get("recent", [])) if word}


def ranked(word, contexts, others=frozenset()):
    """`contexts` best first, one per page: popular, substantial, apolitical, holding
    more of the `others`, the forms of other words being studied."""
    def score(c):
        whole = len(c.passage) >= FULL and not c.passage.endswith(("...", "…"))
        fit = (1 if whole else 0.6) * (0.5 if POLITICS.search(c.passage) else 1)
        extra = 0.5 * len((others - {form(word)}) & furigana.index_forms(c.passage))
        return math.log10(1 + c.votes / SCALE[c.unit]) * WEIGHT[c.unit] * fit + extra
    best = {}
    for c in sorted(contexts, key=score, reverse=True):
        best.setdefault(c.url, c)
    return list(best.values())


def marked(word, passage, others=frozenset()):
    """`passage` as Telegram HTML, each use of `word` in bold and of the `others` underlined."""
    own = furigana.index_form(word)
    out = []
    with furigana.LOCK:
        morphemes = list(furigana.TOKENIZER.tokenize(passage, SplitMode.C))
    for m in morphemes:
        forms = {m.normalized_form(), *(p.normalized_form() for p in m.split(SplitMode.A))}
        surface = html.escape(m.surface())
        out.append(f"<b>{surface}</b>" if own in forms else f"<u>{surface}</u>" if forms & others else surface)
    text = "".join(out)
    return text if own else text.replace(html.escape(word), f"<b>{html.escape(word)}</b>")
