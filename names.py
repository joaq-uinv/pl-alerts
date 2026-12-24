"""Finding players and clubs by the names people type."""
import unicodedata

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


def find_clubs(entry, bootstrap):
    wanted = normalize(entry)
    return {t["id"] for t in bootstrap["teams"]
            if wanted in (normalize(t["name"]), normalize(t["short_name"]))}
