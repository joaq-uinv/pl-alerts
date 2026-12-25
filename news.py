"""Injuries, suspensions and doubts in the user's squad and the rival's, as FPL reports them.

Usage: python news.py [--preview]
Runs hourly and writes only when something changed since the last run.
"""
import argparse
import json
import re
import urllib.error
from html import escape
from pathlib import Path

import captures as cp
import lineup as lu
import pending as pd
import planner
from advisor import CONFIG, find_rival, next_event
from clients import GameUpdating, fetch, send

STATE = Path(__file__).with_name("news_state.json")
LINEUPS = "https://www.fantasyfootballpundit.com/fantasy-premier-league-team-news/"

PROBLEMS = {
    "knee injury": "Lesión de rodilla", "hamstring injury": "Lesión en los isquiotibiales",
    "ankle injury": "Lesión de tobillo", "thigh injury": "Lesión en el muslo",
    "calf injury": "Lesión en la pantorrilla", "groin injury": "Lesión en la ingle",
    "achilles injury": "Lesión en el tendón de Aquiles", "hip injury": "Lesión de cadera",
    "foot injury": "Lesión en el pie", "back injury": "Lesión de espalda",
    "shoulder injury": "Lesión de hombro", "shin injury": "Lesión en la tibia",
    "muscular injury": "Lesión muscular", "unspecified injury": "Lesión sin especificar",
    "head injury": "Golpe en la cabeza", "concussion": "Conmoción cerebral", "knock": "Golpe",
    "illness": "Enfermedad", "lack of match fitness": "Falta de ritmo",
}
RISKS = {"suspension_risk": "con la próxima amarilla queda suspendido",
         "loan_ineligible": "está a préstamo y no puede jugar contra su club"}
MONTHS = {m: n for n, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def _day(text):
    day, month = text.split()
    return f"{int(day):02}/{MONTHS[month]:02}"


def translate(text):
    """FPL's fixed phrases in Spanish. Anything unknown stays as FPL wrote it."""
    date = rf"(\d+ (?:{'|'.join(MONTHS)}))"
    if found := re.fullmatch(rf"Suspended until {date}", text):
        return f"Suspendido hasta el {_day(found[1])}"
    if found := re.fullmatch(r"has joined\s+(.+?) (permanently|on loan.*)", text, re.IGNORECASE):
        return f"Se fue a {'' if found[2] == 'permanently' else 'préstamo a '}{found[1]}"
    problem, _, outlook = text.partition(" - ")
    problem = PROBLEMS.get(problem.lower())
    if found := re.fullmatch(r"(\d+)% chance of playing", outlook):
        outlook = f"{found[1]}% de chances de jugar"
    elif found := re.fullmatch(rf"Expected back {date}", outlook):
        outlook = f"vuelve cerca del {_day(found[1])}"
    elif outlook == "Unknown return date":
        outlook = "sin fecha de regreso"
    else:
        return text
    return f"{problem}, {outlook}" if problem else text


def squads(bootstrap, event, config):
    """[(title, player ids)] for the user and, if there is one, the rival."""
    gameweek, me = event["id"], config["manager_id"]
    if gameweek == 1:
        return []

    def owned(manager):
        picks = lu.permanent_picks(
            lambda n: fetch(f"entry/{manager}/event/{n}/picks/"), gameweek)
        return [p["element"] for p in picks]

    deadline = event["deadline_time"]
    moves = [tuple(m) for m in pd.load(deadline)["moves"]]
    result = [("Tu equipo", planner.apply(owned(me), moves))]
    matches = fetch(f"leagues-h2h-matches/league/{config['league_id']}/"
                    f"?event={gameweek}&entry={me}")["results"]
    if rival := find_rival(matches, me):
        seen = cp.load(deadline).get("rival")
        line = cp.lineup(seen) if seen else None
        result.append((f"Tu rival, {rival[1]}",
                       line.starters + line.bench if line else owned(rival[0])))
    return result


def facts(player, gameweek):
    """What counts as news about a player."""
    chance = player["chance_of_playing_next_round"]
    risks = sorted(r["property"] for r in player.get("scout_risks") or []
                   if r["property"] in RISKS and r["gameweek"] in (None, gameweek))
    if "loan_ineligible" in risks:
        chance = 0          # FPL still reports the player as available
    return {"news": player["news"], "chance": 100 if chance is None else chance, "risks": risks}


def changed(before, now):
    """Against what was last told, if anything. A risk that goes away is not worth a message."""
    if before is None:
        return False
    return ((before["news"], before["chance"]) != (now["news"], now["chance"])
            or bool(set(now["risks"]) - set(before["risks"])))


def line(player, now, clubs):
    rows = [translate(now["news"])] if now["news"] else []
    if not rows and now["chance"] < 100:
        rows.append(f"{now['chance']}% de chances de jugar")
    rows += [RISKS[r] for r in now["risks"]]
    icon = "🔴" if now["chance"] == 0 else "🟡" if now["chance"] < 100 else (
        "🟨" if now["risks"] else "🟢")
    text = (f"{icon} <b>{escape(player['web_name'], quote=False)}</b> ({clubs[player['team']]}): "
            + escape("; ".join(rows) or "disponible", quote=False))
    link = player.get("scout_news_link") or ""
    if now["news"] and link.startswith("https://"):
        text += f' · <a href="{escape(link)}">nota del club</a>'
    return text


def read(bootstrap, event, groups):
    """{player id: facts} for everyone in the squads."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    return {p: facts(players[p], event["id"]) for _, ids in groups for p in ids}


def blocks(bootstrap, groups, current, wanted, otherwise=None):
    """One block per squad with the `wanted` players. Empty ones say `otherwise`, or are left out."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    result = []
    for title, ids in groups:
        rows = [line(players[p], current[p], clubs)
                for p in sorted(ids, key=lambda p: current[p]["chance"]) if wanted(p)]
        if rows or otherwise:
            result.append("\n".join([f"<b>{escape(title, quote=False)}</b>",
                                     *(rows or [otherwise])]))
    return result


def told():
    return json.loads(STATE.read_text())["players"] if STATE.exists() else {}


def remember(current, deadline):
    """Until the deadline, players who left a squad are kept: /deshacer can bring them back."""
    saved = json.loads(STATE.read_text()) if STATE.exists() else {}
    kept = saved["players"] if saved.get("deadline") == deadline else {}
    players = kept | {str(p): f for p, f in current.items()}
    STATE.write_text(json.dumps({"deadline": deadline, "players": players}) + "\n")


def summary(bootstrap, event, config):
    """Everyone with a problem or a change, for /noticias, and the facts told."""
    before = told()

    def matters(p):
        now = current[p]
        return now["news"] or now["chance"] < 100 or now["risks"] or changed(before.get(str(p)), now)

    groups = squads(bootstrap, event, config)
    current = read(bootstrap, event, groups)
    text = "\n\n".join([
        f"📰 <b>Novedades para la fecha {event['id']}</b>",
        *blocks(bootstrap, groups, current, matters, "🟢 Todos disponibles"),
        f'<a href="{LINEUPS}">Pronóstico de titulares</a> (no es oficial, en inglés)'])
    return text, current


def main(argv=None):
    ap = argparse.ArgumentParser(description="Injury and suspension news via Telegram")
    ap.add_argument("--preview", action="store_true", help="print the changes without sending them")
    args = ap.parse_args(argv)

    bootstrap = fetch("bootstrap-static/")
    event = next_event(bootstrap)
    if event is None:
        print("No upcoming gameweek.")
        return
    config = json.loads(CONFIG.read_text())
    try:
        groups = squads(bootstrap, event, config)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        print("The last squads are not public yet; the next run will retry.")
        return
    current = read(bootstrap, event, groups)
    before = told()
    news = blocks(bootstrap, groups, current,
                  lambda p: changed(before.get(str(p)), current[p]))
    if args.preview:
        print("\n\n".join(news) or "Nothing new.")
        return
    if news:
        send("\n\n".join(["📰 <b>Novedades</b>", *news, "Con /consejo ves cómo cambia el consejo."]))
    print(f"News sent: {len(news)} squads." if news else "Nothing new.")
    remember(current, event["deadline_time"])


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
