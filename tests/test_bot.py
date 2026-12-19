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


@pytest.fixture
def receiver(tmp_path, monkeypatch):
    """The add-on's endpoint on a free port, saving to a temporary file."""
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


SNAPSHOT = json.dumps({"synced": 1, "cards": {"recent": [{"Japanese": "怠る"}]}}).encode()


def test_the_add_ons_snapshot_is_saved(receiver):
    assert post(f"{receiver}/anki", SNAPSHOT) == 204
    assert today.load()["cards"]["recent"] == [{"Japanese": "怠る"}]


@pytest.mark.parametrize("path, body, key, status", [
    ("/anki", SNAPSHOT, "wrong", 401),
    ("/anki", SNAPSHOT, "", 401),
    ("/other", SNAPSHOT, bot.KEY, 404),
    ("/anki", b"not json", bot.KEY, 400),
    ("/anki", b'{"synced": 1, "cards": {"recent": "x"}}', bot.KEY, 400),
])
def test_anything_else_is_turned_away_unsaved(receiver, path, body, key, status):
    assert post(f"{receiver}{path}", body, key) == status
    assert today.load() is None
