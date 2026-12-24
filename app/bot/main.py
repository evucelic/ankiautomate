import asyncio
import datetime
import hashlib
import hmac
import html
import json
import logging
import os
import random
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

from anki.errors import NetworkError
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, MenuButtonDefault
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from app.bot import media, sync, today

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
USER = int(os.environ.get("TELEGRAM_USER") or 0)
ZONE = ZoneInfo(os.environ.get("TIMEZONE") or "CET")
HOUR = int(os.environ.get("DIGEST_HOUR") or 8)
KEY = hmac.new(TOKEN.encode(), b"anki add-on", hashlib.sha256).hexdigest()[:32]
LIMIT = 10_000_000
# how often to look at the sync server
EVERY = datetime.timedelta(minutes=15)
# say so when the snapshot is older than this
STALE = datetime.timedelta(days=2)
# longer than this is a sentence
LONGEST_WORD = 20
# five weeks
SHOWN = 35
# cards tried before giving up, passages kept per source, days before a word repeats
TRIES, KEPT, FRESH = 5, 5, 14
HEADINGS = dict(today.KINDS)
# icon and name of each source, in button order
SOURCES = {"news": ("📰", "News"), "bookmarks": ("🔖", "Hatena"), "hearts": ("📝", "note"), "likes": ("🦋", "Bluesky")}
QUIET = {"parse_mode": ParseMode.HTML, "link_preview_options": LinkPreviewOptions(is_disabled=True)}


def amount(n):
    return f"{n / 10_000:.1f}万" if n >= 10_000 else f"{n:,}"


def credit(c):
    votes = {"likes": f"👍{amount(c.votes)}", "bookmarks": f"{amount(c.votes)} bookmarks", "hearts": f"♥{amount(c.votes)}"}
    link = f'<a href="{html.escape(c.url)}">{html.escape(c.title[:50] or c.source)}</a>'
    day = datetime.date.fromisoformat(c.date)
    return " · ".join([link, *([html.escape(c.source)] if c.title else []), *([votes[c.unit]] if c.votes else []),
                       f"{day.day} {day:%b %Y}"])


def passage(word, c, others=frozenset()):
    return f"<blockquote>{today.marked(word, c.passage, others)}</blockquote>\n{credit(c)}"


def current(item):
    """None for a word without a passage."""
    found = [c for c in item["contexts"] if c.unit == item["source"]]
    return found[item["at"].get(item["source"], 0) % len(found)] if found else None


def entry(item, others=frozenset()):
    """The word in bold, other studied words underlined, and a button per source."""
    gloss = " · ".join(html.escape(part) for part in (item["reading"], item["meaning"][:60]) if part)
    head = f"<b>{html.escape(item['word'])}</b> · <i>{HEADINGS[item['kind']]} · {html.escape(item['deck'])}</i>"
    head += f"\n<tg-spoiler>{gloss}</tg-spoiler>" if gloss else ""
    shown = current(item)
    if not shown:
        return f"{head}\n\n<i>Not found in use yet.</i>", None
    units = [c.unit for c in item["contexts"]]
    buttons = [
        InlineKeyboardButton(f"{'🔁' if unit == item['source'] else icon} {name}", callback_data=unit)
        for unit, (icon, name) in SOURCES.items()
        if units.count(unit) > (unit == item["source"])
    ]
    return f"{head}\n\n{passage(item['word'], shown, others)}", InlineKeyboardMarkup([buttons]) if buttons else None


def heading(synced):
    when = datetime.datetime.fromtimestamp(synced, ZONE)
    old = datetime.datetime.now(ZONE) - when > STALE
    return f"<b>Today's words</b>\n<i>Anki as of {when:%d %b %H:%M}" + (", sync your devices for fresher words" if old else "") + "</i>"


def pick(snapshot, kind, decks, others):
    """Skips words picked in the last FRESH days while there are others."""
    found = today.candidates(snapshot, kind, decks)
    recent = today.shown(FRESH)
    found = [item for item in found if item["word"] not in recent] or found
    by_deck = {}
    for item in found:
        by_deck.setdefault(item["deck"], []).append(item)
    tried = [item for deck in random.sample(list(by_deck), len(by_deck))
             for item in random.sample(by_deck[deck], len(by_deck[deck]))]
    first = None
    for item in tried[:TRIES]:
        ranked = today.ranked(item["word"], media.contexts(item["word"]), others)
        contexts = [c for unit in SOURCES for c in [c for c in ranked if c.unit == unit][:KEPT]]
        units = [c.unit for c in ranked]
        item = {**item, "contexts": contexts, "source": "news" if "news" in units else units[0] if units else "", "at": {}}
        if contexts:
            return item
        first = first or item
    return first


def gather(snapshot):
    others, decks = today.recent(snapshot), today.load(today.DECKS)
    words = [item for kind, _ in today.KINDS if (item := pick(snapshot, kind, decks, others))]
    return {"synced": snapshot["synced"], "words": words, "others": sorted(others | {today.form(item["word"]) for item in words}),
            "messages": {}}


def latest():
    return max(today.FOUND.glob("*.json"), default=None)


def day(path):
    found = today.load(path)
    for item in found["words"]:
        item["contexts"] = [media.Context(**c) for c in item["contexts"]]
    return found


def board(now):
    snapshot = today.load(today.SNAPSHOT)
    if not snapshot:
        return {"synced": None, "streak": 0, "reviews_today": 0, "added_today": 0, "days": [0] * SHOWN, "words": []}
    days = today.history(snapshot["stats"], now)
    path = latest()
    words = [
        {**{k: item[k] for k in ("word", "kind", "deck", "reading", "meaning")}, **(asdict(current(item)) if current(item) else {})}
        for item in (day(path)["words"] if path else [])
    ]
    return {
        "synced": datetime.datetime.fromtimestamp(snapshot["synced"], ZONE).isoformat(),
        "streak": today.streak(days["reviews"]),
        "reviews_today": days["reviews"][-1],
        "added_today": days["added"][-1],
        "days": days["reviews"][-SHOWN:],
        "words": words,
    }


async def refresh(context):
    """Reports an unexpected error once, then leaves the server alone until the next digest."""
    try:
        await asyncio.to_thread(sync.update)
        context.bot_data["stopped"] = False
    except NetworkError:
        logging.warning("The sync server does not answer")
    except Exception as e:
        logging.exception("Sync stopped")
        context.bot_data["stopped"] = True
        await context.bot.send_message(USER, f"⚠️ Anki sync stopped: {e}\nThe words stay as they were. /today tries again.")


async def watch(context):
    if not context.bot_data.get("stopped"):
        await refresh(context)


async def send_digest(context):
    await refresh(context)
    snapshot = today.load(today.SNAPSHOT)
    if not snapshot:
        await context.bot.send_message(USER, "No cards from Anki yet: sync a device first.")
        return
    found = await asyncio.to_thread(gather, snapshot)
    if not found["words"]:
        await context.bot.send_message(USER, "No words in play: nothing due or new in the chosen decks, see /decks.")
        return
    await context.bot.send_message(USER, heading(snapshot["synced"]), **QUIET)
    # no sound, the heading already had one
    for i, item in enumerate(found["words"]):
        text, keyboard = entry(item, set(found["others"]))
        message = await context.bot.send_message(USER, text, reply_markup=keyboard, disable_notification=True, **QUIET)
        found["messages"][str(message.message_id)] = i
    today.save(found, today.FOUND / f"{datetime.datetime.now(ZONE).date()}.json")


async def now(update, context):
    await update.message.reply_text("Looking…")
    await send_digest(context)


async def swap(update, context):
    """The next passage of the same source, or the best of another."""
    query = update.callback_query
    path = latest()
    found = day(path) if path and query.from_user.id == USER else None
    at = found["messages"].get(str(query.message.message_id)) if found else None
    if at is None:
        await query.answer("That list is old.")
        return
    item = found["words"][at]
    if query.data == item["source"]:
        item["at"][query.data] = item["at"].get(query.data, 0) + 1
    item["source"] = query.data
    today.save(found, path)
    text, keyboard = entry(item, set(found["others"]))
    await query.edit_message_text(text, reply_markup=keyboard, **QUIET)
    await query.answer()


def deck_buttons(names, chosen):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(("✅ " if chosen is None or name in chosen else "▫️ ") + name, callback_data=f"deck:{i}")]
        for i, name in enumerate(names)
    ])


async def decks(update, context):
    snapshot = today.load(today.SNAPSHOT)
    if not snapshot:
        await update.message.reply_text("No cards from Anki yet: sync a device first.")
        return
    await update.message.reply_text(
        "The words come from the ticked decks, of those with words due or new. Tap one to change it.",
        reply_markup=deck_buttons(today.decks(snapshot), today.load(today.DECKS)),
    )


async def toggle(update, context):
    query = update.callback_query
    snapshot = today.load(today.SNAPSHOT)
    names = today.decks(snapshot) if snapshot and query.from_user.id == USER else []
    at = int(query.data.removeprefix("deck:"))
    if at >= len(names):
        await query.answer("That list is old.")
        return
    chosen = set(today.load(today.DECKS) or names) ^ {names[at]}
    today.save(sorted(chosen), today.DECKS)
    await query.edit_message_reply_markup(deck_buttons(names, chosen))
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
        f"Each morning at {HOUR}:00: a due word and a new one from your decks, each in a real passage. "
        "The buttons under a word show another passage from each source. /decks picks the decks; "
        "/today picks two other words now. Send any word to see it in use.",
    )


async def ignore(update, context):
    logging.warning("Ignored a message from user id %s", update.effective_user.id)


class Receiver(BaseHTTPRequestHandler):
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
        self.send_response(204)
        self.end_headers()

    def log_message(self, format, *args):
        logging.info("receiver: " + format, *args)


async def setup(application):
    await application.bot.set_chat_menu_button(menu_button=MenuButtonDefault())
    await application.bot.set_my_commands([
        ("today", "Pick two other words now"), ("decks", "Choose the decks words come from"), ("start", "What this does"),
    ])


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # without a user it answers no one, but logs the id
    me = filters.User(user_id=USER or [])
    application = Application.builder().token(TOKEN).post_init(setup).build()
    application.add_handler(CommandHandler("start", start, filters=me))
    application.add_handler(CommandHandler("today", now, filters=me))
    application.add_handler(CommandHandler("decks", decks, filters=me))
    application.add_handler(CallbackQueryHandler(toggle, pattern="^deck:"))
    application.add_handler(CallbackQueryHandler(swap))
    application.add_handler(MessageHandler(me & filters.TEXT & ~filters.COMMAND, look_up))
    application.add_handler(MessageHandler(~me, ignore))
    application.job_queue.run_repeating(watch, EVERY, first=0)
    application.job_queue.run_daily(send_digest, datetime.time(HOUR, tzinfo=ZONE))
    application.run_polling()


if __name__ == "__main__":
    main()
