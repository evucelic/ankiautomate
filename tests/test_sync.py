"""The bot beside two devices on a temporary sync server."""

import asyncio
import base64
import hashlib
import os
import socket
import subprocess
import sys
import time
import urllib.request
from types import SimpleNamespace

import pytest
from anki.collection import Collection
from anki.errors import NetworkError
from anki.sync_pb2 import SyncAuth, SyncCollectionResponse

from app.bot import main as bot, sync, today

REVIEWS = "SELECT id FROM revlog ORDER BY id"


SALT = b"0123456789abcdef"
SALT64, HASH64 = (base64.b64encode(part).decode().rstrip("=")
                  for part in (SALT, hashlib.pbkdf2_hmac("sha256", b"password", SALT, 1000)))
USER = f"me:$pbkdf2-sha256$i=1000,l=32${SALT64}${HASH64}"


@pytest.fixture
def server(tmp_path, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    env = {**os.environ, "SYNC_USER1": USER, "PASSWORDS_HASHED": "1", "SYNC_BASE": str(tmp_path / "server"),
           "SYNC_HOST": "127.0.0.1", "SYNC_PORT": str(port)}
    process = subprocess.Popen([sys.executable, "-m", "anki.syncserver"], env=env)
    url = f"http://127.0.0.1:{port}/"
    while process.poll() is None:
        try:
            urllib.request.urlopen(f"{url}health").close()
            break
        except OSError:
            time.sleep(0.05)
    monkeypatch.setattr(sync, "AUTH", SyncAuth(hkey=hashlib.sha1(USER.encode()).hexdigest(), endpoint=url))
    monkeypatch.setattr(sync, "COPY", tmp_path / "copy" / "collection.anki2")
    monkeypatch.setattr(today, "SNAPSHOT", tmp_path / "anki.json")
    yield url
    process.kill()
    process.wait()


@pytest.fixture
def device(tmp_path, server):
    """Makes a device by name, logged in with the password."""
    made = []

    def make(name):
        (tmp_path / name).mkdir()
        col = Collection(str(tmp_path / name / "collection.anki2"))
        made.append(col)
        return SimpleNamespace(col=col, auth=col.sync_login("me", "password", server))

    yield make
    for col in made:
        col.close()


def press_sync(device, upload=False):
    """Sync as Anki does, replacing one side whole when it must, the server's if `upload`."""
    if device.col.sync_collection(device.auth, False).required != SyncCollectionResponse.NO_CHANGES:
        device.col.close_for_full_sync()
        device.col.full_upload_or_download(auth=device.auth, server_usn=None, upload=upload)
        device.col.reopen(after_full_sync=True)


def add(device, word):
    note = device.col.new_note(device.col.models.by_name("Basic"))
    note["Front"] = word
    device.col.add_note(note, 1)


def review(device):
    card = device.col.sched.getCard()
    card.start_timer()
    device.col.sched.answerCard(card, 3)


def reviews_today():
    snapshot = today.checked(today.load(today.SNAPSHOT))
    return snapshot["stats"]["reviews"][-1]


@pytest.fixture
def devices(device):
    """A computer and a phone with the same three cards."""
    computer, phone = device("computer"), device("phone")
    for word in ("怠る", "補償", "給付"):
        add(computer, word)
    press_sync(computer, upload=True)
    press_sync(phone)
    return computer, phone


def test_a_review_on_either_device_reaches_the_bot_and_the_other_device(devices):
    computer, phone = devices
    sync.update()
    assert reviews_today() == 0
    review(phone)
    press_sync(phone)
    sync.update()
    assert reviews_today() == 1
    press_sync(computer)
    review(computer)
    press_sync(computer)
    sync.update()
    assert reviews_today() == 2
    press_sync(phone)
    assert len(phone.col.db.list(REVIEWS)) == 2
    assert phone.col.db.list(REVIEWS) == computer.col.db.list(REVIEWS)


def test_synced_is_the_last_review_however_often_devices_and_bot_look(devices):
    _, phone = devices
    review(phone)
    press_sync(phone)
    reviewed = phone.col.db.scalar("SELECT max(id) FROM revlog") / 1000
    sync.update()
    press_sync(phone)
    sync.update()
    assert today.load(today.SNAPSHOT)["synced"] == pytest.approx(reviewed, abs=1)


def test_the_snapshot_is_rebuilt_only_after_a_change_or_on_a_new_day(devices):
    sync.update()
    today.SNAPSHOT.write_text('{"stats": {"cutoff": %d}}' % (time.time() + 60))
    before = today.SNAPSHOT.read_text()
    sync.update()
    assert today.SNAPSHOT.read_text() == before
    today.SNAPSHOT.write_text('{"stats": {"cutoff": %d}}' % (time.time() - 60))
    sync.update()
    assert reviews_today() == 0


def test_an_older_collection_uploaded_over_the_servers_stops_the_bot_with_its_copy_kept(devices):
    computer, phone = devices
    review(phone)
    press_sync(phone)
    sync.update()
    computer.col.mod_schema(check=False)
    press_sync(computer, upload=True)
    for _ in range(2):
        with pytest.raises(ValueError, match="gone from the sync server: 1"):
            sync.update()
    assert reviews_today() == 1
    with sync.opened(sync.COPY) as copy:
        assert copy.db.list(REVIEWS) == phone.col.db.list(REVIEWS)


def test_before_the_first_upload_nothing_is_saved_and_the_first_device_can_upload(server, device):
    sync.update()
    assert today.load(today.SNAPSHOT) is None
    computer = device("computer")
    add(computer, "怠る")
    assert computer.col.sync_collection(computer.auth, False).required == SyncCollectionResponse.FULL_UPLOAD


@pytest.mark.parametrize("error, sent", [(ValueError("reviews gone"), 1), (NetworkError("", None, None, None), 0)])
def test_a_doubt_is_reported_once_and_a_server_that_is_away_not_at_all(monkeypatch, error, sent):
    messages, looks = [], []

    def update():
        looks.append(1)
        raise error

    async def send_message(user, text):
        messages.append(text)

    monkeypatch.setattr(sync, "update", update)
    context = SimpleNamespace(bot=SimpleNamespace(send_message=send_message), bot_data={})
    for _ in range(3):
        asyncio.run(bot.watch(context))
    assert (len(messages), len(looks)) == (sent, 1 if sent else 3)
