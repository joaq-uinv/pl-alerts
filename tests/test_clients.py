import io
import json
import subprocess
import sys
from email import message_from_bytes

import clients


def test_album_attaches_every_picture(monkeypatch):
    requests = []

    def urlopen(request, timeout):
        requests.append(request)
        return io.BytesIO(b'{"ok": true, "result": []}')
    monkeypatch.setattr(clients.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("TELEGRAM_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "7")
    clients.send_album([b"\x89PNG one", b"\x89PNG\r\ntwo"])
    kind = requests[0].get_header("Content-type")
    parts = message_from_bytes(f"Content-Type: {kind}\r\n\r\n".encode() + requests[0].data)
    fields = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
              for p in parts.get_payload()}
    assert [m["media"] for m in json.loads(fields["media"])] == [
        "attach://photo0", "attach://photo1"]
    assert fields["chat_id"] == b"7" and fields["photo1"] == b"\x89PNG\r\ntwo"


def test_scheduled_review_runs_without_pillow():
    code = "import sys; sys.modules['PIL'] = None; import alerts, review"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_a_page_opens_inside_telegram_only_in_private_chats(monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "7")
    [row] = clients._keyboard([("Sí", "yes:1"), ("Ver", "https://a.b/")])["reply_markup"]["inline_keyboard"]
    assert row == [{"text": "Sí", "callback_data": "yes:1"},
                   {"text": "Ver", "web_app": {"url": "https://a.b/"}}]
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "-100")
    assert clients._button("Ver", "https://a.b/") == {"text": "Ver", "url": "https://a.b/"}
