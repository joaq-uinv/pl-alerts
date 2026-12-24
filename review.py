"""Compare the advice with what really happened, once a gameweek's data is confirmed.

Usage: python review.py [--preview]
"""
import argparse
import json
from html import escape

import journal
import lineup as lu
from advisor import CONFIG, find_rival
from alerts import latest_gameweek, season_name
from clients import GameUpdating, fetch, send


def result(mine, rival):
    return "ganado" if mine > rival else "empatado" if mine == rival else "perdido"


def real_points(picks):
    h = picks["entry_history"]
    return h["points"] - h["event_transfers_cost"]


def assess(entry, picks, position, stats):
    """Real points of the advice, using the chip the user really played.

    `lineup` isolates the choice of starters and captain; `full` adds the advised
    transfers and hits. A Wildcard is left out: no squad was proposed.
    """
    chip = picks["active_chip"]
    cost = picks["entry_history"]["event_transfers_cost"]

    def points(line, active):
        return lu.score(lu.Lineup(**line), position, stats,
                        captain_multiplier=3 if active == "3xc" else 2,
                        bench_boost=active == "bboost")

    return {"real": real_points(picks),
            "lineup": points(entry["lineup"], chip) - cost,
            "full": points(entry["full"], "3xc" if entry["chip"] == "3xc" else chip)
            - lu.HIT_COST * entry["hits"]}


def build_message(gameweek, entry, outcome, log, names):
    o = outcome
    rows = [f"📋 <b>Balance de la fecha {gameweek}</b>"]
    if o["rival"] is not None:
        rows.append(f"Vos {o['real']} – {o['rival']} {escape(o['rival_name'], quote=False)}: "
                    f"<b>{result(o['real'], o['rival'])}</b>")
        if entry["win"] is not None:
            rows.append(f"Te daba {entry['win']:.0%} de ganar")
    else:
        rows.append(f"Sumaste {o['real']} puntos")

    def compare(label, value):
        text = f"{label}: {value} ({value - o['real']:+d})"
        if o["rival"] is not None and result(value, o["rival"]) != result(o["real"], o["rival"]):
            text += f", el cruce era <b>{result(value, o['rival'])}</b>"
        return text

    rows += ["", "<b>Si seguías el consejo</b>",
             compare("Alineación y capitán", o["lineup"])]
    if entry["moves"] or entry["chip"] == "3xc":
        extras = [f"{names[a]} → {names[b]}" for a, b in entry["moves"]]
        if entry["chip"] == "3xc":
            extras.append("Triple Captain")
        rows.append(compare(f"Más {', '.join(extras)}", o["full"]))

    done = [e["outcome"] for e in log["gameweeks"].values() if "outcome" in e]
    real, line, full = (sum(d[k] for d in done) for k in ("real", "lineup", "full"))
    rows += ["", f"<b>Acumulado en {len(done)} {'fecha' if len(done) == 1 else 'fechas'}</b>",
             f"Vos {real} · solo alineación {line} ({line - real:+d}) · "
             f"consejo completo {full} ({full - real:+d})"]
    return "\n".join(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Review of past advice via Telegram")
    ap.add_argument("--preview", action="store_true", help="print the review without sending it")
    args = ap.parse_args(argv)

    bootstrap = fetch("bootstrap-static/")
    log = journal.load(season_name(bootstrap["events"]))
    last = latest_gameweek(bootstrap["events"]) or 0
    due = [int(n) for n, e in log["gameweeks"].items() if int(n) <= last and "outcome" not in e]
    if not due:
        print("No advice to review.")
        return

    config = json.loads(CONFIG.read_text())
    me = config["manager_id"]
    position = {p["id"]: p["element_type"] for p in bootstrap["elements"]}
    names = {p["id"]: escape(p["web_name"], quote=False) for p in bootstrap["elements"]}
    for n in sorted(due):
        entry = log["gameweeks"][str(n)]
        stats = {e["id"]: e["stats"] for e in fetch(f"event/{n}/live/")["elements"]}
        matches = fetch(f"leagues-h2h-matches/league/{config['league_id']}/?event={n}&entry={me}")
        rival = find_rival(matches["results"], me)
        outcome = assess(entry, fetch(f"entry/{me}/event/{n}/picks/"), position, stats)
        outcome["rival"] = (real_points(fetch(f"entry/{rival[0]}/event/{n}/picks/"))
                            if rival else None)
        outcome["rival_name"] = rival[1] if rival else None
        entry["outcome"] = outcome
        text = build_message(n, entry, outcome, log, names)
        if args.preview:
            print(text)
            continue
        send(text)
        journal.save(log)
        print(f"Review sent: gameweek {n}.")


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
