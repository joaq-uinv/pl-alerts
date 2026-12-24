"""Record transfers already made for the next gameweek, which public data does not show.

Usage: python pending.py --out "A, B" --in "C, D" [--chip "Triple Captain"] [--clear]
Each call adds to what was recorded before. Everything expires at the deadline.
"""
import argparse
import json
import sys
from collections import Counter
from html import escape
from pathlib import Path

import lineup as lu
from clients import GameUpdating, fetch, send
from names import find_players

ROOT = Path(__file__).parent
FILE = ROOT / "pending.json"
CHIPS = {"none": None, "Triple Captain": "3xc", "Wildcard": "wildcard"}


class Rejected(Exception):
    """The request makes no sense; the message is shown to the user, in Spanish."""


def load(deadline):
    """What was recorded for this deadline: {"moves": [[out, in], ...], "chip": ...}."""
    saved = json.loads(FILE.read_text()) if FILE.exists() else {}
    if saved.get("deadline") != deadline:
        saved = {}
    return {"deadline": deadline, "moves": saved.get("moves", []), "chip": saved.get("chip")}


def merge(moves):
    """Collapse chains: A to B and then B to C is a single transfer, A to C."""
    result = {}
    for out, into in moves:
        origin = next((o for o, i in result.items() if i == out), out)
        result[origin] = into
    return [[o, i] for o, i in result.items() if o != i]


def split(text):
    return [name.strip() for name in text.split(",") if name.strip()]


def pair(outs, ins, squad, bootstrap):
    """Match the names typed with players and pair them by position."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}

    def label(p):
        return f"{players[p]['web_name']} ({clubs[players[p]['team']]})"

    def one(entry, among, where):
        found = find_players(entry, bootstrap)
        ids = {p for p in found if among(p)}
        if not ids:
            raise Rejected(f"{entry}: " + (where if found else "no encontré a ese jugador."))
        if len(ids) > 1:
            options = ", ".join(sorted(label(p) for p in ids))
            raise Rejected(f"{entry}: hay más de uno. Escribilo así: {options}.")
        return ids.pop()

    if len(outs) != len(ins):
        raise Rejected(f"Salen {len(outs)} y entran {len(ins)}: tienen que ser la misma cantidad.")
    leaving = [one(e, lambda p: p in squad, "no está en tu equipo.") for e in outs]
    arriving = [one(e, lambda p: p not in squad, "ya está en tu equipo.") for e in ins]
    if len(set(leaving)) < len(leaving) or len(set(arriving)) < len(arriving):
        raise Rejected("Hay un jugador repetido.")

    moves = []
    for out in leaving:
        match = next((p for p in arriving
                      if players[p]["element_type"] == players[out]["element_type"]), None)
        if match is None:
            raise Rejected(f"{label(out)}: no hay un reemplazo de la misma posición.")
        arriving.remove(match)
        moves.append([out, match])

    swap = dict(moves)
    per_club = Counter(players[swap.get(p, p)]["team"] for p in squad)
    crowded = [clubs[c] for c, n in per_club.items() if n > 3]
    if crowded:
        raise Rejected(f"Quedarían más de 3 jugadores de {', '.join(crowded)}.")
    return moves


def main(argv=None):
    ap = argparse.ArgumentParser(description="Record pending FPL transfers")
    ap.add_argument("--out", default="", help="players sold, separated by commas")
    ap.add_argument("--in", dest="into", default="", help="players bought, separated by commas")
    ap.add_argument("--chip", choices=CHIPS, default="none", help="chip active this gameweek")
    ap.add_argument("--clear", action="store_true", help="forget what was recorded before")
    args = ap.parse_args(argv)

    bootstrap = fetch("bootstrap-static/")
    event = next((e for e in bootstrap["events"] if e["is_next"]), None)
    if event is None:
        raise Rejected("No hay una próxima fecha.")
    state = load(event["deadline_time"])
    if args.clear:
        state.update(moves=[], chip=None)

    me = json.loads((ROOT / "config.json").read_text())["manager_id"]
    last = lu.permanent_picks(lambda n: fetch(f"entry/{me}/event/{n}/picks/"), event["id"])
    swap = dict(state["moves"])
    squad = {swap.get(p["element"], p["element"]) for p in last}
    state["moves"] = merge(state["moves"] + pair(split(args.out), split(args.into), squad,
                                                 bootstrap))
    state["chip"] = CHIPS[args.chip] or state["chip"]
    FILE.write_text(json.dumps(state) + "\n")
    print(f"Recorded for gameweek {event['id']}: {len(state['moves'])} transfers, "
          f"chip {state['chip']}.")


if __name__ == "__main__":
    try:
        main()
    except Rejected as e:
        send(f"❌ <b>No cargué los cambios</b>\n{escape(str(e), quote=False)}")
        sys.exit(f"Rejected: {e}")
    except GameUpdating as e:
        send("❌ <b>No cargué los cambios</b>\nFPL se está actualizando. Probá más tarde.")
        sys.exit(str(e))
