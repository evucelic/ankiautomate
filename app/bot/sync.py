"""The bot's own copy of the Anki collection, downloaded from the sync server each time a device
has synced a change, and the cards in play taken from it. The bot never uploads."""

import hashlib
import os
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

from anki.collection import Collection
from anki.sync_pb2 import SyncAuth, SyncStatusResponse

from app.bot import today

# The add-on is a folder Anki loads by itself, so its module is found by path.
sys.path.append("addon")
import cards  # noqa: E402

COPY = Path("data/copy/collection.anki2")
# The server knows each user by the SHA-1 of their SYNC_USER1, name and password hash.
AUTH = SyncAuth(
    hkey=hashlib.sha1(os.environ.get("SYNC_USER1", "").encode()).hexdigest(),
    endpoint="http://anki-sync:8080/",
)
# One thread at a time may use the copy.
LOCK = threading.Lock()
# The latest review, or edit of a card or note. The collection's own time also moves when a
# device syncs without a change.
CHANGED = """
SELECT max(at) FROM (
    SELECT max(id) / 1000.0 AS at FROM revlog
    UNION ALL SELECT max(mod) FROM cards
    UNION ALL SELECT max(mod) FROM notes)
"""


def opened(path):
    """The collection at `path`, its days starting by the devices' time zone, as on the server."""
    return closing(Collection(str(path), server=True))


def take(col):
    """Save the cards in play, unless no device has uploaded a collection yet."""
    if col.card_count():
        today.save({**cards.snapshot(col), "synced": col.db.scalar(CHANGED)}, today.SNAPSHOT)


def update():
    """Download the collection if it changed, and save its cards in play, also on a new day.
    ValueError if reviews are gone from it; the copy then still has them."""
    COPY.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        with opened(COPY) as col:
            if col.sync_status(AUTH).required == SyncStatusResponse.NO_CHANGES:
                saved = today.load(today.SNAPSHOT)
                if not saved or saved["stats"]["cutoff"] <= time.time():
                    take(col)
                return
            reviews = set(col.db.list("SELECT id FROM revlog"))
        with tempfile.TemporaryDirectory(dir=COPY.parent) as folder:
            new = Path(folder, COPY.name)
            with opened(new) as col:
                col.close_for_full_sync()
                try:
                    col.full_upload_or_download(auth=AUTH, server_usn=None, upload=False)
                finally:
                    col.reopen(after_full_sync=True)
                if lost := len(reviews.difference(col.db.list("SELECT id FROM revlog"))):
                    raise ValueError(f"reviews gone from the sync server: {lost}")
                take(col)
            new.replace(COPY)
