"""The clubs that score and concede most: last match, home and away, and their main players."""
from collections import defaultdict
from dataclasses import dataclass
from html import escape

TOP = 5
PLAYERS = 3
RECENT = 5                # matches and players in the message about one club
CLUB_PLAYERS = 5
CLUB_GAP = 0.3            # league points per match before calling a venue better
PLAYER_GAP = 0.15         # goals + assists per 90, same idea
PLAYER_MINUTES = 270      # needed at both venues
SIDES = (("h", True, "team_h"), ("a", False, "team_a"))


@dataclass
class Record:
    """A club at one venue."""
    matches: int = 0
    scored: int = 0
    conceded: int = 0
    points: int = 0

    @property
    def average(self):
        return self.points / self.matches if self.matches else 0.0


@dataclass
class Output:
    """A player at one venue."""
    goals: int = 0
    assists: int = 0
    minutes: int = 0

    @property
    def total(self):
        return self.goals + self.assists

    @property
    def per90(self):
        return 90 * self.total / self.minutes if self.minutes else 0.0


def played(fixtures, gameweek):
    return [f for f in fixtures if f["event"] and f["event"] <= gameweek and f["finished"]]


def sides(fixture):
    """(club, is_home, scored, conceded, rival) for both clubs."""
    h, a = fixture["team_h_score"], fixture["team_a_score"]
    yield fixture["team_h"], True, h, a, fixture["team_a"]
    yield fixture["team_a"], False, a, h, fixture["team_h"]


def records(fixtures, gameweek):
    """{club: {is_home: Record}}"""
    result = defaultdict(lambda: {True: Record(), False: Record()})
    for f in played(fixtures, gameweek):
        for club, home, scored, conceded, _ in sides(f):
            r = result[club][home]
            r.matches += 1
            r.scored += scored
            r.conceded += conceded
            r.points += 3 if scored > conceded else scored == conceded
    return result


def contributions(bootstrap, fixtures, lives, gameweek):
    """{player: {is_home: Output}}, only from matches for the player's current club."""
    club = {p["id"]: p["team"] for p in bootstrap["elements"]}
    result = defaultdict(lambda: {True: Output(), False: Output()})
    by_id = {f["id"]: f for f in played(fixtures, gameweek)}
    for f in by_id.values():
        for stat in f["stats"]:
            name = {"goals_scored": "goals", "assists": "assists"}.get(stat["identifier"])
            for side, home, team in SIDES if name else ():
                for x in stat[side]:
                    if club.get(x["element"]) == f[team]:
                        output = result[x["element"]][home]
                        setattr(output, name, getattr(output, name) + x["value"])
    for n, live in lives.items():
        for e in live["elements"] if n <= gameweek else ():
            for match in e["explain"]:
                f = by_id.get(match["fixture"])
                if e["id"] in result and f and club[e["id"]] in (f["team_h"], f["team_a"]):
                    minutes = sum(s["value"] for s in match["stats"]
                                  if s["identifier"] == "minutes")
                    result[e["id"]][club[e["id"]] == f["team_h"]].minutes += minutes
    return result


def number(x, digits=1):
    return f"{x:.{digits}f}".replace(".", ",")


def count(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def better(output):
    home, away = output[True], output[False]
    if min(home.minutes, away.minutes) < PLAYER_MINUTES:
        return "pocos minutos"
    if abs(home.per90 - away.per90) < PLAYER_GAP:
        return "parejo"
    return "mejor de local" if home.per90 > away.per90 else "mejor de visitante"


def club_verdict(record):
    home, away = record[True].average, record[False].average
    if not (record[True].matches and record[False].matches):
        return "Todavía no jugó en las dos condiciones"
    if abs(home - away) < CLUB_GAP:
        return (f"Rinde parejo: {number(home)} pts de liga por partido de local "
                f"y {number(away)} de visitante")
    where, high, low = (("local", home, away) if home > away else ("visitante", away, home))
    return f"Rinde mejor de {where}: {number(high)} pts de liga por partido contra {number(low)}"


class Season:
    """What the messages say about each club, up to a gameweek."""

    def __init__(self, bootstrap, fixtures, lives, gameweek):
        self.gameweek = gameweek
        self.names = {t["id"]: escape(t["name"], quote=False) for t in bootstrap["teams"]}
        self.table = records(fixtures, gameweek)
        self.outputs = contributions(bootstrap, fixtures, lives, gameweek)
        self.matches = defaultdict(list)        # {club: [(gameweek, *what sides() gives)]}
        for f in played(fixtures, gameweek):
            for club, *match in sides(f):
                self.matches[club].append((f["event"], *match))
        self.squad = defaultdict(list)
        for p in bootstrap["elements"]:
            if p["id"] in self.outputs and p.get("status") != "u":      # "u" has left the club
                self.squad[p["team"]].append(p)

    def last(self, club):
        """The club's matches in the gameweek itself."""
        return [match for n, *match in self.matches[club] if n == self.gameweek]

    def total(self, club, field):
        return sum(getattr(r, field) for r in self.table[club].values())

    def match_line(self, gameweek, home, scored, conceded, rival):
        return (f"Fecha {gameweek}: {scored}-{conceded} contra {self.names[rival]}, "
                f"de {'local' if home else 'visitante'}")

    def venues(self, club):
        rows = []
        for home, label in ((True, "Local"), (False, "Visitante")):
            r = self.table[club][home]
            rows.append(f"{label}: {count(r.scored, 'hecho')}, {count(r.conceded, 'recibido')} "
                        f"en {count(r.matches, 'partido')}")
        return [*rows, club_verdict(self.table[club])]

    def main_players(self, club, limit=PLAYERS):
        def rank(p):
            home, away = self.outputs[p["id"]].values()
            return -(home.total + away.total), -(home.goals + away.goals), p["web_name"]
        for p in sorted(self.squad[club], key=rank)[:limit]:
            home, away = self.outputs[p["id"]][True], self.outputs[p["id"]][False]
            yield (f"• {escape(p['web_name'], quote=False)}: {home.goals + away.goals} G, "
                   f"{home.assists + away.assists} A (local {home.total}, visitante {away.total}), "
                   f"{better(self.outputs[p['id']])}")

    def block(self, club, position, total, added):
        rows = [f"<b>{position}. {self.names[club]}</b>: {total} gol{'' if total == 1 else 'es'}"
                + (f" (+{added})" if added else "")]
        rows += ([self.match_line(self.gameweek, *match) for match in self.last(club)]
                 or [f"Fecha {self.gameweek}: no jugó"])
        return "\n".join([*rows, *self.venues(club), *self.main_players(club)])


LEGEND = ("G y A: goles y asistencias. Entre paréntesis, la suma en cada condición. "
          "Dónde rinde mejor cada jugador se mide por 90 minutos.")


def messages(bootstrap, fixtures, lives, gameweek):
    """Two texts: the clubs that scored most and the ones that conceded most."""
    season = Season(bootstrap, fixtures, lives, gameweek)
    names, result = season.names, []
    for title, field, index in (("🔥 Equipos más goleadores", "scored", 1),
                                ("🥅 Equipos más goleados", "conceded", 2)):
        totals = {c: season.total(c, field) for c in season.table}
        order = sorted(totals, key=lambda c: (-totals[c], names[c]))
        values = [totals[c] for c in order]
        blocks = [season.block(c, values.index(totals[c]) + 1, totals[c],
                               sum(m[index] for m in season.last(c)))
                  for c in order[:TOP]]
        tied = values[TOP:].count(values[TOP - 1]) if len(values) > TOP else 0
        if tied:
            blocks.append(f"…y {tied} más con {values[TOP - 1]}")
        result.append("\n\n".join([
            f"<b>{title}</b>\nTemporada hasta la fecha {gameweek} (+ en esa fecha)", *blocks, LEGEND]))
    return result


def club_message(bootstrap, fixtures, lives, gameweek, club):
    """One club's season: totals, last matches, home and away, and its main players."""
    season = Season(bootstrap, fixtures, lives, gameweek)

    def place(field, best):
        """Its position, 1 for the best total; clubs with the same total share it."""
        mine = season.total(club, field)
        return 1 + sum(total != mine and best(total, mine) == total
                       for total in (season.total(c, field) for c in season.names))

    matches = sorted(season.matches[club], key=lambda m: -m[0])[:RECENT]
    players = list(season.main_players(club, CLUB_PLAYERS))
    blocks = [
        f"⚽ <b>{season.names[club]}</b>, hasta la fecha {gameweek}",
        f"Goles hechos: <b>{season.total(club, 'scored')}</b> "
        f"({place('scored', max)}.º equipo más goleador)\n"
        f"Goles recibidos: <b>{season.total(club, 'conceded')}</b> "
        f"({place('conceded', min)}.º equipo menos goleado)",
        "\n".join(["<b>Últimos partidos</b>",
                   *([season.match_line(*m) for m in matches] or ["Todavía no jugó"])]),
        "\n".join(["<b>De local y de visitante</b>", *season.venues(club)]),
        "\n".join(["<b>Jugadores principales</b>",
                   *(players or ["Todavía nadie hizo goles ni asistencias"])]),
        LEGEND]
    return "\n\n".join(blocks)
