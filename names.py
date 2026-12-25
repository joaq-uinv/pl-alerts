"""Finding players and clubs by the names people type."""
import unicodedata


class Rejected(Exception):
    """The request makes no sense; the message is shown to the user, in Spanish."""

SPECIAL = str.maketrans({"ø": "o", "đ": "d", "ł": "l", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d"})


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
