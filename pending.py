"""Transfers and chips the user already played in FPL, which public data does not show.

The bot records them with /hice. They add up, and expire at the deadline.
"""
import json
import re
from collections import Counter
from pathlib import Path

from names import Rejected, label, normalize, pick_one

FILE = Path(__file__).with_name("pending.json")
CHIPS = {"triple captain": "3xc", "wildcard": "wildcard"}

USAGE = ("Contame lo que ya hiciste en FPL, así:\n"
         "/hice De Cuyper por Vuskovic\n"
         "/hice De Cuyper por Vuskovic, Muharemovic por Calafiori\n"
         "/hice triple captain\n\n"
         "Primero va el que compraste. Con /deshacer borro todo lo que me contaste.")


def load(deadline):
    """What was recorded for this deadline: {"moves": [[out, in], ...], "chip": ...}."""
    saved = json.loads(FILE.read_text()) if FILE.exists() else {}
    if saved.get("deadline") != deadline:
        saved = {}
    return {"deadline": deadline, "moves": saved.get("moves", []), "chip": saved.get("chip")}


def save(state):
    FILE.write_text(json.dumps(state) + "\n")


def merge(moves):
    """Collapse chains: A to B and then B to C is a single transfer, A to C."""
    result = {}
    for out, into in moves:
        origin = next((o for o, i in result.items() if i == out), out)
        result[origin] = into
    return [[o, i] for o, i in result.items() if o != i]


def parse(text, squad, bootstrap):
    """(moves, chip) from "A por B, C por D, triple captain". `squad` is the current one."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    squad, moves, chip = set(squad), [], None
    for part in (p.strip() for p in re.split(r"[,;\n]", text)):
        if not part:
            continue
        if normalize(part) in CHIPS:
            chip = CHIPS[normalize(part)]
            continue
        found = re.fullmatch(r"(.+?)\s+por\s+(.+)", part, re.IGNORECASE)
        if not found:
            raise Rejected(f"No entendí \"{part}\". {USAGE}")
        out = pick_one(found[2], bootstrap, lambda p: p in squad, "no está en tu equipo.")
        into = pick_one(found[1], bootstrap, lambda p: p not in squad, "ya está en tu equipo.")
        if players[out]["element_type"] != players[into]["element_type"]:
            raise Rejected(f"{label(into, bootstrap)} y {label(out, bootstrap)} no juegan en la "
                           "misma posición.")
        squad = squad - {out} | {into}
        moves.append([out, into])
    if not moves and not chip:
        raise Rejected(USAGE)
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    crowded = [clubs[c] for c, n in Counter(players[p]["team"] for p in squad).items() if n > 3]
    if crowded:
        raise Rejected(f"Quedarían más de 3 jugadores de {', '.join(crowded)}.")
    return moves, chip
