import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from app import bot, today
from app.media import Context


def context(passage, votes):
    return Context(passage, "Bluesky", "", f"https://example.com/{passage}", votes, "likes")


def test_the_digest_heads_each_kind_and_offers_another_passage_only_where_there_is_one():
    items = [
        {"word": "怠る", "kind": "missed", "reading": "おこたる", "meaning": "to neglect", "at": 0,
         "contexts": [context("確認を怠った。", 5), context("点検を怠った。", 3)]},
        {"word": "補償", "kind": "due", "reading": "", "meaning": "", "at": 0, "contexts": []},
    ]
    text, keyboard = bot.digest(items)
    assert text.startswith("<u>Missed</u>\n\n<b>怠る</b> <tg-spoiler>おこたる · to neglect</tg-spoiler>")
    assert "<u>Due</u>\n\n<b>補償</b>\n<i>Not found in use yet.</i>" in text
    assert [[b.text for b in row] for row in keyboard.inline_keyboard] == [["🔁 怠る"]]


def test_the_digest_says_how_old_its_words_are():
    text, _ = bot.digest([], synced=0)
    assert text.startswith("<i>Anki as of 01 Jan 01:00, sync it on your computer for fresher words</i>")


def test_the_widget_keeps_each_word_with_its_best_passage(tmp_path, monkeypatch):
    monkeypatch.setattr(today, "WORDS", tmp_path / "words.json")
    bot.keep([
        {"word": "怠る", "kind": "missed", "reading": "おこたる", "meaning": "to neglect", "at": 1,
         "contexts": [context("確認を怠った。", 5), context("点検を怠った。", 3)]},
        {"word": "補償", "kind": "due", "reading": "", "meaning": "", "at": 0, "contexts": []},
    ])
    first, second = today.load(today.WORDS)
    assert (first["word"], first["passage"], first["votes"]) == ("怠る", "確認を怠った。", 5)
    assert second == {"word": "補償", "kind": "due", "reading": "", "meaning": ""}


@pytest.fixture
def receiver(tmp_path, monkeypatch):
    """The add-on's endpoint on a free port, saving to temporary files, counting the
    refreshes it starts."""
    monkeypatch.setattr(today, "SNAPSHOT", tmp_path / "anki.json")
    monkeypatch.setattr(today, "WORDS", tmp_path / "words.json")
    refreshes = []
    monkeypatch.setattr(bot, "refresh", lambda: refreshes.append(1))
    server = ThreadingHTTPServer(("127.0.0.1", 0), bot.Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", refreshes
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
SNAPSHOT = json.dumps({"synced": 1, "cards": {"recent": [{"Japanese": "怠る"}]}, "stats": STATS}).encode()


def test_the_add_ons_snapshot_is_saved_and_its_words_looked_up(receiver):
    url, refreshes = receiver
    assert post(f"{url}/anki", SNAPSHOT) == 204
    assert today.load(today.SNAPSHOT)["cards"]["recent"] == [{"Japanese": "怠る"}]
    assert refreshes == [1]


def test_the_widget_gets_the_streak_and_the_days_words(receiver):
    url, _ = receiver
    assert get(f"{url}/widget") == (200, {"synced": None, "streak": 0, "reviews_today": 0, "added_today": 0,
                                          "days": [0] * bot.SHOWN, "words": []})
    post(f"{url}/anki", SNAPSHOT)
    today.save([{"word": "怠る"}], today.WORDS)
    status, board = get(f"{url}/widget")
    assert (status, board["streak"], board["reviews_today"], board["added_today"]) == (200, 2, 9, 3)
    assert board["days"] == REVIEWS[-bot.SHOWN:] and board["words"] == [{"word": "怠る"}]
    assert get(f"{url}/anki") == (404, None)


@pytest.mark.parametrize("path, body, key, status", [
    ("/anki", SNAPSHOT, "wrong", 401),
    ("/anki", SNAPSHOT, "", 401),
    ("/other", SNAPSHOT, bot.KEY, 404),
    ("/anki", b"not json", bot.KEY, 400),
    ("/anki", b'{"synced": 1, "cards": {"recent": "x"}}', bot.KEY, 400),
])
def test_anything_else_is_turned_away_unsaved(receiver, path, body, key, status):
    url, refreshes = receiver
    assert post(f"{url}{path}", body, key) == status
    assert today.load(today.SNAPSHOT) is None and refreshes == []
