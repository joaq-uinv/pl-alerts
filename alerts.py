"""Telegram summary sent at the end of each Premier League gameweek.

Usage: python alerts.py [--preview] [--force]
Environment variables: TELEGRAM_TOKEN and TELEGRAM_CHAT_ID (not needed with --preview).
"""
import argparse
import json
import os
import urllib.error
import urllib.request
from collections import Counter
from html import escape
from pathlib import Path

API = "https://fantasy.premierleague.com/api/"
STATE = Path(__file__).with_name("state.json")
TOP = 5


def fetch(path):
    request = urllib.request.Request(API + path, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.load(r)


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


def latest_gameweek(events):
    """Latest gameweek that is finished with confirmed data, or None."""
    return max((e["id"] for e in events if e["finished"] and e["data_checked"]), default=None)


def season_name(events):
    start = int(events[0]["deadline_time"][:4])
    return f"{start}-{(start + 1) % 100:02d}"


def compute(fixtures, gameweek):
    """Per category: (total up to the gameweek, added in the gameweek)."""
    tables = {c: (Counter(), Counter()) for c in ("scored", "conceded", "goals", "assists", "ga")}

    def add(category, who, amount, event):
        if not amount:
            return
        total, in_gameweek = tables[category]
        total[who] += amount
        if event == gameweek:
            in_gameweek[who] += amount

    for f in fixtures:
        n = f["event"]
        if n is None or n > gameweek or not f["finished"]:
            continue
        home, away = f["team_h"], f["team_a"]
        add("scored", home, f["team_h_score"], n)
        add("conceded", away, f["team_h_score"], n)
        add("scored", away, f["team_a_score"], n)
        add("conceded", home, f["team_a_score"], n)
        for stat in f["stats"]:
            category = {"goals_scored": "goals", "assists": "assists"}.get(stat["identifier"])
            if category:
                for x in stat["h"] + stat["a"]:
                    add(category, x["element"], x["value"], n)
                    add("ga", x["element"], x["value"], n)
    return tables


def ranking(total, in_gameweek, names):
    order = sorted(total, key=lambda k: (-total[k], names[k]))
    values = [total[k] for k in order]
    lines = []
    for k in order[:TOP]:
        extra = f" (+{in_gameweek[k]})" if in_gameweek.get(k) else ""
        name = escape(names[k], quote=False)
        lines.append(f"{values.index(total[k]) + 1}. {name}  {total[k]}{extra}")
    if len(order) > TOP:
        cut_off = values[TOP:].count(values[TOP - 1])
        if cut_off:
            lines.append(f"…and {cut_off} more on {values[TOP - 1]}")
    return lines


def build_message(base, fixtures, gameweek):
    teams = {t["id"]: t["name"] for t in base["teams"]}
    players = {p["id"]: f"{p['web_name']} ({teams[p['team']]})" for p in base["elements"]}
    tables = compute(fixtures, gameweek)
    blocks = [f"⚽ <b>Premier League {season_name(base['events'])} – End of gameweek {gameweek}</b>\n"
              "Season totals (+ this gameweek)"]
    for title, category, names in (
        ("🔥 Most goals scored", "scored", teams),
        ("🥅 Most goals conceded", "conceded", teams),
        ("👟 Goals", "goals", players),
        ("🎯 Assists", "assists", players),
        ("⭐ Goals + assists", "ga", players),
    ):
        blocks.append("\n".join([f"<b>{title}</b>", *ranking(*tables[category], names)]))
    return "\n\n".join(blocks)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Premier League summary via Telegram")
    ap.add_argument("--preview", action="store_true", help="print the message without sending it")
    ap.add_argument("--force", action="store_true", help="send even if already notified")
    args = ap.parse_args(argv)

    base = fetch("bootstrap-static/")
    gameweek = latest_gameweek(base["events"])
    if gameweek is None:
        print("No gameweek has finished yet.")
        return
    state = {"season": season_name(base["events"]), "gameweek": gameweek}
    previous = json.loads(STATE.read_text()) if STATE.exists() else {}
    already_sent = (previous.get("season") == state["season"]
                    and previous.get("gameweek", 0) >= gameweek)
    if already_sent and not (args.preview or args.force):
        print(f"Gameweek {gameweek} was already notified.")
        return

    text = build_message(base, fetch("fixtures/"), gameweek)
    if args.preview:
        print(text)
        return
    send(text)
    STATE.write_text(json.dumps(state) + "\n")
    print(f"Notification sent: gameweek {gameweek}.")


if __name__ == "__main__":
    main()
