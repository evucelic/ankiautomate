# Japanese Anki Card Creator

A local page that turns a Japanese word or grammar point into a filled note in whichever
deck you pick.

## Works with

- **Anki 24.11** and the **AnkiConnect** add-on, code `2055492159`, listens on `127.0.0.1:8765`.
- A **Core 2000-style note type** for words and a **`grammar`** one for grammar points, both
  written out below.
- **Python 3.12** - anything >= 3.10 should work.
- Anki open.

Tested against fastapi 0.141.1, uvicorn 0.52.1, httpx 0.28.1, SudachiPy 0.6.11,
SudachiDict-core 20260723 and playwright 1.62.0.

## Setup

```
py -3.12 -m venv .venv
.venv\Scripts\python scripts\setup.py
```

Elsewhere, `python3 -m venv .venv` and `.venv/bin/python scripts/setup.py`.

That installs the dependencies and a Chromium for Playwright, downloads JMdict, the
Tatoeba jpn-eng sentence pairs and the grammar sources below, and builds `data/jp.db`.
Expect it to take a while: the Bunpro step alone walks a few hundred pages.

Run the same command again after pulling a new version: `data/versions.json` records
what each data file was built with, so only steps whose output changed shape are redone.

## Running

From the repo root:

```
.venv\Scripts\uvicorn app.main:app
```

Then open <http://127.0.0.1:8000>

With Anki closed the page still loads and says AnkiConnect is unreachable. `/api/health`
reports the same thing, along with any field either note type turns out to be missing.

## The vocabulary note type

A Core 2000 derivative, named in `app/anki.py`. Eleven fields, of which `Notes` is left empty:

| # | Field | Filled with |
|---|---|---|
| 0 | `Optimized-Voc-Index` | highest index the note type uses, plus one |
| 1 | `Vocabulary-Kanji` | the entry's written form |
| 2 | `Vocabulary-Furigana` | written form and reading, as furigana markup |
| 3 | `Vocabulary-Kana` | the entry's reading |
| 4 | `Vocabulary-English` | one sense as it stands, several numbered onto lines with `<br>` |
| 5 | `Vocabulary-Pos` | the chosen senses' parts of speech, shortened and merged |
| 6 | `Expression` | the example sentence |
| 7 | `Reading` | the sentence, token by token, as furigana markup |
| 8 | `Sentence-Kana` | the sentence in kana |
| 9 | `Sentence-English` | the sentence's translation |
| 10 | `Notes` | |


One card, `Recognition`. Front:

```html
<div class="japanese" style="font-size:60px;">{{Vocabulary-Kanji}}</div>

<div style="font-size: 16px; ">{{Vocabulary-Pos}}</div>
<br/><br/><br/><br/><br/>
<div id="example-sentence" class="japanese" style="font-size:40px;">{{Expression}}</div>
```

Back:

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

Those two `{{furigana:}}` filters are what the markup is written for: each run of kanji is
bolded and followed by its reading in brackets, okurigana outside `<b>現[あらわ]</b>れる`.
The `<b>` is both the separator Anki's filter needs before a bracketed reading and the
styling the card shows. `Sentence-Kana` is filled but this card does not display it.

## Using it

The **Note type** dropdown in the header picks the flow: vocabulary or grammar cards.

Type a word and look it up, pick a meaning or several of one entry, pick the spelling the card
teaches, pick an example sentence or press **No example**, correct anything in the card by
clicking a reading above the `Reading` field, **Add to deck**.

Examples match the word in any inflection or spelling, so 重ねる finds 重ねて and かさねる finds
the same sentences. A word JMdict does not have, or a form it does not list, goes in under
**Write it myself** and joins the flow at the example step.

## Grammar cards

The grammar flow searches the grammar points in `data/grammar.json` by Japanese (てしまう)
or by meaning ("regret"); the query and the points also meet as kana, so きらいがある finds
嫌いがある. Picking a point offers its own curated examples first, sure to use the
grammar, then Tatoeba sentences matching the point's literal pattern, which the query box
holds for editing. A Tatoeba match is literal, so check it really uses the grammar and not
the same characters by coincidence. A point the database does not have goes in under
**Write it myself**, same as a word.

### Grammar sources

`scripts/build_grammar.py` assembles `data/grammar.json` from three sources, all of them
English. Each point carries the source it came from, shown as a tag beside it.

Sources are read in the order below, chosen by how well each describes a point. One that
several of them cover is described by the first, which fills whatever it lacks from the
rest: DoJG grades a point by the volume it appears in, so the JLPT level comes from
whichever source knows it. Examples are pooled from all three, so 〜てしまう offers far
more than any one source lists.

| Source | Fetched by | Licence |
|---|---|---|
| Bunpro | `download_bunpro.py` | public library, no licence given |
| DoJG | `download_dojg.py` | no licence given |
| Hanabira | `build_grammar.py` itself | MIT |

DoJG is a Yomitan packaging of the Dictionary of Japanese Grammar, taken from
[Grammar-Dictionaries](https://github.com/aiko-tanaka/Grammar-Dictionaries). Neither it nor
Bunpro states a licence, so neither is committed; `data/` is gitignored and both are fetched
on the machine that needs them.

`download_bunpro.py` walks the public library one point at a time and takes several minutes.
It is the slow step in a fresh setup.

### The grammar note type

Named `grammar` in `app/anki.py`, as is its deck. Five fields:

| # | Field | Filled with |
|---|---|---|
| 0 | `Grammar` | the point's name |
| 1 | `Meaning` | what it means, in English |
| 2 | `Sentence_Japanese` | the example sentence, as furigana markup |
| 3 | `Sentence_English` | its translation |
| 4 | `Formation` | what the point attaches to, a rule to a line |

One card, `Card 1`. Front:

```html
<div class="card-content">
  <div class="grammar-badge">Target Grammar</div>
  <div class="grammar-target">{{Grammar}}</div>

  {{#Sentence_Japanese}}
  <div class="sentence-jap">
    {{furigana:Sentence_Japanese}}
  </div>
  {{/Sentence_Japanese}}
</div>
```

Back:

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

`{{furigana:Sentence_Japanese}}` reads the same markup the vocabulary card's `Reading` field
uses. The three sections are wrapped in field conditionals, so a card made without an example,
or a point whose source lists no formation, still renders.

## Preferences

You can override words you want to skip furigana for, or if the tokenizer gets the furigana wrong. They are kept in `data/user.db` and
edited from the panels at the foot of the page. `build_db.py` rebuilds `jp.db` alone, so
those survive a rebuild.

## Data
- JMdict, <http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz>.
- Tatoeba jpn-eng sentence pairs, <https://tatoeba.org/en/downloads>.
- Grammar points from Hanabira (<https://hanabira.org>), MIT-licensed, fetched from
  <https://github.com/tristcoil/hanabira.org>.
- Grammar points and examples from Bunpro's public library, <https://bunpro.jp/grammar_points>.
- The Dictionary of Japanese Grammar, as packaged for Yomitan by
  <https://github.com/aiko-tanaka/Grammar-Dictionaries>.
