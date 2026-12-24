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


def send(text):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
    payload = {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text, "parse_mode": "HTML"}
    request = urllib.request.Request(url, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30):
            pass
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise SystemExit(f"Telegram rejected the message ({e.code}): {detail}") from None
