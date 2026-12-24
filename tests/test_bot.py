import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from app.bot import main as bot, media, today
from app.bot.media import Context


def context(passage, votes, unit="likes"):
    return Context(passage, "Bluesky", "", f"https://example.com/{passage}", votes, unit, "2026-12-03")


def word(contexts, source="likes", at=None):
    return {"word": "怠る", "kind": "due", "deck": "Takoboto", "reading": "おこたる", "meaning": "to neglect",
            "contexts": contexts, "source": source, "at": at or {}}


def test_a_words_message_hides_its_gloss_on_a_line_of_its_own_above_the_dated_passage():
    text, keyboard = bot.entry(word([context("確認を怠った。", 5), context("点検を怠った。", 3)], at={"likes": 1}))
    assert text == (
        "<b>怠る</b> · <i>Due · Takoboto</i>\n<tg-spoiler>おこたる · to neglect</tg-spoiler>\n\n"
        "<blockquote>点検を<b>怠っ</b>た。</blockquote>\n"
        '<a href="https://example.com/点検を怠った。">Bluesky</a> · 👍3 · 3 Dec 2026'
    )
    assert [[b.text for b in row] for row in keyboard.inline_keyboard] == [["🔁 Bluesky"]]


def test_each_other_source_gets_a_button_and_the_one_shown_only_while_it_has_another():
    one_each = word([context("確認を怠った。", 0, "news"), context("点検を怠った。", 3)], source="news")
    _, keyboard = bot.entry(one_each)
    assert [b.callback_data for b in keyboard.inline_keyboard[0]] == ["likes"]
    two_news = word([*one_each["contexts"], context("報告を怠った。", 0, "news")], source="news")
    _, keyboard = bot.entry(two_news)
    assert [b.text for b in keyboard.inline_keyboard[0]] == ["🔁 News", "🦋 Bluesky"]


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
    passages = {"給付": [context("給付金を受け取った。", 3), context("給付が決まった。", 0, "news")]}
    monkeypatch.setattr(media, "contexts", lambda w: passages.get(w, []))
    picked = bot.pick({"cards": {"due": CARDS}}, "due", None, set())
    assert (picked["word"], picked["deck"], picked["source"]) == ("給付", "N3", "news")
    assert [c.unit for c in picked["contexts"]] == ["news", "likes"]


def test_with_nothing_found_in_use_the_first_card_tried_is_taken(found, monkeypatch):
    monkeypatch.setattr(media, "contexts", lambda w: [])
    picked = bot.pick({"cards": {"due": CARDS}}, "due", ["N3"], set())
    assert (picked["word"], picked["contexts"]) == ("給付", [])


def test_a_days_file_keeps_the_passage_each_message_shows(found):
    today.save({"words": [word([context("確認を怠った。", 5), context("点検を怠った。", 3)], at={"likes": 1})]},
               found / "2026-12-19.json")
    first, = [item for item in bot.day(found / "2026-12-19.json")["words"]]
    assert bot.current(first).passage == "点検を怠った。"


@pytest.fixture
def receiver(tmp_path, monkeypatch, found):
    """The add-on's endpoint on a free port, saving to temporary files."""
    monkeypatch.setattr(today, "SNAPSHOT", tmp_path / "anki.json")
    server = ThreadingHTTPServer(("127.0.0.1", 0), bot.Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def post(url, body, key=bot.KEY):
    request = urllib.request.Request(url, body, {"Authorization": f"Bearer {key}"})
    try:
        return urllib.request.urlopen(request).status
    except urllib.error.HTTPError as e:
        return e.code


def get(url):
    try:
        with urllib.request.urlopen(url) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as e:
        return e.code, None


REVIEWS = [0] * (today.DAYS - 4) + [5, 0, 2, 9]
STATS = {"cutoff": 2_000_000_000, "reviews": REVIEWS, "added": [0] * (today.DAYS - 1) + [3]}
RECENT = [{"deck": "Takoboto", "fields": {"Japanese": "怠る"}}]
SNAPSHOT = json.dumps({"synced": 1, "cards": {"recent": RECENT}, "stats": STATS}).encode()


def test_the_add_ons_snapshot_is_saved(receiver):
    assert post(f"{receiver}/anki", SNAPSHOT) == 204
    assert today.load(today.SNAPSHOT)["cards"]["recent"] == RECENT


def test_the_widget_gets_the_streak_and_the_last_days_words(receiver, found):
    assert get(f"{receiver}/widget") == (200, {"synced": None, "streak": 0, "reviews_today": 0, "added_today": 0,
                                               "days": [0] * bot.SHOWN, "words": []})
    post(f"{receiver}/anki", SNAPSHOT)
    today.save({"words": [word([], source="")]}, found / "2026-12-18.json")
    today.save({"words": [word([context("確認を怠った。", 5)])]}, found / "2026-12-19.json")
    status, board = get(f"{receiver}/widget")
    assert (status, board["streak"], board["reviews_today"], board["added_today"]) == (200, 2, 9, 3)
    assert board["days"] == REVIEWS[-bot.SHOWN:]
    assert [(w["word"], w["deck"], w["url"]) for w in board["words"]] == [("怠る", "Takoboto", "https://example.com/確認を怠った。")]
    assert get(f"{receiver}/anki") == (404, None)


@pytest.mark.parametrize("path, body, key, status", [
    ("/anki", SNAPSHOT, "wrong", 401),
    ("/anki", SNAPSHOT, "", 401),
    ("/other", SNAPSHOT, bot.KEY, 404),
    ("/anki", b"not json", bot.KEY, 400),
    ("/anki", b'{"synced": 1, "cards": {"recent": "x"}}', bot.KEY, 400),
])
def test_anything_else_is_turned_away_unsaved(receiver, path, body, key, status):
    assert post(f"{receiver}{path}", body, key) == status
    assert today.load(today.SNAPSHOT) is None
