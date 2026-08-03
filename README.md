# Japanese Anki Card Creator

A local page that turns a Japanese word into a filled note in whichever deck you pick.

## Works with

- **Anki 24.11** and the **AnkiConnect** add-on, code `2055492159`, configured as it ships:
  it listens on `127.0.0.1:8765`.
- A **Core 2000-style note type**, written out below.
- **Python 3.12** — 3.10 is the floor.
- Anki open, on the same machine. AnkiConnect binds loopback, so a server running in WSL or
  on another box cannot reach it.

Tested against fastapi 0.141.1, uvicorn 0.52.1, httpx 0.28.1, SudachiPy 0.6.11,
SudachiDict-core 20260723 and playwright 1.62.0.

## Setup

```
py -3.12 -m venv .venv
.venv\Scripts\python scripts\setup.py
```

Elsewhere, `python3 -m venv .venv` and `.venv/bin/python scripts/setup.py`.

That installs the dependencies and a Chromium for Playwright, downloads JMdict and the
Tatoeba jpn-eng sentence pairs, and builds `data/jp.db` from them. A few minutes, and about
180 MB under `data/`. Each step is skipped when its output is already there, so re-running it
is cheap.

The browser is for Tatoeba: its export is an async job tied to a browser session, so
`scripts/download_tatoeba.py` drives the download page.

## Running

From the repo root:

```
.venv\Scripts\uvicorn app.main:app
```

Then open <http://127.0.0.1:8000>. The root matters — `data/jp.db`, `data/user.db` and
`app/static` are relative paths. Add `--reload` while editing.

With Anki closed the page still loads and says AnkiConnect is unreachable. `/api/health`
reports the same thing, along with any field the note type turns out to be missing.

## The note type

A Core 2000 derivative, named in `app/anki.py`. It has to be in your collection already; it
arrives with an AnkiWeb sync. Eleven fields, of which `Notes` is left empty:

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

`Optimized-Voc-Index` is the first field, and Anki reads a note whose first field is blank as
empty and refuses it, so `add_note` allocates it rather than the form. The four sentence
fields may come in empty — a word worth a card does not always have a sentence worth pairing
with it.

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
bolded and followed by its reading in brackets, okurigana outside — `<b>現[あらわ]</b>れる`.
The `<b>` is both the separator Anki's filter needs before a bracketed reading and the
styling the card shows. `Sentence-Kana` is filled but this card does not display it.

## Using it

Type a word and look it up, pick a meaning or several of one entry, pick an example sentence
or press **No example**, correct anything in the card — clicking a reading above the
`Reading` field drops it — and **Add to deck**.

## Preferences

Words you read unaided and readings the tokenizer gets wrong are kept in `data/user.db` and
edited from the panels at the foot of the page. `build_db.py` rebuilds `jp.db` alone, so
those survive a rebuild.

## Data

`data/` is built, not committed; `scripts/setup.py` reproduces it.

- JMdict, <http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz>.
- Tatoeba jpn-eng sentence pairs, <https://tatoeba.org/en/downloads>.
