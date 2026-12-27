"""Telegram summary sent at the end of each Premier League gameweek.

Usage: python alerts.py [--preview] [--force]
Environment variables: TELEGRAM_TOKEN and TELEGRAM_CHAT_ID (not needed with --preview).
"""
import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

import clubs
from clients import GameUpdating, fetch, send

STATE = Path(__file__).with_name("state.json")
TOP = 5


def latest_gameweek(events):
    """Latest gameweek that is finished with confirmed data, or None."""
    return max((e["id"] for e in events if e["finished"] and e["data_checked"]), default=None)


def season_name(events):
    start = int(events[0]["deadline_time"][:4])
    return f"{start}-{(start + 1) % 100:02d}"


def compute(fixtures, gameweek):
    """Per category: (total up to the gameweek, added in the gameweek)."""
    tables = {c: (Counter(), Counter()) for c in ("goals", "assists", "ga")}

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
            lines.append(f"…y {cut_off} más con {values[TOP - 1]}")
    return lines


def build_messages(base, fixtures, lives, gameweek):
    """The clubs that scored most, the ones that conceded most, and the top players."""
    teams = {t["id"]: t["name"] for t in base["teams"]}
    players = {p["id"]: f"{p['web_name']} ({teams[p['team']]})" for p in base["elements"]}
    tables = compute(fixtures, gameweek)
    scored, conceded = clubs.messages(base, fixtures, lives, gameweek)
    season = season_name(base["events"])
    heading = f"⚽ <b>Premier League {season} – Fin de la fecha {gameweek}</b>"
    blocks = [f"Jugadores, hasta la fecha {gameweek} (+ en esa fecha)"]
    for title, category, names in (
        ("👟 Goles", "goals", players),
        ("🎯 Asistencias", "assists", players),
        ("⭐ Goles + asistencias", "ga", players),
    ):
        blocks.append("\n".join([f"<b>{title}</b>", *ranking(*tables[category], names)]))
    return [f"{heading}\n\n{scored}", conceded, "\n\n".join(blocks)]


def fetch_lives(gameweek):
    """{gameweek: every player's points and minutes} up to the given one."""
    past = range(1, gameweek + 1)
    with ThreadPoolExecutor(6) as pool:
        return dict(zip(past, pool.map(lambda n: fetch(f"event/{n}/live/"), past)))


def current_messages(base, club=None):
    """The summary for the latest confirmed gameweek, or nothing before the first one.

    With a club id, only that club's.
    """
    gameweek = latest_gameweek(base["events"])
    if gameweek is None:
        return []
    fixtures, lives = fetch("fixtures/"), fetch_lives(gameweek)
    if club is not None:
        return [clubs.club_message(base, fixtures, lives, gameweek, club)]
    return build_messages(base, fixtures, lives, gameweek)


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

    messages = current_messages(base)
    if args.preview:
        print("\n\n".join(messages))
        return
    for text in messages:
        send(text)
    STATE.write_text(json.dumps(state) + "\n")
    print(f"Notification sent: gameweek {gameweek}.")


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
