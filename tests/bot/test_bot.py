import asyncio
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from app.bot import main as bot, media, reads, today
from app.bot.media import Context


@pytest.fixture(autouse=True)
def read(tmp_path, monkeypatch):
    monkeypatch.setattr(reads, "READ", tmp_path / "read.json")


def context(passage, votes, unit="blogs"):
    return Context(passage, "note", "", f"https://example.com/{passage}", votes, unit, "2026-12-03")


def word(contexts, source="blogs", at=None):
    return {"word": "怠る", "kind": "due", "deck": "Takoboto", "reading": "おこたる", "meaning": "to neglect",
            "contexts": contexts, "source": source, "at": at or {}, "id": "2026-12-19T080000:0"}


def test_a_words_message_hides_its_gloss_on_a_line_of_its_own_above_the_dated_passage():
    text, keyboard = bot.entry(word([context("確認を怠った。", 5), context("点検を怠った。", 3)], at={"blogs": 1}))
    assert text == (
        "<b>怠る</b> · <i>Due · Takoboto</i>\n<tg-spoiler>おこたる · to neglect</tg-spoiler>\n\n"
        "<blockquote>点検を<b>怠っ</b>た。</blockquote>\n"
        '<a href="https://example.com/点検を怠った。">note</a> · ♥3 · 3 Dec 2026'
    )
    assert [[b.text for b in row] for row in keyboard.inline_keyboard] == [["🔁 Blogs", "▫️ Read"]]


def test_each_other_source_gets_a_button_and_the_one_shown_only_while_it_has_another():
    one_each = word([context("確認を怠った。", None, "news"), context("点検を怠った。", 3)], source="news")
    _, keyboard = bot.entry(one_each)
    assert [b.callback_data for b in keyboard.inline_keyboard[0]] == ["blogs:2026-12-19T080000:0", "read:2026-12-19T080000:0"]
    two_news = word([*one_each["contexts"], context("報告を怠った。", None, "news")], source="news")
    _, keyboard = bot.entry(two_news)
    assert [b.text for b in keyboard.inline_keyboard[0]] == ["🔁 News", "📝 Blogs", "▫️ Read"]


def test_a_word_not_found_in_use_has_no_button():
    assert bot.entry(word([], source="")) == (
        "<b>怠る</b> · <i>Due · Takoboto</i>\n<tg-spoiler>おこたる · to neglect</tg-spoiler>\n\n<i>Not found in use yet.</i>", None)


def test_the_digest_says_how_old_its_words_are():
    assert bot.heading(0) == "<b>Today's words</b>\n<i>Anki as of 01 Jan 01:00, sync your devices for fresher words</i>"


CARDS = [{"deck": deck, "fields": {"Japanese": w}} for w, deck in (("怠る", "Takoboto"), ("補償", "Takoboto"), ("給付", "N3"))]


@pytest.fixture
def found(tmp_path, monkeypatch):
    monkeypatch.setattr(today, "FOUND", tmp_path / "found")
    return today.FOUND


def test_a_word_picked_lately_is_passed_over_and_one_not_found_in_use_tried_after(found, monkeypatch):
    today.save({"words": [{"word": "怠る"}]}, found / "2026-12-19.json")
    passages = {"給付": [context("給付金を受け取った。", 3), context("給付が決まった。", None, "news")]}
    monkeypatch.setattr(media, "contexts", lambda w: passages.get(w, []))
    picked = bot.pick({"cards": {"due": CARDS}}, "due", None, set())
    assert (picked["word"], picked["deck"], picked["source"]) == ("給付", "N3", "news")
    assert [c.unit for c in picked["contexts"]] == ["news", "blogs"]


def test_with_nothing_found_in_use_the_first_card_tried_is_taken(found, monkeypatch):
    monkeypatch.setattr(media, "contexts", lambda w: [])
    picked = bot.pick({"cards": {"due": CARDS}}, "due", ["N3"], set())
    assert (picked["word"], picked["contexts"], picked["missed"]) == ("給付", [], [])


@pytest.mark.parametrize("share, word", [(1, "補完"), (0, "給付")])
def test_a_due_word_comes_from_the_hard_ones_or_the_others(found, monkeypatch, share, word):
    monkeypatch.setattr(bot, "HARD", share)
    monkeypatch.setattr(media, "contexts", lambda w: [context(f"{w}を見た。", 3)])
    marked = {"deck": "N3", "answers": [0, 4, 0, 0], "fields": {"Japanese": "補完"}}
    snapshot = {"cards": {"hard": [marked], "due": CARDS[2:]}}
    assert bot.pick(snapshot, "due", None, set())["word"] == word
    # the other pool when this one has nothing fresh
    today.save({"words": [{"word": word}]}, found / "2026-12-19.json")
    assert bot.pick(snapshot, "due", None, set())["word"] == ({"補完", "給付"} - {word}).pop()


def test_the_methodology_gives_the_answers_the_odds_and_the_words_without_an_article(found, monkeypatch):
    monkeypatch.setattr(bot.random, "random", lambda: 0)
    monkeypatch.setattr(today, "shuffled", lambda items: items)
    monkeypatch.setattr(media, "contexts", lambda w: [context("補完した。", 3)] if w == "補完" else [])
    marked = [{"deck": deck, "answers": answers, "fields": {"Japanese": w}}
              for w, deck, answers in (("象徴", "N3", [0, 1, 0, 0]), ("補完", "N3", [0, 2, 40, 0]), ("贔屓", "Core", [0, 8, 0, 0]))]
    item = bot.pick({"cards": {"hard": marked, "due": CARDS}}, "due", None, set())
    # two of the three words are in N3, and Hard gives 補完 three of its five chances
    assert bot.reason(item).splitlines()[1:] == [
        "Hard 2 · Good 40", "Hard words 2/3 × deck 2/3 × word 3/5 = 26.7%", "Skipped, no article: 象徴"]
    # the only pool with words is certain
    item = bot.pick({"cards": {"hard": marked}}, "due", None, set())
    assert bot.reason(item).splitlines()[2] == "deck 2/3 × word 3/5 = 40.0%"


def tap(data, user=bot.USER):
    """What the bot then shows, or answers."""
    out = []

    async def answer(text=None):
        out.append(text)

    async def edit_message_text(text, *_, reply_markup, **__):
        out.append([b.text for b in reply_markup.inline_keyboard[0]])

    query = SimpleNamespace(data=data, from_user=SimpleNamespace(id=user), message=SimpleNamespace(message_id=1), answer=answer)
    handler = bot.turn if data.startswith("month:") else bot.press
    asyncio.run(handler(SimpleNamespace(callback_query=query), SimpleNamespace(bot=SimpleNamespace(edit_message_text=edit_message_text))))
    return out[0]


def test_read_keeps_the_passage_shown_and_a_second_tap_takes_it_out_on_an_older_list_too(found):
    today.save({"words": [word([context("確認を怠った。", 5), context("点検を怠った。", 3)])], "others": []}, found / "2026-12-19T080000.json")
    today.save({"words": []}, found / "2026-12-20T080000.json")
    assert tap("read:2026-12-19T080000:0") == ["🔁 Blogs", "✅ Read"]
    assert [(e["word"], e["passage"]) for e in reads.load()] == [("怠る", "確認を怠った。")]
    assert tap("blogs:2026-12-19T080000:0") == ["🔁 Blogs", "▫️ Read"]
    assert tap("blogs:2026-12-19T080000:0") == ["🔁 Blogs", "✅ Read"]
    assert tap("read:2026-12-19T080000:0") == ["🔁 Blogs", "▫️ Read"]
    assert reads.load() == []


@pytest.mark.parametrize("data, user", [("read:2026-12-19T080000:0", bot.USER + 1), ("read:2026-12-01T080000:0", bot.USER), ("news", bot.USER)])
def test_a_stranger_or_a_button_without_its_list_changes_nothing(found, data, user):
    today.save({"words": [word([context("確認を怠った。", 5)])], "others": []}, found / "2026-12-19T080000.json")
    assert tap(data, user) == "That list is old."
    assert reads.load() == []


def test_a_months_history_has_its_totals_the_latest_first_and_the_months_around_it(monkeypatch):
    monkeypatch.setattr(reads, "LISTED", 2)
    for i, (when, unit) in enumerate((("2026-10-02", "news"), ("2026-12-01", "news"), ("2026-12-02", "blogs"), ("2026-12-30", "news"), ("2027-01-01", "news"))):
        reads.toggle(bot.summary(word([context(f"{i}", 5, unit)], source=unit)), f"{when}T08:00:00+01:00")
    text, keyboard = bot.month_page("2026-12")
    assert text == (
        "<b>December 2026</b>\n<i>3 read · News 2, Blogs 1</i>\n\n"
        '30 · 怠る · <a href="https://example.com/3">note</a>\n2 · 怠る · <a href="https://example.com/2">note</a>\n<i>and 1 earlier</i>')
    assert [(b.text, b.callback_data) for b in keyboard.inline_keyboard[0]] == [("‹ October", "month:2026-10"), ("January ›", "month:2027-01")]
    assert tap("month:2026-10") == ["December ›"]


def test_a_days_file_keeps_the_passage_each_message_shows(found):
    today.save({"words": [word([context("確認を怠った。", 5), context("点検を怠った。", 3)], at={"blogs": 1})]},
               found / "2026-12-19.json")
    first, = [item for item in bot.day(found / "2026-12-19.json")["words"]]
    assert bot.current(first).passage == "点検を怠った。"


@pytest.fixture
def widget(tmp_path, monkeypatch, found):
    monkeypatch.setattr(today, "SNAPSHOT", tmp_path / "anki.json")
    monkeypatch.setattr(today, "DECKS", tmp_path / "decks.json")
    server = ThreadingHTTPServer(("127.0.0.1", 0), bot.Widget)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/widget"
    server.shutdown()


def get(url):
    try:
        with urllib.request.urlopen(url) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as e:
        return e.code, None


REVIEWS = [0] * (today.DAYS - 4) + [5, 0, 2, 9]
STATS = {"cutoff": 2_000_000_000, "reviews": REVIEWS, "added": [0] * (today.DAYS - 1) + [3]}
RECENT = [{"deck": "Takoboto", "fields": {"Japanese": "怠る"}}]
HARD = [{"deck": "N3", "answers": [0, 4, 0, 0], "fields": {"Japanese": "補完", "Reading": "ほかん", "Meaning": "completion"}}]
SNAPSHOT = {"synced": 1, "cards": {"recent": RECENT, "hard": HARD}, "stats": STATS}


def test_the_widget_gets_the_streak_and_the_last_days_words(widget, found):
    assert get(widget) == (200, {"synced": None, "streak": 0, "reviews_today": 0, "added_today": 0,
                                 "days": [0] * bot.SHOWN, "year": {"reviews": [0] * today.DAYS, "added": 0}, "words": [], "again": []})
    today.save(SNAPSHOT, today.SNAPSHOT)
    today.save({"words": [word([], source="")]}, found / "2026-12-18.json")
    today.save({"words": [word([context("確認を怠った。", 5)])]}, found / "2026-12-19.json")
    status, board = get(widget)
    assert (status, board["streak"], board["reviews_today"], board["added_today"]) == (200, 2, 9, 3)
    assert board["days"] == REVIEWS[-bot.SHOWN:]
    assert board["year"] == {"reviews": REVIEWS, "added": 3}
    assert [(w["word"], w["deck"], w["url"]) for w in board["words"]] == [("怠る", "Takoboto", "https://example.com/確認を怠った。")]
    assert board["again"] == [{"word": "補完", "reading": "ほかん", "meaning": "completion"}]
    assert get(widget.replace("widget", "other")) == (404, None)
