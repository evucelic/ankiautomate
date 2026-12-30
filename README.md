# ankiautomate

Makes Japanese Anki cards from a word or a grammar point, with a Telegram bot that shows the words in real use.

## Cards

Type a word or a grammar point, pick the meanings and example sentences, and add the card. Furigana is filled in, and words get audio. With several sentences on a card, each review picks from them at random.

![Making a card](docs/demo.gif)

## Telegram bot

Two words from Anki every morning, one due and one new, each in a passage from the news or a blog. Tap to reveal the reading and meaning, or use the buttons for another passage. Words marked Hard in Anki come up more often. Passages marked as read are kept, by month. Any word sent to the bot comes back in real sentences.

<img src="docs/bot.gif" alt="Two words of the day in the Telegram bot" width="460">

## Phone widget

The current streak, five weeks of reviews, the two words of the day and words marked Hard.

<img src="docs/widget.png" alt="The phone widget" width="300">

## Setup

Needs Python 3.10+ and Anki running with [AnkiConnect](https://ankiweb.net/shared/info/2055492159).

```
python start.py
```

Then open http://127.0.0.1:8000. The first run downloads the dictionaries and takes a while.

## Sources

- Words: [JMdict](https://www.edrdg.org/jmdict/j_jmdict.html)
- Example sentences: [Tatoeba](https://tatoeba.org)
- Grammar: [Bunpro](https://bunpro.jp/grammar_points), [Hanabira](https://github.com/tristcoil/hanabira.org), [Grammar-Dictionaries](https://github.com/aiko-tanaka/Grammar-Dictionaries)
- Audio: JapanesePod101
