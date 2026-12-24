import html
import ipaddress
import json
import logging
import re
import socket
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from app.core import furigana


def public(request):
    """Only public web addresses, redirects too, since the links come from other people's
    bookmarks.
    """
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
# Google's cookie question for the EU
CLIENT.cookies.set("SOCS", "CAI", domain=".google.com")
SENTENCE = re.compile(r"[^。！？!?]+[。！？!?」』）)]*")
# leftover quotes at the start, and the site name at the end of a headline
LEAD = re.compile(r"^[>＞』」】）)\s]+")
SITE = re.compile(r"\s*(?:[|｜]|：| - )\s*[^|｜：]{1,24}$")
TAG = re.compile(r"<[^>]+>")
PARAGRAPH = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
# less hiragana than this is a menu or a list of names
HIRAGANA = re.compile("[ぁ-ゖ]")
PROSE = 0.2
# eight of these fit in one Telegram message
SHORTEST, LONGEST = 60, 260
# read at most this much of a page
PAGE = 3_000_000


@dataclass
class Context:
    passage: str
    source: str
    title: str
    url: str
    votes: int
    unit: str
    # YYYY-MM-DD
    date: str


def text(markup):
    return " ".join(html.unescape(TAG.sub("", re.sub(r"<br\s*/?>", " ", markup))).split())


def uses(word, sentence):
    """In any inflection."""
    form = furigana.index_form(word)
    stem = furigana.KANJI.match(word)
    probe = stem.group() if stem and form else word
    return probe in sentence and (not form or form in furigana.index_forms(sentence))


def passages(word, paragraphs):
    """The sentences around the first use in each paragraph."""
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
    found = CLIENT.get(
        "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts",
        params={"q": word, "lang": "ja", "sort": "top", "limit": 50},
    ).raise_for_status().json()
    for post in found["posts"]:
        handle, key = post["author"]["handle"], post["uri"].rsplit("/", 1)[1]
        url = f"https://bsky.app/profile/{handle}/post/{key}"
        for p in passages(word, [post["record"]["text"]]):
            yield Context(p, "Bluesky", "", url, post["likeCount"], "likes", post["record"]["createdAt"][:10])


def note(word, posts=3):
    found = CLIENT.get(
        "https://note.com/api/v3/searches", params={"context": "note", "q": word, "size": 10, "sort": "popular"}
    ).raise_for_status().json()["data"]["notes"]["contents"]
    for item in sorted(found, key=lambda n: -n["like_count"])[:posts]:
        body = CLIENT.get(f"https://note.com/api/v3/notes/{item['key']}").raise_for_status().json()["data"]["body"]
        url = f"https://note.com/{item['user']['urlname']}/n/{item['key']}"
        for p in passages(word, [text(p) for p in PARAGRAPH.findall(body or "")]):
            yield Context(p, "note", item["name"], url, item["like_count"], "hearts", item["publish_at"][:10])


def hatena(word, pages=5):
    feed = CLIENT.get(
        f"https://b.hatena.ne.jp/q/{quote(word)}",
        params={"mode": "rss", "sort": "popular", "target": "all", "users": 3, "date_range": "1y"},
    ).raise_for_status().text
    for item in re.findall(r"<item .*?</item>", feed, re.S)[:pages]:
        # first bookmarked
        title, url, lead, count, date = (
            html.unescape(re.search(f"<{tag}>(.*?)</{tag}>", item, re.S).group(1))
            for tag in ("title", "link", "description", "hatena:bookmarkcount", "dc:date")
        )
        # some have the site twice: "… | Lab（Lab） - Lab"
        title = SITE.sub("", SITE.sub("", title))
        try:
            paragraphs = article(url)
        # LookupError: an encoding Python doesn't have
        except (httpx.HTTPError, LookupError):
            paragraphs = []
        for p in passages(word, paragraphs or [lead]):
            yield Context(p, "Hatena", title, url, int(count), "bookmarks", date[:10])


def unwrapped(link):
    """Google only gives the real link to its own pages."""
    key = link.split("/articles/")[1].split("?")[0]
    page = CLIENT.get(f"https://news.google.com/rss/articles/{key}").raise_for_status().text
    sign, stamp = (re.search(f'data-n-a-{name}="([^"]+)"', page).group(1) for name in ("sg", "ts"))
    options = [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
               "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0]
    request = ["Fbv4je", json.dumps(["garturlreq", options, key, int(stamp), sign])]
    found = CLIENT.post(
        "https://news.google.com/_/DotsSplashUi/data/batchexecute",
        data={"f.req": json.dumps([[request]])},
    ).raise_for_status().text
    return json.loads(json.loads(found.split("\n\n")[1])[0][2])[1]


def news(word, articles=10):
    feed = CLIENT.get(
        "https://news.google.com/rss/search", params={"q": word, "hl": "ja", "gl": "JP", "ceid": "JP:ja"}
    ).raise_for_status().text
    for item in re.findall(r"<item>(.*?)</item>", feed, re.S)[:articles]:
        title, link, posted, outlet = (
            html.unescape(re.search(f"<{tag}[^>]*>(.*?)</{tag}>", item, re.S).group(1))
            for tag in ("title", "link", "pubDate", "source")
        )
        try:
            url = unwrapped(link)
            paragraphs = article(url)
        except (httpx.HTTPError, LookupError, AttributeError, ValueError):
            continue
        date = parsedate_to_datetime(posted).date().isoformat()
        for p in passages(word, paragraphs):
            yield Context(p, outlet, SITE.sub("", SITE.sub("", title)), url, 0, "news", date)


SOURCES = (news, hatena, note, bluesky)


def contexts(word):
    found = []
    for source in SOURCES:
        try:
            found.extend(source(word))
        except (httpx.HTTPError, AttributeError, KeyError, ValueError) as e:
            logging.warning("%s failed for %s: %r", source.__name__, word, e)
    return found
