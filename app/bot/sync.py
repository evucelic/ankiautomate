"""Downloads the Anki collection from the sync server when it changed. Never uploads."""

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

sys.path.append("addon")
import cards  # noqa: E402

COPY = Path("data/copy/collection.anki2")
# how the server knows a user: SHA-1 of the name and password hash
AUTH = SyncAuth(
    hkey=hashlib.sha1(os.environ.get("SYNC_USER1", "").encode()).hexdigest(),
    endpoint="http://anki-sync:8080/",
)
# one thread at a time
LOCK = threading.Lock()
# latest review or edit; the collection's own time also changes on an empty sync
CHANGED = """
SELECT max(at) FROM (
    SELECT max(id) / 1000.0 AS at FROM revlog
    UNION ALL SELECT max(mod) FROM cards
    UNION ALL SELECT max(mod) FROM notes)
"""


def opened(path):
    """With the time zone of the devices, as on the server."""
    return closing(Collection(str(path), server=True))


def take(col):
    """Does nothing until a device has uploaded a collection."""
    if col.card_count():
        today.save({**cards.snapshot(col), "synced": col.db.scalar(CHANGED)}, today.SNAPSHOT)


def update():
    """Raises ValueError and keeps the old copy if reviews are missing from the new one."""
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
