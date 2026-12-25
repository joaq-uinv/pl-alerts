"""Turning a screenshot of an FPL team into a lineup the user can confirm."""
import base64
import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel

import claude
import lineup as lu
from names import Rejected, label, normalize, pick_one

SQUAD_SHAPE = {1: 2, 2: 5, 3: 5, 4: 3}

SYSTEM = """You read screenshots of a Fantasy Premier League (FPL) team, in any language.

Report only what the image shows:
- starters: the 11 players on the pitch. bench: the 4 below, in order, goalkeeper first.
- name: as printed. If it is cut off, complete it from the list of likely players.
- opponent: the fixture printed under the player, such as "WOL (A)", or null.
- captain and vice: the names of the players marked C and V, or null if there is no mark.
- chip: the chip shown as active for this gameweek, or "none".
- screen: "pick_team" if it is the editable team for a coming gameweek, "points" if it shows
  points already scored, "other" if it is not a complete FPL team.
- owner: "rival" or "me" only if the user's own words say whose team it is, else "unknown".

The user's words may correct an earlier reading. They win over the image."""


class Slot(BaseModel):
    name: str
    opponent: str | None


class Reading(BaseModel):
    screen: Literal["pick_team", "points", "other"]
    owner: Literal["me", "rival", "unknown"]
    starters: list[Slot]
    bench: list[Slot]
    captain: str | None
    vice: str | None
    chip: Literal["none", "3xc", "wildcard", "bboost", "freehit"]


def media_type(data):
    for start, kind in ((b"\xff\xd8", "jpeg"), (b"\x89PNG", "png"), (b"GIF8", "gif")):
        if data.startswith(start):
            return f"image/{kind}"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise Rejected("Ese archivo no es una imagen que pueda leer. Mandame una captura en JPG o PNG.")


def read(image, words, squads, bootstrap, budget):
    """`words` are the caption and any corrections; `squads` the players likely to appear."""
    likely = ", ".join(sorted({label(p, bootstrap) for s in squads.values() for p in s}))
    notes = "\n".join(f"- {w}" for w in words) or "(none)"
    return claude.extract(SYSTEM, [
        {"type": "image", "source": {"type": "base64", "media_type": media_type(image),
                                     "data": base64.standard_b64encode(image).decode()}},
        {"type": "text", "text": f"Likely players: {likely}\n\nThe user's words:\n{notes}"},
    ], Reading, budget)


def _find(slot, bootstrap, known, opponents):
    """The player in a slot. Shared names are settled by squad, then by fixture."""
    wanted = re.sub(r"(…|\.\.\.)$", "", slot.name.strip())
    if wanted != slot.name.strip():
        cut = [p for p in bootstrap["elements"] if p["id"] in known
               and normalize(p["web_name"]).startswith(normalize(wanted))]
        if len(cut) == 1:
            return cut[0]["id"]
    try:
        return pick_one(slot.name, bootstrap)
    except Rejected:
        shown = re.match(r"\s*([A-Z]{3})\s*\(([HALV])\)", slot.opponent or "")
        tests = [lambda p: p in known]
        if shown:
            game = shown[1], shown[2] in "HL"       # Spanish shows (L) and (V)
            tests.append(lambda p: game in opponents[p])
        for test in tests:
            try:
                return pick_one(slot.name, bootstrap, test)
            except Rejected:
                pass
        raise


def to_lineup(reading, squads, bootstrap, opponents):
    """(owner, Lineup). `squads` holds the last known players of "me" and "rival"."""
    if reading.screen == "other":
        raise Rejected("No veo un equipo de FPL completo. Mandame la pantalla con los 11 "
                       "titulares y el banco.")
    if reading.screen == "points":
        raise Rejected("Esa captura es de una fecha ya jugada. Necesito la pantalla para elegir "
                       "el equipo de la próxima.")
    if len(reading.starters) != 11 or len(reading.bench) != 4:
        raise Rejected(f"Leí {len(reading.starters)} titulares y {len(reading.bench)} suplentes. "
                       "Mandame una captura donde se vean los 11 y los 4.")
    known = set().union(*squads.values())
    starters, bench = ([_find(s, bootstrap, known, opponents) for s in group]
                       for group in (reading.starters, reading.bench))
    squad = starters + bench
    position = {p["id"]: p["element_type"] for p in bootstrap["elements"]}
    if len(set(squad)) < 15:
        twice = next(p for p, n in Counter(squad).items() if n > 1)
        raise Rejected(f"Leí dos veces a {label(twice, bootstrap)}.")
    if Counter(position[p] for p in squad) != SQUAD_SHAPE or not lu.is_valid(starters, position):
        raise Rejected("Los jugadores que leí no forman un equipo válido.")

    def marked(name, mark):
        if not name:
            raise Rejected(f"No pude ver quién es el {mark}. Escribime su nombre.")
        return _find(Slot(name=name, opponent=None), bootstrap, set(starters), opponents)

    captain, vice = marked(reading.captain, "capitán"), marked(reading.vice, "vicecapitán")
    if captain == vice or not {captain, vice} <= set(starters):
        raise Rejected("El capitán y el vice tienen que ser dos titulares distintos.")
    owner = reading.owner
    if owner == "unknown":
        owner = max(("me", "rival"), key=lambda w: len(set(squad) & squads.get(w, set())))
    if owner == "rival" and "rival" not in squads:
        raise Rejected("Esta fecha no tenés un rival en la liga.")
    chip = None if reading.chip == "none" else reading.chip
    if owner == "me" and chip in ("bboost", "freehit"):
        raise Rejected("Todavía no sé calcular Bench Boost ni Free Hit para tu equipo.")
    return owner, lu.Lineup(starters, bench, captain, vice, chip)


def moves_between(old, new, position):
    """Transfers that turn one squad into another, paired by position."""
    arriving = [p for p in new if p not in old]
    moves = []
    for out in (p for p in old if p not in new):
        into = next(p for p in arriving if position[p] == position[out])
        arriving.remove(into)
        moves.append([out, into])
    return moves
