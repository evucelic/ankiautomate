"""Sends the cards in play to the Telegram bot after each sync, for its daily passages."""

import json
import urllib.request

from aqt import gui_hooks, mw
from aqt.utils import tooltip

from . import cards


def send():
    config = mw.addonManager.getConfig(__name__)
    if not mw.col or not config["key"]:
        return
    if not config["url"].startswith("https://"):
        tooltip("Anki words: the bot's url must start with https://")
        return
    body = json.dumps(cards.snapshot(mw.col)).encode()
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {config['key']}"}
    request = urllib.request.Request(config["url"], body, headers)

    def post():
        urllib.request.urlopen(request, timeout=30).close()

    def done(future):
        try:
            future.result()
        except Exception as e:
            tooltip(f"Anki words: not sent to the bot ({e})")

    mw.taskman.run_in_background(post, done, uses_collection=False)


gui_hooks.sync_did_finish.append(send)
