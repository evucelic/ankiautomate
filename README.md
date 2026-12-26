# ankiautomate

Small app for making Japanese Anki cards. Type a word or a grammar point, pick the meanings and example sentences, and it adds the card with furigana and audio.

![Making a card](docs/demo.gif)

There's also a Telegram bot that sends me two words from my decks every morning, each with a passage from the news or a blog. The reading and meaning stay hidden until I tap them, and the buttons switch to another passage.

<img src="docs/bot.gif" alt="The bot's words for the day" width="460">

## Running it

You need Python 3.10+ and Anki open with [AnkiConnect](https://ankiweb.net/shared/info/2055492159).

```
python start.py
```

Then open http://127.0.0.1:8000. The first run downloads the dictionaries, so it takes a while.

## Sources

- words: [JMdict](https://www.edrdg.org/jmdict/j_jmdict.html)
- example sentences: [Tatoeba](https://tatoeba.org)
- grammar: [Bunpro](https://bunpro.jp/grammar_points), [Hanabira](https://github.com/tristcoil/hanabira.org), [Grammar-Dictionaries](https://github.com/aiko-tanaka/Grammar-Dictionaries)
- audio: JapanesePod101
