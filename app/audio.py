"""A word's recording from JapanesePod101, the source Yomitan uses."""

import functools
import hashlib

import httpx

URL = "https://assets.languagepod101.com/dictionary/japanese/audiomp3.php"
# Its answer for a word it has no recording of.
MISSING = "ae6398b5a27bc8c0a771df6c907ade794be15518174773c58c7c7ddd17098906"
CLIENT = httpx.Client(timeout=10, follow_redirects=True)
# Recordings fetched this run, by file name, until a note takes them along.
FILES = {}


@functools.cache
def tag(word, reading):
    """The recording as Anki's [sound:…] tag, or "" when there is none or it can't be reached."""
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
