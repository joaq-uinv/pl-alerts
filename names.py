"""Finding players and clubs by the names people type."""
import re
import unicodedata
from difflib import get_close_matches


class Rejected(Exception):
    """The request makes no sense; the message is shown to the user, in Spanish."""

SPECIAL = str.maketrans({"ø": "o", "đ": "d", "ł": "l", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d"})

# Full names of the clubs FPL abbreviates.
CLUB_NAMES = {"Nott'm Forest": "Nottingham Forest", "Man Utd": "Manchester United",
              "Man City": "Manchester City", "Spurs": "Tottenham", "Leeds": "Leeds United",
              "Newcastle": "Newcastle United"}


def normalize(text):
    """Case and accents do not matter: "odegaard" finds "Ødegaard"."""
    text = unicodedata.normalize("NFKD", text.strip().casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).translate(SPECIAL)


def find_players(entry, bootstrap):
    """Ids matching "Name" or "Name (CLUB)", as FPL shows them."""
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    wanted = normalize(entry)
    return {p["id"] for p in bootstrap["elements"]
            if wanted in (normalize(p["web_name"]),
                          normalize(f"{p['web_name']} ({clubs[p['team']]})"))}


def label(player, bootstrap):
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    return next(f"{p['web_name']} ({clubs[p['team']]})" for p in bootstrap["elements"]
                if p["id"] == player)


def pick_one(entry, bootstrap, among=lambda p: True, where=""):
    """The only player with that name that `among` accepts. `where` explains a mismatch."""
    found = find_players(entry, bootstrap)
    ids = {p for p in found if among(p)}
    if not ids:
        raise Rejected(f"{entry}: " + (where if found else "no encontré a ese jugador."))
    if len(ids) > 1:
        options = ", ".join(sorted(label(p, bootstrap) for p in ids))
        raise Rejected(f"{entry}: hay más de uno. Escribilo así: {options}.")
    return ids.pop()


def find_clubs(entry, bootstrap):
    wanted = normalize(entry)
    return {t["id"] for t in bootstrap["teams"]
            if wanted in (normalize(t["name"]), normalize(t["short_name"]))}


def pick_club(entry, bootstrap):
    """The only club the text can mean: "ars", "palace", "man u". Otherwise it says which ones."""
    def plain(text):
        return re.sub(r"\butd\b", "united", normalize(text).replace(".", ""))

    wanted, names = plain(entry), {}
    for t in bootstrap["teams"]:
        full = CLUB_NAMES.get(t["name"], t["name"])
        names[t["id"]] = [plain(n) for n in (t["name"], t["short_name"], full)]
    found = find_clubs(entry, bootstrap) or {
        club for club, known in names.items()
        if any(f" {name}".find(f" {wanted}") >= 0 for name in known)}
    found = found or {club for club, known in names.items()     # "Tottenham Hotspur"
                      if any(len(n) > 3 and f"{wanted} ".startswith(f"{n} ") for n in known)}
    if len(found) == 1:
        return found.pop()
    close = get_close_matches(wanted, [n for known in names.values() for n in known], 3, 0.6)
    options = found or {c for c, known in names.items() if set(close) & set(known)} or set(names)
    listed = ", ".join(sorted(t["name"] for t in bootstrap["teams"] if t["id"] in options))
    problem = "puede ser más de un equipo" if found else "no encontré ese equipo"
    raise Rejected(f"{entry}: {problem}. Probá con: {listed}.")
