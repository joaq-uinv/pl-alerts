"""Injuries, suspensions, doubts and likely rotation in the user's squad and the rival's.

The first three come from FPL, the last from the Premier League's predicted line-ups article.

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
import predicted
from advisor import CONFIG, find_rival, next_event
from clients import GameUpdating, fetch, send

STATE = Path(__file__).with_name("news_state.json")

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
CLUB_ROWS = 18            # with the forecast, what fits in one Telegram message
FORECAST_LENGTH = 700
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


def reason(now):
    """What the facts mean, in Spanish."""
    rows = [translate(now["news"])] if now["news"] else []
    if not rows and now["chance"] < 100:
        rows.append(f"{now['chance']}% de chances de jugar")
    rows += [RISKS[r] for r in now["risks"]]
    return "; ".join(rows) or "disponible"


def club_link(player):
    """The club's article about the player's news, if FPL links one."""
    link = player.get("scout_news_link") or ""
    return link if player["news"] and link.startswith("https://") else None


def line(player, now, clubs=None):
    """`clubs` names the player's club, for messages about more than one."""
    icon = "🔴" if now["chance"] == 0 else "🟡" if now["chance"] < 100 else (
        "🟨" if now["risks"] else "🟢")
    club = f" ({clubs[player['team']]})" if clubs else ""
    text = (f"{icon} <b>{escape(player['web_name'], quote=False)}</b>{club}: "
            + escape(reason(now), quote=False))
    if link := club_link(player):
        text += f' · <a href="{escape(link)}">nota del club</a>'
    return text


def read(bootstrap, event, groups):
    """{player id: facts} for everyone in the squads."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    return {p: facts(players[p], event["id"]) for _, ids in groups for p in ids}


def blocks(bootstrap, groups, current, wanted, otherwise=None):
    """One block per squad with the `wanted` players. If none, it says `otherwise` or is left out."""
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


def saved_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def told():
    return saved_state().get("players", {})


def told_forecast(deadline):
    """{player id as text: what the article said}. Each gameweek has its own article."""
    saved = saved_state()
    return saved.get("forecast", {}) if saved.get("deadline") == deadline else {}


def remember(current, said, deadline):
    """Until the deadline, players who left a squad are kept: /deshacer can bring them back."""
    saved = saved_state()
    kept = saved["players"] if saved.get("deadline") == deadline else {}
    players = kept | {str(p): f for p, f in current.items()}
    forecast = told_forecast(deadline) | {str(p): text for p, text in said.items()}
    STATE.write_text(json.dumps({"deadline": deadline, "players": players, "forecast": forecast},
                                ensure_ascii=False) + "\n")


def read_forecast(bootstrap, event, groups):
    """(article, {player id: what it says}, problem). The other news goes out without it."""
    try:
        article = predicted.article(bootstrap, event["id"])
    except predicted.UNREADABLE as e:
        print(f"Predicted line-ups not read: {e!r}")
        return None, {}, "No pude leer el pronóstico de titulares de la Premier."
    if article is None:
        return None, {}, "La Premier todavía no publicó el pronóstico de titulares de esta fecha."
    watched = {p for _, ids in groups for p in ids}
    return article, predicted.mentions(article, bootstrap, watched), None


def forecast_block(bootstrap, groups, article, said):
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    mine, rival = (set(ids) for _, ids in [*groups, ("", ()), ("", ())][:2])
    rows = []
    for p, text in sorted(said.items(), key=lambda x: x[0] not in mine):
        whose = " y ".join(["tuyo"] * (p in mine) + ["de tu rival"] * (p in rival))
        rows.append(f"• <b>{escape(players[p]['web_name'], quote=False)}</b> "
                    f"({clubs[players[p]['team']]}), {whose}: {escape(text, quote=False)}")
    link = f'<a href="{escape(article.url)}">Nota completa</a>'
    return "\n".join(["<b>🔮 Pronóstico de la Premier</b>",
                      *(rows or ["No nombra a nadie de los dos equipos."]),
                      f"{link}. Es una opinión. El consejo no lo tiene en cuenta."])


def summary(bootstrap, event, config):
    """Everyone with a problem or a change, for /noticias, with the facts and forecasts told."""
    before = told()

    def matters(p):
        now = current[p]
        return (now["news"] or now["chance"] < 100 or now["risks"]
                or changed(before.get(str(p)), now))

    groups = squads(bootstrap, event, config)
    current = read(bootstrap, event, groups)
    article, said, problem = read_forecast(bootstrap, event, groups)
    text = "\n\n".join([
        f"📰 <b>Novedades para la fecha {event['id']}</b>",
        *blocks(bootstrap, groups, current, matters, "🟢 Todos disponibles"),
        forecast_block(bootstrap, groups, article, said) if article else problem])
    return text, current, said


def involved(player):
    """Goals and assists this season, as FPL counts them."""
    return player.get("goals_scored", 0) + player.get("assists", 0)


def club_news(bootstrap, event, club):
    """[(player, facts)] for everyone at the club with news, the least available first."""
    squad = [p for p in bootstrap["elements"] if p["team"] == club and p["status"] != "u"]
    found = [(p, facts(p, event["id"])) for p in squad]
    return sorted(((p, now) for p, now in found
                   if now["news"] or now["chance"] < 100 or now["risks"]),
                  key=lambda x: (x[1]["chance"], -involved(x[0]), x[0]["web_name"]))


def club_forecast(bootstrap, event, club):
    """What the predicted line-ups article says about the club, shortened."""
    try:
        article = predicted.article(bootstrap, event["id"])
    except predicted.UNREADABLE as e:
        print(f"Predicted line-ups not read: {e!r}")
        return "No pude leer el pronóstico de titulares de la Premier."
    if article is None:
        return "La Premier todavía no publicó el pronóstico de titulares de esta fecha."
    if club not in article.clubs:
        return "El pronóstico de titulares de la Premier no habla de este equipo."
    text = article.clubs[club]
    if len(text) > FORECAST_LENGTH:
        text = text[:FORECAST_LENGTH].rsplit(" ", 1)[0] + "…"
    return "\n".join(["<b>🔮 Pronóstico de la Premier</b>", escape(text, quote=False),
                      f'<a href="{escape(article.url)}">Nota completa</a>. Es una opinión.'])


def club_summary(bootstrap, event, club):
    """One club's injuries, suspensions and doubts, for /noticias with a club."""
    name = next(t["name"] for t in bootstrap["teams"] if t["id"] == club)
    found = club_news(bootstrap, event, club)
    blocks = [f"📰 <b>{escape(name, quote=False)}</b>, novedades para la fecha {event['id']}"]
    unsure = [p for p, now in found if now["chance"] < 100]
    total = sum(involved(p) for p in bootstrap["elements"]
                if p["team"] == club and p["status"] != "u")
    if unsure and total:
        blocks.append(f"Bajas y dudas: <b>{len(unsure)}</b>. Suman {sum(map(involved, unsure))} "
                      f"de los {total} goles y asistencias del plantel.")
    rows = [line(p, now) for p, now in found]
    shown = rows[:CLUB_ROWS]
    if len(rows) > CLUB_ROWS:
        shown.append(f"…y {len(rows) - CLUB_ROWS} más")
    blocks.append("\n".join(shown or ["🟢 Todos disponibles"]))
    return "\n\n".join([*blocks, club_forecast(bootstrap, event, club)])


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
    if news:
        news.append("Con /consejo ves cómo cambia el consejo.")
    article, said, _ = read_forecast(bootstrap, event, groups)
    already = told_forecast(event["deadline_time"])
    fresh = {p: text for p, text in said.items() if already.get(str(p)) != text}
    if fresh:
        news.append(forecast_block(bootstrap, groups, article, fresh))
    if args.preview:
        print("\n\n".join(news) or "Nothing new.")
        return
    if news:
        send("\n\n".join(["📰 <b>Novedades</b>", *news]))
    print("News sent." if news else "Nothing new.")
    remember(current, said, event["deadline_time"])


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
