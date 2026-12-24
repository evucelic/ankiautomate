# Japanese Anki Card Creator

Make Anki cards from a Japanese word or grammar point: pick the meanings and examples, check
the card, add it.

![Making a vocabulary card](docs/demo.gif)

The page is `app/web`, the Telegram bot `app/bot`, and what both use `app/core`.

## Page

Needs Anki with [AnkiConnect](https://ankiweb.net/shared/info/2055492159) open, and Python 3.10
or newer.

```
py -3.12 start.py
```

Elsewhere `python3 start.py`. Then open <http://127.0.0.1:8000>. The first run sets up `.venv`
and builds the data, which takes a while; later runs redo only what a pull changed.

**Vocabulary.** Look a word up in kanji, kana or romaji (kaado finds カード), pick its meanings
and spelling, and click a reading to drop its furigana. Examples match any inflection.

**Grammar.** Look a point up in Japanese, romaji or English. Points marked 日 have a Japanese
explanation from learner dictionaries. An example can take a nuance, shown after its translation
as `[原因]`.

**Examples.** **Fixed** shows the same ones on every review. **Random** shows a few from a larger
set, different each review. **None** leaves them off.

Words that never need furigana, and readings the tokenizer gets wrong, are set under
**Preferences**.

## Telegram bot

Each morning it sends two words: one due, of the cards first studied in the last month, and one
new, of the next in a deck's queue, each from a random one of the decks ticked in `/decks`, and
not one sent in the last two weeks. A grammar card counts as well, found by its pattern's longest
literal part. Each word comes in its own message with a real passage, dated and linked to read in
full, from the news or from a blog. The news goes first; the other button shows the best passage
of the other, and 🔁 the next one. The word is bold, and other words first studied in the last two
weeks are underlined. `/today` picks two other words at once; send it any word to see it in use.
Each day's words and passages are kept in `data/found`, one file a day.

| Button | Where its passages come from |
|---|---|
| 📰 News | what Google News finds, from about five different outlets |
| 📝 Blogs | the most bookmarked pages on [Hatena Bookmark](https://b.hatena.ne.jp), the most liked posts on [note](https://note.com), and the blogs in `BLOGS` in `app/bot/media.py`: [Ameba](https://ameblo.jp), [Hatena Blog](https://hatena.blog), [Hobonichi](https://www.1101.com), [Daily Portal Z](https://dailyportalz.jp), [Omocoro](https://omocoro.jp) and [Saka-navi](https://saka-navi.com) |

To add a blog, add its domain to `BLOGS`; it needs to be one Google News finds with `site:`.

**Anki's sync server** runs beside the bot, for your devices to sync with instead of AnkiWeb. The bot
looks at it every 15 minutes and before each digest, so the words are as fresh as the last sync on any
device. It downloads the collection and never uploads. When reviews it had are gone from the server,
as after an older collection was uploaded over it, it says so and keeps its own copy, in `data/copy`;
delete that folder to accept the server's.
On a device, the custom sync server is `https://sync.eugen-vucelic.from.hr/`, on AnkiDroid 2.16 or
newer and desktop Anki; the server's Anki, in `requirements-bot.txt`, must not be older than a
device's. The first sync of a new device asks which side to keep: **Download**.

Any note type works: the word is found by its field names, as on the page, a note with a field named
for grammar holds a grammar point, and kanji cards are skipped.

**The widget** for a phone's home screen reads https://anki.eugen-vucelic.from.hr/widget: the review
streak, reviews per day for five weeks, and the day's words each with the passage its message shows.
[My portfolio](https://eugen-vucelic.from.hr) reads the same address for the past year's reviews.
Anyone with the url can read it; it holds nothing else.

**The server** runs the image each push to `main` builds, with `compose.yml`, behind an HTTPS proxy
on the `edge` network that forwards the urls to `ankiautomate:8000` and `anki-sync:8080`. `.env`
beside it holds `TELEGRAM_TOKEN`; `TELEGRAM_USER`, your user id (without it the bot answers no one
and logs the id of whoever writes); and `SYNC_USER1`, the line `python3 scripts/sync_user.py <name>`
makes from a password. `DIGEST_HOUR` (8) and `TIMEZONE` (CET) set when the words go out. The tests
run before each build.

## Note types

A card goes into the note type of its deck's newest note. **Fields of …**, under the card, shows
which content fills each of that note type's fields: guessed from their names, and kept once
changed. Word audio comes from JapanesePod101, the source Yomitan uses.

An empty deck gets one of the app's own note types, which it keeps in step with `app/web/cards`.

**Japanese vocabulary**: `Vocabulary-Kanji`, `Vocabulary-Furigana`, `Vocabulary-Kana`,
`Vocabulary-Pos`, `Vocabulary-English`, `Expression`, `Reading`, `Sentence-Kana`,
`Sentence-English`, `Shown`.

**Japanese grammar**: `Grammar`, `Meaning`, `Sentence_Japanese`, `Sentence_English`,
`Formation`, `Shown`.

Examples stand a blank line apart, and `Shown` is how many a review draws; blank shows them all.
Furigana is written for Anki's `{{furigana:}}` filter, as `<b>現[あらわ]</b>れる`.

## Sources

Grammar points are merged in this order. The first source to cover a point describes it;
examples and explanations are pooled from all of them.

| Source | Language | Licence |
|---|---|---|
| [Bunpro](https://bunpro.jp/grammar_points) | English | none given |
| Dictionary of Japanese Grammar | English | none given |
| [Hanabira](https://github.com/tristcoil/hanabira.org) | English | MIT |
| [日本語NET](https://nihongokyoshi-net.com) | Japanese | none given |
| [絵でわかる日本語](https://www.edewakaru.com) | Japanese | none given |
| [日本語の先生](https://nihongonosensei.net) | Japanese | none given |

The Dictionary of Japanese Grammar and the three Japanese sites come as Yomitan dictionaries from
[Grammar-Dictionaries](https://github.com/aiko-tanaka/Grammar-Dictionaries). Words are from
[JMdict](http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz), example sentences from
[Tatoeba](https://tatoeba.org/en/downloads). None of it is committed: `start.py` fetches it.
