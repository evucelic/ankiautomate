"""The Telegram bot: each morning, the words Anki has in play, each in a real passage from
popular articles and posts. A word sent to it comes back in its best passages. The Anki
add-on in addon/ sends it the cards in play after each sync, by HTTP on port 8000, where
GET /widget serves the phone widget the streak and the day's words, to anyone.

Reads TELEGRAM_TOKEN; TELEGRAM_USER, the one user it answers; PUBLIC_URL, the HTTPS
address port 8000 is served at; DIGEST_HOUR (8) and TIMEZONE (CET), when the words go out.
"""

import asyncio
import datetime
import hashlib
import hmac
import html
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, MenuButtonDefault
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from app import media, today

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
USER = int(os.environ.get("TELEGRAM_USER") or 0)
URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
ZONE = ZoneInfo(os.environ.get("TIMEZONE") or "CET")
HOUR = int(os.environ.get("DIGEST_HOUR") or 8)
# The add-on's key, derived from the token so the server needs no setting of its own.
KEY = hmac.new(TOKEN.encode(), b"anki add-on", hashlib.sha256).hexdigest()[:32]
# Room for the add-on's largest snapshot: five kinds of 200 cards with long fields.
LIMIT = 10_000_000
# A snapshot older than this is called out, as words missed or learned since are not in it.
STALE = datetime.timedelta(days=2)
# A lookup longer than this is a sentence, not a word.
LONGEST_WORD = 20
# Days of reviews the widget gets, five weeks.
SHOWN = 35
KEEPING = threading.Lock()
HEADINGS = {kind: heading for kind, _, heading in today.KINDS}
QUIET = {"parse_mode": ParseMode.HTML, "link_preview_options": LinkPreviewOptions(is_disabled=True)}


def amount(n):
    return f"{n / 10_000:.1f}万" if n >= 10_000 else f"{n:,}"


def credit(c):
    votes = {"likes": f"👍{amount(c.votes)}", "bookmarks": f"{amount(c.votes)} bookmarks", "hearts": f"♥{amount(c.votes)}"}
    link = f'<a href="{html.escape(c.url)}">{html.escape(c.title[:50] or c.source)}</a>'
    return " · ".join([link, *([c.source] if c.title else []), *([votes[c.unit]] if c.votes else [])])


def passage(word, c, others=frozenset()):
    return f"{today.marked(word, c.passage, others)}\n{credit(c)}"


def entry(item, others):
    gloss = " · ".join(html.escape(part) for part in (item["reading"], item["meaning"][:60]) if part)
    head = f"<b>{html.escape(item['word'])}</b>" + (f" <tg-spoiler>{gloss}</tg-spoiler>" if gloss else "")
    if not item["contexts"]:
        return f"{head}\n<i>Not found in use yet.</i>"
    at = item["at"] % len(item["contexts"])
    return f"{head}\n{passage(item['word'], item['contexts'][at], others)}"


def digest(items, others=frozenset(), synced=None):
    """The day's words as one message, other studied words underlined, and its 🔁 buttons."""
    blocks, kind = [], None
    if synced is not None:
        when = datetime.datetime.fromtimestamp(synced, ZONE)
        old = datetime.datetime.now(ZONE) - when > STALE
        blocks.append(f"<i>Anki as of {when:%d %b %H:%M}" + (", sync it on your computer for fresher words" if old else "") + "</i>")
    for item in items:
        if item["kind"] != kind:
            kind = item["kind"]
            blocks.append(f"<u>{HEADINGS[kind]}</u>")
        blocks.append(entry(item, others))
    buttons = [
        InlineKeyboardButton(f"🔁 {item['word']}", callback_data=str(i))
        for i, item in enumerate(items)
        if len(item["contexts"]) > 1
    ]
    keyboard = InlineKeyboardMarkup([buttons[i : i + 3] for i in range(0, len(buttons), 3)])
    return "\n\n".join(blocks), keyboard


def gather(snapshot):
    """The day's words, each with its passages best first, and the forms of every word
    being studied."""
    items = today.words(snapshot)
    words = [item["word"] for item in items]
    others = today.recent(snapshot) | {today.form(w) for w in words}
    with ThreadPoolExecutor(4) as pool:
        found = pool.map(media.contexts, words)
    for item, contexts in zip(items, found):
        item["contexts"] = today.ranked(item["word"], contexts, others)[:10]
        item["at"] = 0
    return items, others


def keep(items):
    """Save the day's words, each with its best passage, for the widget."""
    kept = [
        {**{k: item[k] for k in ("word", "kind", "reading", "meaning")}, **(asdict(item["contexts"][0]) if item["contexts"] else {})}
        for item in items
    ]
    with KEEPING:
        today.save(kept, today.WORDS)


def refresh():
    """Find the latest snapshot's words in use, for the widget."""
    keep(gather(today.load(today.SNAPSHOT))[0])


def board(now):
    """What the widget shows: the streak, reviews per day, and the day's words."""
    snapshot = today.load(today.SNAPSHOT)
    if not snapshot:
        return {"synced": None, "streak": 0, "reviews_today": 0, "added_today": 0, "days": [0] * SHOWN, "words": []}
    days = today.history(snapshot["stats"], now)
    return {
        "synced": datetime.datetime.fromtimestamp(snapshot["synced"], ZONE).isoformat(),
        "streak": today.streak(days["reviews"]),
        "reviews_today": days["reviews"][-1],
        "added_today": days["added"][-1],
        "days": days["reviews"][-SHOWN:],
        "words": today.load(today.WORDS) or [],
    }


async def send_digest(context):
    snapshot = today.load(today.SNAPSHOT)
    if not snapshot:
        await context.bot.send_message(USER, "No cards from Anki yet: set up the add-on (see /start) and sync.")
        return
    items, others = await asyncio.to_thread(gather, snapshot)
    await asyncio.to_thread(keep, items)
    if not items:
        await context.bot.send_message(USER, "No words in play: nothing missed, learned, due or new.")
        return
    text, keyboard = digest(items, others, snapshot["synced"])
    message = await context.bot.send_message(USER, text, reply_markup=keyboard, **QUIET)
    context.bot_data.update(items=items, others=others, synced=snapshot["synced"], message=message.message_id)


async def now(update, context):
    await update.message.reply_text("Looking…")
    await send_digest(context)


async def swap(update, context):
    """Show the next passage for one word of the digest."""
    query = update.callback_query
    if query.from_user.id != USER or query.message.message_id != context.bot_data.get("message"):
        await query.answer("That list is old.")
        return
    items = context.bot_data["items"]
    items[int(query.data)]["at"] += 1
    text, keyboard = digest(items, context.bot_data["others"], context.bot_data["synced"])
    await query.edit_message_text(text, reply_markup=keyboard, **QUIET)
    await query.answer()


async def look_up(update, context):
    word = update.message.text.strip()
    if len(word) > LONGEST_WORD:
        await update.message.reply_text("Send one word.")
        return
    snapshot = today.load(today.SNAPSHOT)
    others = today.recent(snapshot) if snapshot else frozenset()
    contexts = today.ranked(word, await asyncio.to_thread(media.contexts, word), others)
    if not contexts:
        await update.message.reply_text(f"{word}: not found in use.")
        return
    await update.message.reply_text("\n\n".join(passage(word, c, others) for c in contexts[:3]), **QUIET)


async def start(update, context):
    await update.message.reply_text(
        f"Each morning at {HOUR}:00: the words Anki has in play, each in a real passage. 🔁 swaps a "
        "passage for the next best. Send any word to see it in use. /today sends the words now.\n\n"
        "The add-on, in Anki under Tools, Add-ons, Config, takes:\n"
        f'"url": "{URL}/anki",\n"key": "{KEY}"',
    )


async def ignore(update, context):
    logging.warning("Ignored a message from user id %s", update.effective_user.id)


class Receiver(BaseHTTPRequestHandler):
    """Takes the add-on's snapshot, POST /anki with the key as a bearer token, and serves
    the widget's GET /widget."""

    def do_GET(self):
        if self.path != "/widget":
            return self.send_error(404)
        body = json.dumps(board(time.time()), ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.path != "/anki":
            return self.send_error(404)
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {KEY}".encode()):
            return self.send_error(401)
        if not 0 < size <= LIMIT:
            return self.send_error(413)
        try:
            today.save(today.checked(json.loads(self.rfile.read(size))), today.SNAPSHOT)
        except ValueError as e:
            return self.send_error(400, str(e))
        threading.Thread(target=refresh, daemon=True).start()
        self.send_response(204)
        self.end_headers()

    def log_message(self, format, *args):
        logging.info("receiver: " + format, *args)


async def setup(application):
    await application.bot.set_chat_menu_button(menu_button=MenuButtonDefault())
    await application.bot.set_my_commands([("today", "Send today's words now"), ("start", "What this does")])


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # Without a user set, it answers no one and logs who wrote, which is how the id is found.
    me = filters.User(user_id=USER or [])
    application = Application.builder().token(TOKEN).post_init(setup).build()
    application.add_handler(CommandHandler("start", start, filters=me))
    application.add_handler(CommandHandler("today", now, filters=me))
    application.add_handler(CallbackQueryHandler(swap))
    application.add_handler(MessageHandler(me & filters.TEXT & ~filters.COMMAND, look_up))
    application.add_handler(MessageHandler(~me, ignore))
    application.job_queue.run_daily(send_digest, datetime.time(HOUR, tzinfo=ZONE))
    application.run_polling()


if __name__ == "__main__":
    main()
