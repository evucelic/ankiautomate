"""Finds Japanese passages with a word, in the news and on blogs."""

import html
import ipaddress
import json
import logging
import re
import socket
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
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
TAG = re.compile(r"<[^<>]+>")
# tags without prose, and tags that separate blocks of text
ASIDE = re.compile(
    r"<(head|script|style|nav|footer|h[1-6]|button|li)\b.*?(?:</\1\s*>|\Z)|<!--.*?(?:-->|\Z)", re.S | re.I
)
BLOCK = re.compile(
    r"</?(?:p|div|td|dd|dt|section|article|aside|header|main|figure|figcaption|blockquote|body)\b[^<>]*>"
    r"|(?:<br\s*/?>\s*){2,}", re.I
)
# end of a sentence: 。 or 。」 or 。（林）
ENDED = re.compile(r"(?:[。！？!?…♪]|\.\.\.)(?:[」』）)]|（[^（）]*）)*$")
CHARSET = re.compile(rb"<meta[^<>]*charset=[\"']?([\w-]+)", re.I)
# less hiragana than this is a menu or a list of names
HIRAGANA = re.compile("[ぁ-ゖ]")
PROSE = 0.2
# eight of these fit in one Telegram message
SHORTEST, LONGEST = 60, 260
# join short paragraphs up to this length
FULL = 120
# read at most this much of a page
PAGE = 3_000_000
# sites that block the bot or the EU, sites without articles, and note, which is a blog
NOT_NEWS = ("yahoo.co.jp", "livedoor.com", "oricon.co.jp", "youtube.com", "x.com", "tver.jp", "note.com")
# two platforms, then Hobonichi, Daily Portal Z, Omocoro and Saka-navi
BLOGS = ("ameblo.jp", "hatenablog.com", "hateblo.jp", "1101.com", "dailyportalz.jp", "omocoro.jp", "saka-navi.com")


@dataclass
class Context:
    passage: str
    source: str
    title: str
    url: str
    # hearts or bookmarks, None if not counted
    votes: int | None
    # "news" or "blogs"
    unit: str
    # YYYY-MM-DD
    date: str


def text(markup):
    """One line of plain text. Japanese has no space at a line break."""
    return " ".join(html.unescape(TAG.sub("", re.sub(r"<br\s*/?>\s*", "", markup))).split())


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


def paragraphs(page):
    """Short blocks in a row are joined."""
    found = [""]
    for block in map(text, BLOCK.split(ASIDE.sub("<p>", page))):
        if block and not ENDED.search(block):
            found.append("")
        elif len(found[-1]) < FULL:
            found[-1] += block
        else:
            found.append(block)
    return found


def article(url):
    """Empty when it isn't an HTML page."""
    with CLIENT.stream("GET", url) as response:
        response.raise_for_status()
        if "html" not in response.headers.get("content-type", ""):
            return []
        body = b""
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > PAGE:
                break
    declared = CHARSET.search(body)
    encoding = response.charset_encoding or (declared.group(1).decode() if declared else "utf-8")
    return paragraphs(body.decode(encoding, errors="replace"))


def note(word, posts=3):
    found = CLIENT.get(
        "https://note.com/api/v3/searches", params={"context": "note", "q": word, "size": 10, "sort": "popular"}
    ).raise_for_status().json()["data"]["notes"]["contents"]
    for item in sorted(found, key=lambda n: -n["like_count"])[:posts]:
        body = CLIENT.get(f"https://note.com/api/v3/notes/{item['key']}").raise_for_status().json()["data"]["body"]
        url = f"https://note.com/{item['user']['urlname']}/n/{item['key']}"
        for p in passages(word, paragraphs(body or "")):
            yield Context(p, "note", item["name"], url, item["like_count"], "blogs", item["publish_at"][:10])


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
            found = list(passages(word, article(url)))
        # LookupError: an encoding Python doesn't have
        except (httpx.HTTPError, LookupError):
            found = []
        for p in found or passages(word, [lead]):
            yield Context(p, "Hatena", title, url, int(count), "blogs", date[:10])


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


def google(word, unit, where="", tries=20, enough=5):
    """One article per outlet first. Stops after `enough` articles or `tries` pages."""
    feed = CLIENT.get(
        "https://news.google.com/rss/search", params={"q": f"{word} {where}", "hl": "ja", "gl": "JP", "ceid": "JP:ja"}
    ).raise_for_status().text
    articles, turns = {}, Counter()
    for item in re.findall(r"<item>(.*?)</item>", feed, re.S):
        title, link, posted, outlet = (
            html.unescape(re.search(f"<{tag}[^>]*>(.*?)</{tag}>", item, re.S).group(1))
            for tag in ("title", "link", "pubDate", "source")
        )
        title = SITE.sub("", SITE.sub("", title))
        # portals repeat other outlets' articles
        if title not in articles:
            turns[outlet] += 1
            articles[title] = (turns[outlet], link, posted, outlet)
    for title, (_, link, posted, outlet) in sorted(articles.items(), key=lambda a: a[1][0])[:tries]:
        try:
            url = unwrapped(link)
            found = list(passages(word, article(url)))
        # blocked, rate limited by Google, or an encoding Python doesn't have
        except (httpx.HTTPError, LookupError, AttributeError, ValueError):
            continue
        date = parsedate_to_datetime(posted).date().isoformat()
        for p in found:
            yield Context(p, outlet, title, url, None, unit, date)
        enough -= bool(found)
        if not enough:
            return


def news(word):
    return google(word, "news", " ".join(f"-site:{site}" for site in NOT_NEWS))


def blogs(word):
    return google(word, "blogs", f"({' OR '.join(f'site:{site}' for site in BLOGS)})")


SOURCES = (news, blogs, hatena, note)


def searched(source, word):
    """Keeps what was found before an error."""
    found = []
    try:
        found.extend(source(word))
    except (httpx.HTTPError, AttributeError, KeyError, ValueError) as e:
        logging.warning("%s failed for %s: %r", source.__name__, word, e)
    return found


def contexts(word):
    with ThreadPoolExecutor() as pool:
        return [c for found in pool.map(lambda source: searched(source, word), SOURCES) for c in found]
