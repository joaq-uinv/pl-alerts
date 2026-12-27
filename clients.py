"""The two outside services: the FPL API (read) and Telegram (send)."""
import json
import os
import urllib.error
import urllib.request
import uuid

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


def telegram(method, files=None, **payload):
    """Call the Bot API. `files` maps names to PNG bytes, for the payload to attach."""
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/{method}"
    body, kind = json.dumps(payload).encode(), "application/json"
    if files:
        boundary = uuid.uuid4().hex
        parts = [(f'name="{k}"', v if isinstance(v, str) else json.dumps(v))
                 for k, v in payload.items()]
        parts += [(f'name="{k}"; filename="{k}.png"\r\nContent-Type: image/png', v)
                  for k, v in files.items()]
        body = b"".join(
            f"--{boundary}\r\nContent-Disposition: form-data; {head}\r\n\r\n".encode()
            + (value.encode() if isinstance(value, str) else value) + b"\r\n"
            for head, value in parts) + f"--{boundary}--\r\n".encode()
        kind = f"multipart/form-data; boundary={boundary}"
    request = urllib.request.Request(url, body, {"Content-Type": kind})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise SystemExit(f"Telegram rejected the message ({e.code}): {detail}") from None


def _button(label, data):
    if not data.startswith("https://"):
        return {"text": label, "callback_data": data}
    # A page opens inside Telegram, except in groups, where Telegram only allows a plain link.
    private = not os.environ["TELEGRAM_CHAT_ID"].startswith("-")
    return {"text": label, **({"web_app": {"url": data}} if private else {"url": data})}


def _keyboard(buttons):
    """`buttons` is a row of (label, data or address of a page) pairs shown under the message."""
    return {"reply_markup": {"inline_keyboard": [
        [_button(*b) for b in buttons]]}} if buttons else {}


def send(text, buttons=None):
    telegram("sendMessage", chat_id=os.environ["TELEGRAM_CHAT_ID"], text=text,
             parse_mode="HTML", **_keyboard(buttons))


def send_photo(png, caption, buttons=None):
    telegram("sendPhoto", {"photo": png}, chat_id=os.environ["TELEGRAM_CHAT_ID"],
             caption=caption, parse_mode="HTML", **_keyboard(buttons))


def send_album(pictures):
    """Two to ten PNG images in one message."""
    files = {f"photo{i}": png for i, png in enumerate(pictures)}
    telegram("sendMediaGroup", files, chat_id=os.environ["TELEGRAM_CHAT_ID"],
             media=[{"type": "photo", "media": f"attach://{name}"} for name in files])


def download(file_id):
    """The bytes of a file sent to the bot."""
    path = telegram("getFile", file_id=file_id)["file_path"]
    url = f"https://api.telegram.org/file/bot{os.environ['TELEGRAM_TOKEN']}/{path}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()
