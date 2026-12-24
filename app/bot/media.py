"""Real Japanese passages holding a word, scraped from the news and from blogs."""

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
# Answers Google's cookie question for visitors from the EU, which comes before any page.
CLIENT.cookies.set("SOCS", "CAI", domain=".google.com")
SENTENCE = re.compile(r"[^。！？!?]+[。！？!?」』）)]*")
# A quote mark or stray closing bracket a passage starts with, and a site name a headline ends with.
LEAD = re.compile(r"^[>＞』」】）)\s]+")
SITE = re.compile(r"\s*(?:[|｜]|：| - )\s*[^|｜：]{1,24}$")
TAG = re.compile(r"<[^<>]+>")
# What of a page is no prose, up to the page's end when left open, and the tags its blocks of
# text lie between.
ASIDE = re.compile(
    r"<(head|script|style|nav|footer|h[1-6]|button|li)\b.*?(?:</\1\s*>|\Z)|<!--.*?(?:-->|\Z)", re.S | re.I
)
BLOCK = re.compile(
    r"</?(?:p|div|td|dd|dt|section|article|aside|header|main|figure|figcaption|blockquote|body)\b[^<>]*>"
    r"|(?:<br\s*/?>\s*){2,}", re.I
)
# The end of a whole sentence, which a headline or a menu lacks: 。 or 。」 or 。（林）
ENDED = re.compile(r"(?:[。！？!?…♪]|\.\.\.)(?:[」』）)]|（[^（）]*）)*$")
CHARSET = re.compile(rb"<meta[^<>]*charset=[\"']?([\w-]+)", re.I)
# A passage is prose, not a menu or a list of names, when this share of it is hiragana.
HIRAGANA = re.compile("[ぁ-ゖ]")
PROSE = 0.2
# A digest of eight passages this long stays inside a Telegram message.
SHORTEST, LONGEST = 60, 260
# Short paragraphs in a row are read as one until it is this long.
FULL = 120
# More of a page than this is not read.
PAGE = 3_000_000
# Sites left out of the news: those that turn away the bot, or any reader in the EU, those with
# no article to read, and note, which is a blog.
NOT_NEWS = ("yahoo.co.jp", "livedoor.com", "oricon.co.jp", "youtube.com", "x.com", "tver.jp", "note.com")
# The blogs searched through Google: two platforms, then Hobonichi, Daily Portal Z, Omocoro and
# Saka-navi, which write their own.
BLOGS = ("ameblo.jp", "hatenablog.com", "hateblo.jp", "1101.com", "dailyportalz.jp", "omocoro.jp", "saka-navi.com")


@dataclass
class Context:
    passage: str
    source: str
    title: str
    url: str
    # Hearts or bookmarks, None where readers are not counted.
    votes: int | None
    # "news" or "blogs".
    unit: str
    # When it was posted, as YYYY-MM-DD.
    date: str


def text(markup):
    """Markup as one line of plain text, lines broken by <br> joined as Japanese is, without a space."""
    return " ".join(html.unescape(TAG.sub("", re.sub(r"<br\s*/?>\s*", "", markup))).split())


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


def paragraphs(page):
    """A page's prose: its blocks of whole sentences, short ones in a row joined."""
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
    """The prose of the page at `url`, none when it is not an HTML page."""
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
    """The most liked note.com posts about `word`."""
    found = CLIENT.get(
        "https://note.com/api/v3/searches", params={"context": "note", "q": word, "size": 10, "sort": "popular"}
    ).raise_for_status().json()["data"]["notes"]["contents"]
    for item in sorted(found, key=lambda n: -n["like_count"])[:posts]:
        body = CLIENT.get(f"https://note.com/api/v3/notes/{item['key']}").raise_for_status().json()["data"]["body"]
        url = f"https://note.com/{item['user']['urlname']}/n/{item['key']}"
        for p in passages(word, paragraphs(body or "")):
            yield Context(p, "note", item["name"], url, item["like_count"], "blogs", item["publish_at"][:10])


def hatena(word, pages=5):
    """The most bookmarked articles about `word`, read from their own sites."""
    feed = CLIENT.get(
        f"https://b.hatena.ne.jp/q/{quote(word)}",
        params={"mode": "rss", "sort": "popular", "target": "all", "users": 3, "date_range": "1y"},
    ).raise_for_status().text
    for item in re.findall(r"<item .*?</item>", feed, re.S)[:pages]:
        # dc:date, when the page was first bookmarked.
        title, url, lead, count, date = (
            html.unescape(re.search(f"<{tag}>(.*?)</{tag}>", item, re.S).group(1))
            for tag in ("title", "link", "description", "hatena:bookmarkcount", "dc:date")
        )
        # Some carry the site twice, as "… | Lab（Lab） - Lab".
        title = SITE.sub("", SITE.sub("", title))
        try:
            found = list(passages(word, article(url)))
        # LookupError: a page in an encoding Python lacks.
        except (httpx.HTTPError, LookupError):
            found = []
        for p in found or passages(word, [lead]):
            yield Context(p, "Hatena", title, url, int(count), "blogs", date[:10])


def unwrapped(link):
    """The article a Google News link leads to, which Google gives only to its own pages."""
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
    """Passages from what Google News finds for `word`, read from the articles' own sites, each
    outlet's first before any's second, until `enough` articles gave one or `tries` were read.
    `where` narrows the search."""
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
        # Portals carry other outlets' articles under the same title.
        if title not in articles:
            turns[outlet] += 1
            articles[title] = (turns[outlet], link, posted, outlet)
    for title, (_, link, posted, outlet) in sorted(articles.items(), key=lambda a: a[1][0])[:tries]:
        try:
            url = unwrapped(link)
            found = list(passages(word, article(url)))
        # A site that turns readers away, Google holding back a link when asked too fast, or a
        # page in an encoding Python lacks.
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
    """What one source finds, up to where it fails."""
    found = []
    try:
        found.extend(source(word))
    except (httpx.HTTPError, AttributeError, KeyError, ValueError) as e:
        logging.warning("%s failed for %s: %r", source.__name__, word, e)
    return found


def contexts(word):
    with ThreadPoolExecutor() as pool:
        return [c for found in pool.map(lambda source: searched(source, word), SOURCES) for c in found]
