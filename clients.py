"""The two outside services: the FPL API (read) and Telegram (send)."""
import json
import os
import urllib.error
import urllib.request

API = "https://fantasy.premierleague.com/api/"


class GameUpdating(Exception):
    """FPL takes its API offline for a while around deadlines."""


def fetch(path):
    request = urllib.request.Request(API + path, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 503:
            raise GameUpdating("FPL is being updated; the next run will retry.") from None
        raise


def telegram(method, **payload):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/{method}"
    request = urllib.request.Request(url, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise SystemExit(f"Telegram rejected the message ({e.code}): {detail}") from None


def send(text, buttons=None):
    """`buttons` is a row of (label, data) pairs shown under the message."""
    extra = {}
    if buttons:
        extra["reply_markup"] = {"inline_keyboard": [
            [{"text": label, "callback_data": data} for label, data in buttons]]}
    telegram("sendMessage", chat_id=os.environ["TELEGRAM_CHAT_ID"], text=text,
             parse_mode="HTML", **extra)


def download(file_id):
    """The bytes of a file sent to the bot."""
    path = telegram("getFile", file_id=file_id)["file_path"]
    url = f"https://api.telegram.org/file/bot{os.environ['TELEGRAM_TOKEN']}/{path}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()
