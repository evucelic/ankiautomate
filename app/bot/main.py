"""Telegram bot: two words every morning, one due and one new, each with a passage from the
news or a blog. It keeps the passages marked as read, and looks up any word sent to it.
GET /widget on port 8000 is for the phone widget and the portfolio site.

Environment: TELEGRAM_TOKEN, TELEGRAM_USER (the only user it answers), SYNC_USER1,
DIGEST_HOUR (8), TIMEZONE (CET).
"""

import asyncio
import datetime
import html
import json
import logging
import math
import os
import random
import threading
import time
from dataclasses import asdict
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

from anki.errors import NetworkError
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, MenuButtonDefault
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from app.bot import cards, media, reads, sync, today

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
USER = int(os.environ.get("TELEGRAM_USER") or 0)
ZONE = ZoneInfo(os.environ.get("TIMEZONE") or "CET")
HOUR = int(os.environ.get("DIGEST_HOUR") or 8)
# how often to look at the sync server
EVERY = datetime.timedelta(minutes=15)
# say so when the snapshot is older than this
STALE = datetime.timedelta(days=2)
# longer than this is a sentence
LONGEST_WORD = 20
# passages of one word that fit in a message
MOST = 8
# five weeks
SHOWN = 35
# cards tried before giving up, passages kept per source, days before a word repeats
TRIES, KEPT, FRESH = 5, 10, 14
# words marked Hard that the widget takes turns with
AGAIN = 12
# how many of the due words are ones Hard was pressed on lately
HARD = Fraction(2, 3)
HEADINGS = dict(today.KINDS)
# icon and name of each source, in button order
SOURCES = {"news": ("📰", "News"), "blogs": ("📝", "Blogs")}
NAMES = {unit: name for unit, (_, name) in SOURCES.items()}
QUIET = {"parse_mode": ParseMode.HTML, "link_preview_options": LinkPreviewOptions(is_disabled=True)}


def amount(n):
    return f"{n / 10_000:.1f}万" if n >= 10_000 else f"{n:,}"


def credit(c):
    link = f'<a href="{html.escape(c.url)}">{html.escape(c.title[:50] or c.source)}</a>'
    day = datetime.date.fromisoformat(c.date)
    return " · ".join([link, *([html.escape(c.source)] if c.title else []), *([f"♥{amount(c.votes)}"] if c.votes else []),
                       f"{day.day} {day:%b %Y}"])


def passage(word, c, others=frozenset()):
    return f"<blockquote>{today.marked(word, c.passage, others)}</blockquote>\n{credit(c)}"


def current(item):
    """None for a word without a passage."""
    found = [c for c in item["contexts"] if c.unit == item["source"]]
    return found[item["at"].get(item["source"], 0) % len(found)] if found else None


def summary(item):
    """The word with the passage shown."""
    shown = current(item)
    return {**{k: item[k] for k in ("word", "kind", "deck", "reading", "meaning")}, **(asdict(shown) if shown else {})}


def title(item):
    return f"<b>{html.escape(item['word'])}</b> · <i>{HEADINGS[item['kind']]} · {html.escape(item['deck'])}</i>"


def entry(item, others=frozenset()):
    """The word in bold, other studied words underlined, a button per source and one for read."""
    gloss = " · ".join(html.escape(part) for part in (item["reading"], item["meaning"][:60]) if part)
    head = title(item) + (f"\n<tg-spoiler>{gloss}</tg-spoiler>" if gloss else "")
    shown = current(item)
    if not shown:
        return f"{head}\n\n<i>Not found in use yet.</i>", None
    units = [c.unit for c in item["contexts"]]
    buttons = [
        InlineKeyboardButton(f"{'🔁' if unit == item['source'] else icon} {name}", callback_data=f"{unit}:{item['id']}")
        for unit, (icon, name) in SOURCES.items()
        if units.count(unit) > (unit == item["source"])
    ]
    read = "✅" if reads.has(summary(item)) else "▫️"
    buttons.append(InlineKeyboardButton(f"{read} Read", callback_data=f"read:{item['id']}"))
    return f"{head}\n\n{passage(item['word'], shown, others)}", InlineKeyboardMarkup([buttons])


def heading(synced):
    when = datetime.datetime.fromtimestamp(synced, ZONE)
    old = datetime.datetime.now(ZONE) - when > STALE
    return f"<b>Today's words</b>\n<i>Anki as of {when:%d %b %H:%M}" + (", sync your devices for fresher words" if old else "") + "</i>"


def best(contexts, most):
    return [c for unit in SOURCES for c in [c for c in contexts if c.unit == unit][:most]]


def odds(item, pool, found):
    """Of each step of the draw, for /methodology."""
    shares = {"hard": ("Hard words", str(HARD)), "due": ("Recent words", str(1 - HARD))}
    share = [shares[pool]] if len(found) > 1 and all(found.values()) else []
    deck = [other for other in found[pool] if other["deck"] == item["deck"]]
    return [*share, ("deck", f"{len(deck)}/{len(found[pool])}"), ("word", f"{today.weight(item)}/{sum(map(today.weight, deck))}")]


def pick(snapshot, kind, decks, others):
    """Skips words picked in the last FRESH days while there are others."""
    pools = today.POOLS[kind]
    pools = pools if random.random() < HARD else pools[::-1]
    every = {pool: today.candidates(snapshot, pool, decks) for pool in pools}
    recent = today.shown(FRESH)
    fresh = {pool: [item for item in items if item["word"] not in recent] for pool, items in every.items()}
    found = fresh if any(fresh.values()) else every
    tried = [(pool, item) for pool, items in found.items() for item in today.shuffled(items)]
    first, missed = None, []
    for pool, item in tried[:TRIES]:
        contexts = best(today.ranked(item["word"], media.contexts(item["word"]), others), KEPT)
        item = {**item, "kind": kind, "contexts": contexts, "source": contexts[0].unit if contexts else "", "at": {},
                "odds": odds(item, pool, found), "missed": missed[:]}
        if contexts:
            return item
        first = first or item
        missed.append(item["word"])
    return first


def gather(snapshot, name):
    others, decks = today.recent(snapshot), today.load(today.DECKS)
    words = [item for kind, _ in today.KINDS if (item := pick(snapshot, kind, decks, others))]
    return {"synced": snapshot["synced"], "words": [{**item, "id": f"{name}:{i}"} for i, item in enumerate(words)],
            "others": sorted(others | {today.form(item["word"]) for item in words})}


def latest():
    return max(today.FOUND.glob("*.json"), default=None)


def day(path):
    found = today.load(path)
    for item in found["words"]:
        item["contexts"] = [media.Context(**c) for c in item["contexts"]]
    return found


def board(now):
    """The portfolio site also gets the past year."""
    snapshot = today.load(today.SNAPSHOT)
    if not snapshot:
        return {"synced": None, "streak": 0, "reviews_today": 0, "added_today": 0, "days": [0] * SHOWN,
                "year": {"reviews": [0] * today.DAYS, "added": 0}, "words": [], "again": []}
    days = today.history(snapshot["stats"], now)
    path = latest()
    return {
        "synced": datetime.datetime.fromtimestamp(snapshot["synced"], ZONE).isoformat(),
        "streak": today.streak(days["reviews"]),
        "reviews_today": days["reviews"][-1],
        "added_today": days["added"][-1],
        "days": days["reviews"][-SHOWN:],
        "year": {"reviews": days["reviews"], "added": sum(days["added"])},
        "words": [summary(item) for item in (day(path)["words"] if path else [])],
        "again": [{k: item[k] for k in ("word", "reading", "meaning")}
                  for item in today.candidates(snapshot, "hard", today.load(today.DECKS))[:AGAIN]],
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
    name = f"{datetime.datetime.now(ZONE):%Y-%m-%dT%H%M%S}"
    found = await asyncio.to_thread(gather, snapshot, name)
    if not found["words"]:
        await context.bot.send_message(USER, "No words in play: nothing due or new in the chosen decks, see /decks.")
        return
    today.save(found, today.FOUND / f"{name}.json")
    await context.bot.send_message(USER, heading(snapshot["synced"]), **QUIET)
    # no sound, the heading already had one
    for item in found["words"]:
        text, keyboard = entry(item, set(found["others"]))
        await context.bot.send_message(USER, text, reply_markup=keyboard, disable_notification=True, **QUIET)


async def now(update, context):
    await update.message.reply_text("Looking…")
    await send_digest(context)


async def press(update, context):
    """The next passage of the same source, the best of another, or the one shown read or unread."""
    query = update.callback_query
    button, _, place = query.data.partition(":")
    name, _, at = place.partition(":")
    path = today.FOUND / f"{name}.json"
    if query.from_user.id != USER or not at or not path.exists():
        await query.answer("That list is old.")
        return
    found = day(path)
    item = found["words"][int(at)]
    if button == "read":
        reads.toggle(summary(item), datetime.datetime.now(ZONE).isoformat(timespec="seconds"))
    else:
        if button == item["source"]:
            item["at"][button] = item["at"].get(button, 0) + 1
        item["source"] = button
        today.save(found, path)
    text, keyboard = entry(item, set(found["others"]))
    # by id, since the query of an old message comes without the message
    await context.bot.edit_message_text(text, USER, query.message.message_id, reply_markup=keyboard, **QUIET)
    await query.answer()


def reason(item):
    """The answers given so far, and the odds of the draw."""
    answers = " · ".join(f"{name} {n}" for name, n in zip(("Again", "Hard", "Good", "Easy"), item["answers"]) if n)
    steps = " × ".join(f"{step} {chance}" for step, chance in item["odds"])
    total = math.prod(Fraction(chance) for _, chance in item["odds"])
    lines = [title(item), answers or "No answers yet", f"{steps} = {float(total):.1%}"]
    if item["missed"]:
        lines.append(f"Skipped, no article: {html.escape('、'.join(item['missed']))}")
    return "\n".join(lines)


METHOD = f"""<b>How words are drawn</b>
Due: {HARD} pressed Hard in the last 90 days, {1 - HARD} started in the last 30
New: next in Anki's queue
Up to {cards.PER_DECK} per deck, none from the last {FRESH} days
1. Random deck, odds = its words in the draw
2. Random word, odds = 1 + Hard presses
3. No article: next word, up to {TRIES} tries"""


async def methodology(update, context):
    path = latest()
    reasons = [reason(item) for item in today.load(path)["words"] if "odds" in item] if path else []
    await update.message.reply_text("\n\n".join([*reasons, METHOD]), **QUIET)


def month_page(month):
    """With buttons for the months before and after that have something."""
    months = reads.months()
    at = months.index(month)
    names = {m: f"{datetime.date.fromisoformat(m + '-01'):%B}" for m in months}
    near = [(f"‹ {names[m]}", m) for m in months[:at][-1:]] + [(f"{names[m]} ›", m) for m in months[at + 1:][:1]]
    buttons = [InlineKeyboardButton(label, callback_data=f"month:{m}") for label, m in near]
    return reads.report(month, NAMES), InlineKeyboardMarkup([buttons]) if buttons else None


async def history(update, context):
    """The latest month, or the passages read for a word."""
    word = "".join(context.args)
    if word:
        found = "\n\n".join(passage(word, c) for c in reads.of(word)[-MOST:])
        await update.message.reply_text(found or f"{html.escape(word)}: nothing read yet.", **QUIET)
        return
    months = reads.months()
    if not months:
        await update.message.reply_text("Nothing read yet: tap Read under a passage.")
        return
    text, keyboard = month_page(months[-1])
    await update.message.reply_text(text, reply_markup=keyboard, **QUIET)


async def turn(update, context):
    query = update.callback_query
    month = query.data.removeprefix("month:")
    if query.from_user.id != USER or month not in reads.months():
        await query.answer("Nothing read then.")
        return
    text, keyboard = month_page(month)
    await context.bot.edit_message_text(text, USER, query.message.message_id, reply_markup=keyboard, **QUIET)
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
    await update.message.reply_text("\n\n".join(passage(word, c, others) for c in best(contexts, 2)), **QUIET)


async def start(update, context):
    await update.message.reply_text(
        f"Each morning at {HOUR}:00: a due word and a new one from your decks, each in a real passage. "
        "The buttons under a word show another passage from each source, and Read keeps the passage. "
        "/history shows what you read each month, and /history with a word the passages you read for it. "
        "/methodology says how the last words were drawn. /decks picks the decks; "
        "/today picks two other words now. Send any word to see it in use.",
    )


async def ignore(update, context):
    logging.warning("Ignored a message from user id %s", update.effective_user.id)


class Widget(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/widget":
            return self.send_error(404)
        body = json.dumps(board(time.time()), ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        logging.info("widget: " + format, *args)


async def setup(application):
    await application.bot.set_chat_menu_button(menu_button=MenuButtonDefault())
    await application.bot.set_my_commands([
        ("today", "Pick two other words now"), ("methodology", "How the last words were drawn"),
        ("history", "What you read, by month"), ("decks", "Choose the decks words come from"), ("start", "What this does"),
    ])


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Widget)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # without a user it answers no one, but logs the id
    me = filters.User(user_id=USER or [])
    application = Application.builder().token(TOKEN).post_init(setup).build()
    application.add_handler(CommandHandler("start", start, filters=me))
    application.add_handler(CommandHandler("today", now, filters=me))
    application.add_handler(CommandHandler("decks", decks, filters=me))
    application.add_handler(CommandHandler("methodology", methodology, filters=me))
    application.add_handler(CommandHandler("history", history, filters=me))
    application.add_handler(CallbackQueryHandler(toggle, pattern="^deck:"))
    application.add_handler(CallbackQueryHandler(turn, pattern="^month:"))
    application.add_handler(CallbackQueryHandler(press))
    application.add_handler(MessageHandler(me & filters.TEXT & ~filters.COMMAND, look_up))
    application.add_handler(MessageHandler(~me, ignore))
    application.job_queue.run_repeating(watch, EVERY, first=0)
    application.job_queue.run_daily(send_digest, datetime.time(HOUR, tzinfo=ZONE))
    application.run_polling()


if __name__ == "__main__":
    main()
