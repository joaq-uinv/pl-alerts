"""Lineup advice for the next H2H match, sent by Telegram before each deadline.

Usage: python advisor.py [--preview] [--force]
Notices go out about 48 h and 24 h before the deadline, plus a last one about
3 h before it, only if something important changed.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import lineup as lu
from clients import GameUpdating, fetch, send
from projections import project

ROOT = Path(__file__).parent
CONFIG = ROOT / "config.json"
STATE = ROOT / "advisor_state.json"

# Hours before the deadline. The last one is 4 so that an hourly job lands at 3 to 4.
SLOTS = (48, 24, 4)
FINAL_SLOT = 4
PLAYABLE = 0.5
DAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
LINES = ((1, "ARQ"), (2, "DEF"), (3, "MED"), (4, "DEL"))


@dataclass
class Advice:
    gameweek: int
    deadline: datetime
    mine: lu.Lineup
    my_last: lu.Lineup
    rival_name: str | None
    rival_last: lu.Lineup | None       # what the rival really played last gameweek
    rival_estimate: lu.Lineup | None
    odds: lu.Odds | None


def due_slot(hours_left, last_sent):
    """The notice to send now, or None. `last_sent` is the slot already covered."""
    if hours_left <= 0:
        return None
    current = min((s for s in SLOTS if hours_left <= s), default=None)
    if current is None or (last_sent is not None and last_sent <= current):
        return None
    return current


def find_rival(matches, manager_id):
    for m in matches:
        sides = [(m["entry_1_entry"], m["entry_1_name"]), (m["entry_2_entry"], m["entry_2_name"])]
        if manager_id in (sides[0][0], sides[1][0]):
            other = sides[1] if sides[0][0] == manager_id else sides[0]
            return other if other[0] else None
    return None


def next_event(bootstrap):
    return next((e for e in bootstrap["events"] if e["is_next"]), None)


def deadline_of(event):
    return datetime.fromisoformat(event["deadline_time"].replace("Z", "+00:00"))


def advise(bootstrap, event, config):
    gameweek, me = event["id"], config["manager_id"]
    if gameweek == 1:
        raise SystemExit("No squads are public before gameweek 1.")
    fixtures = fetch("fixtures/")
    weeks = range(1, gameweek)
    with ThreadPoolExecutor(6) as pool:
        lives = dict(zip(weeks, pool.map(lambda n: fetch(f"event/{n}/live/"), weeks)))
    projections = project(bootstrap, fixtures, lives, gameweek)
    position = {p["id"]: p["element_type"] for p in bootstrap["elements"]}
    points = {p: x.points for p, x in projections.items()}
    available = {p: x.availability >= PLAYABLE for p, x in projections.items()}

    def picks_of(manager):
        return lambda n: fetch(f"entry/{manager}/event/{n}/picks/")

    my_last = lu.from_picks(lu.permanent_picks(picks_of(me), gameweek))
    matches = fetch(f"leagues-h2h-matches/league/{config['league_id']}/?event={gameweek}&entry={me}")
    rival = find_rival(matches["results"], me)
    rival_last = estimate = odds = None
    if rival:
        rival_last = lu.from_picks(picks_of(rival[0])(gameweek - 1)["picks"])
        kept = lu.from_picks(lu.permanent_picks(picks_of(rival[0]), gameweek))
        estimate = lu.estimate_rival(kept, position, points, available)
    mine = lu.best_lineup(my_last.starters + my_last.bench, position, points, estimate)
    if estimate:
        odds = lu.match_odds(mine, estimate, points)
    advice = Advice(gameweek, deadline_of(event), mine, my_last,
                    rival[1] if rival else None, rival_last, estimate, odds)
    return advice, projections


def snapshot(advice, projections):
    """What must change for the last notice to be worth sending."""
    watched = set(advice.mine.starters + advice.mine.bench)
    if advice.rival_estimate:
        watched |= set(advice.rival_estimate.starters)
    return {"starters": sorted(advice.mine.starters), "captain": advice.mine.captain,
            "doubts": {str(p): projections[p].availability for p in sorted(watched)
                       if projections[p].availability < 1}}


def number(x):
    return f"{x:.1f}".replace(".", ",")


def why(new, old, projections):
    """Main reason to start `new` over `old`, in plain Spanish."""
    a, b = projections[new], projections[old]
    if b.availability < a.availability:
        return "el otro está en duda" if b.availability else "el otro no está disponible"
    if not b.fixtures:
        return "el otro no juega esta fecha"
    fdr_a, fdr_b = (min((f[2] for f in x.fixtures), default=5) for x in (a, b))
    if a.minutes - b.minutes >= 15:
        return "se esperan más minutos"
    if fdr_a < fdr_b:
        return f"fixture más fácil (FDR {fdr_a} contra {fdr_b})"
    if a.xgi90 - b.xgi90 >= 0.05:
        return "genera más peligro de gol"
    return "mejor pronóstico general"


def build_message(advice, projections, bootstrap, zone, headline=None):
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    position = {p: x["element_type"] for p, x in players.items()}

    def name(p):
        return escape(players[p]["web_name"], quote=False)

    def doubt(p):
        a = projections[p].availability
        return "" if a == 1 else f" ⚠️{round(a * 100)}%"

    def detail(p):
        x = projections[p]
        games = ", ".join(f"{'vs' if home else '@'} {clubs[club]} FDR {fdr}"
                          for club, home, fdr in x.fixtures) or "no juega"
        return f"{games} · {number(x.points)}{doubt(p)}"

    def grouped(line):
        rows = []
        for n, label in LINES:
            who = [name(p) + (" (C)" if p == line.captain else " (V)" if p == line.vice else "")
                   for p in line.starters if position[p] == n]
            rows.append(f"{label}: {', '.join(who)}")
        return rows

    local = advice.deadline.astimezone(ZoneInfo(zone))
    mine, last = advice.mine, advice.my_last
    title = f"Fecha {advice.gameweek}"
    if advice.rival_name:
        title += f" vs {escape(advice.rival_name, quote=False)}"
    head = [f"🧠 <b>{title}</b>", f"⏰ Cierre: {DAYS[local.weekday()]} {local:%d/%m %H:%M}"]
    if headline:
        head.insert(0, f"🚨 <b>{headline}</b>")
    if advice.odds:
        o = advice.odds
        head.append(f"📊 Ganar {o.win:.0%} · empatar {o.draw:.0%} · perder {o.loss:.0%}")
        head.append(f"Pronóstico: {number(o.mine)} a {number(o.rival)} (rival estimado)")
    blocks = [head]

    rows = [f"🟢 <b>Tu equipo ({mine.formation(position)})</b>"]
    for n, label in LINES:
        rows.append(f"<b>{label}</b>")
        for p in (p for p in mine.starters if position[p] == n):
            mark = " (C)" if p == mine.captain else " (V)" if p == mine.vice else ""
            rows.append(f"{name(p)}{mark} · {detail(p)}")
    rows.append("<b>Banco, en orden</b>")
    rows += [f"{name(p)} · {detail(p)}" for p in mine.bench]
    blocks.append(rows)

    c = projections[mine.captain]
    reasons = [f"Capitán {name(mine.captain)}: {number(c.points)} pts esperados, "
               f"{c.xgi90:.2f} xG+xA por 90'.".replace(f"{c.xgi90:.2f}",
                                                       f"{c.xgi90:.2f}".replace(".", ","))]
    entering = sorted((p for p in mine.starters if p not in last.starters),
                      key=lambda p: position[p])
    leaving = sorted((p for p in last.starters if p not in mine.starters),
                     key=lambda p: position[p])
    for new, old in zip(entering, leaving):
        reasons.append(f"Entra {name(new)} por {name(old)}: {why(new, old, projections)} "
                       f"({number(projections[new].points)} contra "
                       f"{number(projections[old].points)}).")
    if not entering:
        reasons.append("Los titulares son los mismos que la fecha pasada.")
    blocks.append(["💡 <b>Por qué</b>", *reasons])

    if advice.rival_estimate:
        real, guess = advice.rival_last, advice.rival_estimate
        blocks.append([f"🔴 <b>Rival en la fecha {advice.gameweek - 1} "
                       f"({real.formation(position)})</b>", *grouped(real),
                       "Banco: " + ", ".join(name(p) for p in real.bench)])
        rows = ["🔮 <b>Rival estimado para esta fecha</b>"]
        ins = [name(p) for p in guess.starters if p not in real.starters]
        outs = [name(p) + doubt(p) for p in real.starters if p not in guess.starters]
        if ins or outs:
            rows.append(f"Entran {', '.join(ins)}; salen {', '.join(outs)}")
        else:
            rows.append("Mismos titulares que la fecha pasada")
        shared = [name(p) for p in mine.starters if p in guess.starters]
        only_him = sorted((p for p in guess.starters if p not in mine.starters),
                          key=lambda p: -projections[p].points)
        only_me = sorted((p for p in mine.starters if p not in guess.starters),
                         key=lambda p: -projections[p].points)
        rows += [f"En común: {', '.join(shared) or 'ninguno'}",
                 "Tu ventaja: " + ", ".join(f"{name(p)} {number(projections[p].points)}"
                                            for p in only_me[:4]),
                 "Su amenaza: " + ", ".join(f"{name(p)} {number(projections[p].points)}"
                                            for p in only_him[:4])]
        blocks.append(rows)

    blocks.append([f"ℹ️ Usa tu plantel de la fecha {advice.gameweek - 1}: "
                   "no ve transferencias que ya hayas hecho para esta."])
    return "\n\n".join("\n".join(b) for b in blocks)


def main(argv=None, now=None):
    ap = argparse.ArgumentParser(description="H2H lineup advice via Telegram")
    ap.add_argument("--preview", action="store_true", help="print the message without sending it")
    ap.add_argument("--force", action="store_true", help="send even if no notice is due")
    args = ap.parse_args(argv)

    bootstrap = fetch("bootstrap-static/")
    event = next_event(bootstrap)
    if event is None:
        print("No upcoming gameweek.")
        return
    deadline = deadline_of(event)
    hours = (deadline - (now or datetime.now(timezone.utc))).total_seconds() / 3600
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("deadline") != event["deadline_time"]:
        state = {}
    slot = due_slot(hours, state.get("slot"))
    if slot is None and not (args.preview or args.force):
        print(f"No notice due: {hours:.1f} h to the gameweek {event['id']} deadline.")
        return

    config = json.loads(CONFIG.read_text())
    advice, projections = advise(bootstrap, event, config)
    current = snapshot(advice, projections)
    final = slot == FINAL_SLOT and "snapshot" in state
    unchanged = final and state["snapshot"] == current
    text = build_message(advice, projections, bootstrap, config["timezone"],
                         "Cambio de último momento" if final and not unchanged else None)
    if args.preview:
        print(text)
        return
    if unchanged and not args.force:
        print("Nothing important changed since the last notice.")
    else:
        send(text)
        print(f"Advice sent: gameweek {event['id']}, {hours:.1f} h before the deadline.")
    STATE.write_text(json.dumps({"deadline": event["deadline_time"],
                                 "slot": slot or state.get("slot"),
                                 "snapshot": current}) + "\n")


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
