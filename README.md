# Japanese Anki Card Creator

A local page for making Anki cards from a Japanese word or grammar point: pick the meaning
and examples, check the card, add it.

![A grammar card for によって with two examples](docs/grammar.png)

## Needs

- Anki 24.11 with [AnkiConnect](https://ankiweb.net/shared/info/2055492159), and Anki open
- Python 3.10 or newer, 3.12 tested

## Running

```
py -3.12 start.py
```

Elsewhere `python3 start.py`. Then open <http://127.0.0.1:8000>.

The first run sets up `.venv` and downloads and builds the data, which takes a while. After a
pull, run the same command: it redoes only what the pull changed.

## Using it

**Vocabulary.** Look up a word in kanji, kana or romaji, pick one or more meanings and the
spelling, click a reading to drop its furigana, **Add to deck**. Romaji reads as kana or, for a
loanword, katakana, so kaado finds カード. Examples match any inflection, so 重ねる finds 重ねて.

**Grammar.** Look up a point in Japanese, romaji or English. Each example can take a nuance,
which lands after the translation as `[原因]`. The Japanese explanation and 接続 come from Japanese
learner dictionaries; points that have them are marked 日, and every dictionary's version is a
click away under its field.

**Examples.** **Fixed** puts the same examples on every review, as many as **Show** says.
**Random** puts on a larger set, ten unless the number after **of** says otherwise, and each review
shows **Show** of them, the same on front and back. **None** leaves them off. They are drawn at
random, from the grammar dictionaries in turn and then from Tatoeba; **Draw again** redraws, and
clicking an example adds or drops it. Sentences over 50 characters are never offered.

**Set default** beside the deck makes it the one vocabulary, or grammar, opens on.

The card on the right is drawn with the note type's own template. Anything the dictionaries
lack can be written by hand, and words that never need furigana or have a wrong reading are
set under Preferences.

![A vocabulary card for 重ねる](docs/vocabulary.png)

## Note types

The page adds to two note types of its own, which it creates when it loads and keeps in step with
`app/cards`. Their names and fields are set in `app/anki.py`, and the page reports any field one
lacks.

**Japanese vocabulary**: `Vocabulary-Kanji`, `Vocabulary-Furigana`, `Vocabulary-Kana`,
`Vocabulary-Pos`, `Vocabulary-English`, `Expression`, `Reading`, `Sentence-Kana`,
`Sentence-English`, `Shown`.

**Japanese grammar**: `Grammar`, `Meaning` (Japanese over English), `Sentence_Japanese`,
`Sentence_English` (each with its nuance), `Formation` (Japanese, then English), `Shown`.

Examples stand a blank line apart in every example field, and `Shown` is how many a review draws;
blank shows them all. Furigana is written for Anki's `{{furigana:}}` filter, as
`<b>現[あらわ]</b>れる`. The duplicate check looks at every note with a `Vocabulary-Kanji` or
`Grammar` field, whatever its note type.

## Sources

Grammar points are merged into `data/grammar.json` in this order. The first source to cover a
point describes it; examples and explanations are pooled from all of them.

| Source | Language | Licence |
|---|---|---|
| [Bunpro](https://bunpro.jp/grammar_points) | English | none given |
| Dictionary of Japanese Grammar | English | none given |
| [Hanabira](https://github.com/tristcoil/hanabira.org) | English | MIT |
| [日本語NET](https://nihongokyoshi-net.com) | Japanese | none given |
| [絵でわかる日本語](https://www.edewakaru.com) | Japanese, an entry per usage | none given |
| [日本語の先生](https://nihongonosensei.net) | Japanese | none given |

The Dictionary of Japanese Grammar and the three Japanese sites come as Yomitan dictionaries
from [Grammar-Dictionaries](https://github.com/aiko-tanaka/Grammar-Dictionaries). Words are from
[JMdict](http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz), example sentences from
[Tatoeba](https://tatoeba.org/en/downloads). None of it is committed: `start.py` fetches it.
