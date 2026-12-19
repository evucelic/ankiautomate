"""Real Japanese passages holding a word, scraped from popular articles and posts."""

import html
import ipaddress
import logging
import re
import socket
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app import furigana


def public(request):
    """Refuse a request, redirects included, to anything but a public web address: an
    article link comes from whoever bookmarked it."""
    host = request.url.host
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)} if host else set()
    except OSError:
        addresses = set()
    if request.url.scheme not in ("http", "https") or not addresses or not all(
        ipaddress.ip_address(a).is_global for a in addresses
    ):
        raise httpx.RequestError(f"not a public address: {request.url}", request=request)


CLIENT = httpx.Client(
    timeout=15,
    follow_redirects=True,
    event_hooks={"request": [public]},
    headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept-Language": "ja,en;q=0.5",
    },
)
SENTENCE = re.compile(r"[^。！？!?]+[。！？!?」』）)]*")
# A quote mark or stray closing bracket a passage starts with, and a site name a headline ends with.
LEAD = re.compile(r"^[>＞』」】）)\s]+")
SITE = re.compile(r"\s*(?:[|｜]|：| - )\s*[^|｜：]{1,24}$")
TAG = re.compile(r"<[^>]+>")
PARAGRAPH = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
# A passage is prose, not a menu or a list of names, when this share of it is hiragana.
HIRAGANA = re.compile("[ぁ-ゖ]")
PROSE = 0.2
# A digest of eight passages this long stays inside a Telegram message.
SHORTEST, LONGEST = 60, 260
# More of a page than this is not read.
PAGE = 3_000_000


@dataclass
class Context:
    passage: str
    source: str
    title: str
    url: str
    votes: int
    unit: str


def text(markup):
    """Markup as one line of plain text."""
    return " ".join(html.unescape(TAG.sub("", re.sub(r"<br\s*/?>", " ", markup))).split())


def uses(word, sentence):
    """Whether `sentence` uses `word` in some inflection, or as written when the tokenizer
    splits the word."""
    form = furigana.index_form(word)
    stem = furigana.KANJI.match(word)
    probe = stem.group() if stem and form else word
    return probe in sentence and (not form or form in furigana.index_forms(sentence))


def passages(word, paragraphs):
    """For each paragraph using `word`, the sentences around its first use, up to LONGEST
    characters, when they make SHORTEST or more of prose."""
    for paragraph in paragraphs:
        found = [LEAD.sub("", s).strip() for s in SENTENCE.findall(paragraph)]
        found = [s for s in found if s]
        hit = next((i for i, s in enumerate(found) if uses(word, s)), None)
        if hit is None or len(found[hit]) > LONGEST:
            continue
        start, end = hit, hit + 1
        while True:
            if end < len(found) and len("".join(found[start : end + 1])) <= LONGEST:
                end += 1
            elif start > 0 and len("".join(found[start - 1 : end])) <= LONGEST:
                start -= 1
            else:
                break
        passage = "".join(found[start:end])
        if len(passage) >= SHORTEST and len(HIRAGANA.findall(passage)) >= PROSE * len(passage):
            yield passage


def article(url):
    """A page's paragraphs, none when it is not an HTML page."""
    with CLIENT.stream("GET", url) as response:
        response.raise_for_status()
        if "html" not in response.headers.get("content-type", ""):
            return []
        body = b""
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > PAGE:
                break
    page = body.decode(response.encoding or "utf-8", errors="replace")
    return [text(p) for p in PARAGRAPH.findall(page)]


def bluesky(word):
    """The most liked Japanese Bluesky posts using `word`."""
    found = CLIENT.get(
        "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts",
        params={"q": word, "lang": "ja", "sort": "top", "limit": 50},
    ).raise_for_status().json()
    for post in found["posts"]:
        handle, key = post["author"]["handle"], post["uri"].rsplit("/", 1)[1]
        url = f"https://bsky.app/profile/{handle}/post/{key}"
        for p in passages(word, [post["record"]["text"]]):
            yield Context(p, "Bluesky", "", url, post["likeCount"], "likes")


def note(word, posts=3):
    """The most liked note.com posts about `word`."""
    found = CLIENT.get(
        "https://note.com/api/v3/searches", params={"context": "note", "q": word, "size": 10, "sort": "popular"}
    ).raise_for_status().json()["data"]["notes"]["contents"]
    for item in sorted(found, key=lambda n: -n["like_count"])[:posts]:
        body = CLIENT.get(f"https://note.com/api/v3/notes/{item['key']}").raise_for_status().json()["data"]["body"]
        url = f"https://note.com/{item['user']['urlname']}/n/{item['key']}"
        for p in passages(word, [text(p) for p in PARAGRAPH.findall(body or "")]):
            yield Context(p, "note", item["name"], url, item["like_count"], "hearts")


def hatena(word, pages=5):
    """The most bookmarked articles about `word`, read from their own sites."""
    feed = CLIENT.get(
        f"https://b.hatena.ne.jp/q/{quote(word)}",
        params={"mode": "rss", "sort": "popular", "target": "all", "users": 3, "date_range": "1y"},
    ).raise_for_status().text
    for item in re.findall(r"<item .*?</item>", feed, re.S)[:pages]:
        title, url, lead, count = (
            html.unescape(re.search(f"<{tag}>(.*?)</{tag}>", item, re.S).group(1))
            for tag in ("title", "link", "description", "hatena:bookmarkcount")
        )
        # Some carry the site twice, as "… | Lab（Lab） - Lab".
        title = SITE.sub("", SITE.sub("", title))
        try:
            paragraphs = article(url)
        # LookupError: a page in an encoding Python lacks.
        except (httpx.HTTPError, LookupError):
            paragraphs = []
        for p in passages(word, paragraphs or [lead]):
            yield Context(p, "Hatena", title, url, int(count), "bookmarks")


SOURCES = (hatena, note, bluesky)


def contexts(word):
    found = []
    for source in SOURCES:
        try:
            found.extend(source(word))
        except (httpx.HTTPError, AttributeError, KeyError, ValueError) as e:
            logging.warning("%s failed for %s: %r", source.__name__, word, e)
    return found
