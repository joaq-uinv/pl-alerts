"""Finding players and clubs by the names people type."""
import re
import unicodedata
from difflib import get_close_matches


class Rejected(Exception):
    """The request makes no sense; the message is shown to the user, in Spanish."""

SPECIAL = str.maketrans({"ø": "o", "đ": "d", "ł": "l", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d"})

OPTIONS = 8               # players listed when a name is unclear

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


def search_player(entry, bootstrap):
    """The only player the text can mean: "Bruno Fernandes", "haaland", "palmer chelsea".

    "Name (CLUB)", as the bot lists them, is always enough. FPL's own name also is, unless
    it is one word and someone else with it in their name has played more.
    """
    def words(text):
        return set(re.findall(r"\w+", re.sub("['’]", "", normalize(text))))

    def fits(player, same):
        """Every word is in the name or the club, and at least one is in the name."""
        named = {w for w in wanted if any(same(n, w) for n in known[player])}
        return bool(named) and wanted - named <= clubs[players[player]["team"]]

    def minutes(player):
        return players[player].get("minutes", 0)

    def here(found):
        """Without those who left their club ("u"), unless nobody else is left."""
        return {i for i in found if players[i].get("status") != "u"} or found

    wanted, players = words(entry), {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: words(f"{t['name']} {t['short_name']} {CLUB_NAMES.get(t['name'], '')}")
             for t in bootstrap["teams"]}
    known = {i: words(f"{p.get('first_name', '')} {p.get('second_name', '')} {p['web_name']}")
             for i, p in players.items()}

    exact = found = here(find_players(entry, bootstrap))
    whole = {i for i in known if fits(i, str.__eq__)}
    if not found:
        # "pickford everton": FPL's own name and the club leave no doubt either.
        own = {i for i in whole if (name := words(players[i]["web_name"])) <= wanted
               and wanted - name <= clubs[players[i]["team"]]}
        found = here(own or whole or {i for i in known if fits(i, str.startswith)})
    elif len(wanted) == 1:
        found = exact | {i for i in whole if players[i].get("status") != "u"
                         and minutes(i) > max(map(minutes, exact))}
    if len(found) == 1:
        return found.pop()
    problem = "hay más de uno" if found else "no encontré a ese jugador"
    if not found:
        names = {n for name in known.values() for n in name}
        close = [set(get_close_matches(w, names, 3, 0.75)) for w in wanted if len(w) > 3]
        hits = {i: sum(bool(c & name) for c in close) for i, name in known.items()}
        found = here({i for i, n in hits.items() if n and n == max(hits.values())})
    if not found:
        raise Rejected(f"{entry}: {problem}.")
    likely = sorted(found, key=lambda i: (i not in exact, -minutes(i), i))
    listed = ", ".join(label(i, bootstrap) for i in likely[:OPTIONS])
    more = f" y {len(likely) - OPTIONS} más" if len(likely) > OPTIONS else ""
    raise Rejected(f"{entry}: {problem}. Probá con: {listed}{more}.")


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
