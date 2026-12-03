# Japanese Anki Card Creator

A local page for making Anki cards from a Japanese word or grammar point: pick the meaning
and examples, check the card, add it.

![A grammar card for によって with two examples](docs/grammar.png)

## Needs

- Anki 24.11 with [AnkiConnect](https://ankiweb.net/shared/info/2055492159), and Anki open
- Python 3.10 or newer, 3.12 tested
- The two note types under [Note types](#note-types)

## Running

```
py -3.12 start.py
```

Elsewhere `python3 start.py`. Then open <http://127.0.0.1:8000>.

The first run sets up `.venv` and downloads and builds the data, which takes a while. After a
pull, run the same command: it redoes only what the pull changed.

## Using it

**Vocabulary.** Look up a word in kanji, kana or romaji, pick one or more meanings, the spelling
and an example, click a reading to drop its furigana, **Add to deck**. Romaji reads as kana or,
for a loanword, katakana, so kaado finds カード. Examples match any inflection, so 重ねる finds
重ねて.

**Grammar.** Look up a point in Japanese, romaji or English. Pick an example for each use it
has and give each a nuance, which lands after the translation as `[原因]`. The Japanese
explanation and 接続 come from Japanese learner dictionaries; points that have them are marked
日, and every dictionary's version is a click away under its field.

The card on the right is drawn with the note type's own template. Anything the dictionaries
lack can be written by hand, and words that never need furigana or have a wrong reading are
set under Preferences.

![A vocabulary card for 重ねる](docs/vocabulary.png)

## Note types

Their names and fields are set in `app/anki.py`; the page reports any field a note type lacks.

**Core 2000 type beat**: `Optimized-Voc-Index` (next free number), `Vocabulary-Kanji`,
`Vocabulary-Furigana`, `Vocabulary-Kana`, `Vocabulary-English`, `Vocabulary-Pos`, `Expression`,
`Reading`, `Sentence-Kana`, `Sentence-English`, `Notes` (left empty).

**grammar**: `Grammar`, `Meaning` (Japanese over English), `Sentence_Japanese`,
`Sentence_English` (each with its nuance), `Formation` (Japanese, then English).

Furigana is written for Anki's `{{furigana:}}` filter, as `<b>現[あらわ]</b>れる`.

<details>
<summary>Card templates</summary>

Vocabulary front:

```html
<div class="japanese" style="font-size:60px;">{{Vocabulary-Kanji}}</div>

<div style="font-size: 16px; ">{{Vocabulary-Pos}}</div>
<br/><br/><br/><br/><br/>
<div id="example-sentence" class="japanese" style="font-size:40px;">{{Expression}}</div>
```

Vocabulary back:

```html
<div></div>
<div class="japanese" style="font-size:60px;">{{furigana:Vocabulary-Furigana}}</div>

<div style="font-size: 14px; ">{{Vocabulary-Pos}}</div>
 
<hr id=answer>

<div style="font-size: 30px; ">{{Vocabulary-English}}</div>

<div class="japanese" style="font-size: 50px; ">{{furigana:Reading}}</div>
<div style="font-size: 20px; ">{{Sentence-English}}</div>
<!---->

<div style="font-size: 14pt;">
<a class="japanese ios-only" href="mkdaijirin://jp.monokakido.DAIJIRIN/search?text={{Vocabulary-Kanji}}&srcname=Anki&src=anki://">大辞林</a><a class="japanese ios-only" href="mkwisdom2://jp.monokakido.WISDOM2/search?text={{Vocabulary-Kanji}}&srcname=Anki&src=anki://">ウィズダム</a><a class="japanese" href="http://dictionary.goo.ne.jp/srch/thsrs/{{Vocabulary-Kanji}}/m0u/">類語辞典</a><a class="ios-only" href="ebpocket://search?text={{Vocabulary-Kanji}}#anki://">EBPocket</a><a href="http://jisho.org/search/{{Vocabulary-Kanji}}">jisho</a><a href="http://ejje.weblio.jp/content/{{Vocabulary-Kanji}}">weblio</a>
<br/>
<div style="font-size: 10pt;"></div>
```

Grammar front:

```html
<div class="card-content">
  <div class="grammar-badge">Target Grammar</div>
  <div class="grammar-target">{{Grammar}}</div>
  {{#Sentence_Japanese}}
  <div class="sentence-jap">{{furigana:Sentence_Japanese}}</div>
  {{/Sentence_Japanese}}
</div>
```

Grammar back:

```html
{{FrontSide}}
<hr class="divider">
<div class="meaning-box">
  <div class="meaning-title">Meaning</div>
  <div class="meaning-text">{{Meaning}}</div>
</div>
{{#Formation}}
<div class="formation-box">
  <div class="formation-title">Formation</div>
  <div class="formation-text">{{Formation}}</div>
</div>
{{/Formation}}
{{#Sentence_English}}
<div class="sentence-eng">{{Sentence_English}}</div>
{{/Sentence_English}}
```

</details>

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
