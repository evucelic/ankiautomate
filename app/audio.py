"""Recordings from JapanesePod101."""

import functools
import hashlib

import httpx

URL = "https://assets.languagepod101.com/dictionary/japanese/audiomp3.php"
# what it sends when it has no recording
MISSING = "ae6398b5a27bc8c0a771df6c907ade794be15518174773c58c7c7ddd17098906"
CLIENT = httpx.Client(timeout=10, follow_redirects=True)
# kept until a note uses them
FILES = {}


@functools.cache
def tag(word, reading):
    """Empty when there is no recording."""
    try:
        response = CLIENT.get(URL, params={"kanji": word, "kana": reading})
    except httpx.HTTPError:
        return ""
    digest = hashlib.sha256(response.content).hexdigest()
    if response.status_code != 200 or digest == MISSING:
        return ""
    name = f"jpod101_{digest[:16]}.mp3"
    FILES[name] = response.content
    return f"[sound:{name}]"
