"""The clubs that score and concede most: last match, home and away, and their main players."""
from collections import defaultdict
from dataclasses import dataclass
from html import escape

TOP = 5
PLAYERS = 3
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


def number(x):
    return f"{x:.1f}".replace(".", ",")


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


def messages(bootstrap, fixtures, lives, gameweek):
    """Two texts: the clubs that scored most and the ones that conceded most."""
    names = {t["id"]: escape(t["name"], quote=False) for t in bootstrap["teams"]}
    table = records(fixtures, gameweek)
    outputs = contributions(bootstrap, fixtures, lives, gameweek)
    last = defaultdict(list)
    for f in played(fixtures, gameweek):
        if f["event"] == gameweek:
            for club, *match in sides(f):
                last[club].append(match)
    squad = defaultdict(list)
    for p in bootstrap["elements"]:
        if p["id"] in outputs and p.get("status") != "u":      # "u" has left the club
            squad[p["team"]].append(p)

    def main_players(club):
        def rank(p):
            home, away = outputs[p["id"]].values()
            return -(home.total + away.total), -(home.goals + away.goals), p["web_name"]
        for p in sorted(squad[club], key=rank)[:PLAYERS]:
            home, away = outputs[p["id"]][True], outputs[p["id"]][False]
            yield (f"• {escape(p['web_name'], quote=False)}: {home.goals + away.goals} G, "
                   f"{home.assists + away.assists} A (local {home.total}, visitante {away.total}), "
                   f"{better(outputs[p['id']])}")

    def block(club, position, total, added):
        rows = [f"<b>{position}. {names[club]}</b>: {total} gol{'' if total == 1 else 'es'}"
                + (f" (+{added})" if added else "")]
        rows += [f"Fecha {gameweek}: {scored}-{conceded} contra {names[rival]}, "
                 f"de {'local' if home else 'visitante'}"
                 for home, scored, conceded, rival in last[club]] or [f"Fecha {gameweek}: no jugó"]
        for home, label in ((True, "Local"), (False, "Visitante")):
            r = table[club][home]
            rows.append(f"{label}: {count(r.scored, 'hecho')}, {count(r.conceded, 'recibido')} "
                        f"en {count(r.matches, 'partido')}")
        return "\n".join([*rows, club_verdict(table[club]), *main_players(club)])

    result = []
    for title, field, index in (("🔥 Equipos más goleadores", "scored", 1),
                                ("🥅 Equipos más goleados", "conceded", 2)):
        totals = {c: sum(getattr(r, field) for r in t.values()) for c, t in table.items()}
        order = sorted(totals, key=lambda c: (-totals[c], names[c]))
        values = [totals[c] for c in order]
        blocks = [block(c, values.index(totals[c]) + 1, totals[c], sum(m[index] for m in last[c]))
                  for c in order[:TOP]]
        tied = values[TOP:].count(values[TOP - 1]) if len(values) > TOP else 0
        if tied:
            blocks.append(f"…y {tied} más con {values[TOP - 1]}")
        result.append("\n\n".join([
            f"<b>{title}</b>\nTemporada hasta la fecha {gameweek} (+ en esa fecha)", *blocks,
            "G y A: goles y asistencias. Entre paréntesis, la suma en cada condición. "
            "Dónde rinde mejor cada jugador se mide por 90 minutos."]))
    return result
