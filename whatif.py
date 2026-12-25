"""What happens to the user's odds if they change their lineup or make transfers."""
import re
from collections import Counter
from dataclasses import dataclass

import lineup as lu
import planner
from market import HIT_COST
from names import Rejected, find_players, pick_one
from pending import merge


@dataclass
class Outcome:
    before: lu.Lineup
    before_odds: lu.Odds | None
    after: lu.Lineup
    after_odds: lu.Odds | None
    best: lu.Lineup              # the best lineup with the resulting squad
    best_odds: lu.Odds | None
    moves: tuple = ()
    money: int = 0               # left in the bank, tenths of a million
    crowded: tuple = ()          # clubs with more than three players
    paid_hits: int = 0           # added by these transfers
    gain: float = 0.0            # projected points over the horizon

    @property
    def possible(self):
        return self.money >= 0 and not self.crowded


def total(line, week, hit=0, captain_multiplier=2):
    return (sum(week.points[p] for p in line.starters)
            + (captain_multiplier - 1) * week.points[line.captain] - hit)


def try_changes(advice, start=(), bench=(), captain=None, moves=()):
    """Player ids in, Outcome out. Starts from the user's own lineup, or the advised one.

    Transfers are applied first, and a player bought takes the place of the one sold.
    """
    market, week = advice.market, advice.weeks[0]
    position, base = market.position, advice.saved or advice.mine
    squad, moves = base.starters + base.bench, tuple(moves)
    multiplier = 3 if advice.active_chip == "3xc" else 2
    if any(position[a] != position[b] for a, b in moves):
        raise Rejected("Cada venta necesita una compra de la misma posición.")

    paid = 0 if advice.active_chip == "wildcard" else max(0, len(moves) - advice.free)
    hits = advice.pending_hits + paid

    def odds(line, hits):
        return (lu.match_odds(line, week.rival, week.points, HIT_COST * hits, multiplier)
                if week.rival else None)

    starters, rest = (planner.apply(g, moves) for g in (base.starters, base.bench))
    if not set(start) <= set(rest) or not set(bench) <= set(starters):
        raise Rejected("Para entrar hay que estar en el banco, y para salir, ser titular.")
    eleven = [p for p in starters if p not in bench] + list(start)
    if not lu.is_valid(eleven, position):
        raise Rejected("Esa formación no es válida: hacen falta 1 arquero, 3 a 5 defensores, "
                       "2 a 5 mediocampistas y 1 a 3 delanteros.")
    swap = dict(moves)
    ranked = sorted(eleven, key=lambda p: -week.points[p])
    captain = captain or swap.get(base.captain, base.captain)
    if captain not in eleven:
        captain = ranked[0]
    vice = swap.get(base.vice, base.vice)
    if vice not in eleven or vice == captain:
        vice = next(p for p in ranked if p != captain)
    # A player sent to the bench takes the place of the one who came in.
    replaced = dict(zip(start, bench))
    subs = sorted((replaced.get(p, p) for p in rest), key=lambda p: position[p] != 1)
    after = lu.Lineup(sorted(eleven, key=lambda p: position[p]), subs, captain, vice)
    best = lu.best_lineup(starters + rest, position, week.points, week.rival)
    result = Outcome(base, odds(base, advice.pending_hits), after, odds(after, hits),
                     best, odds(best, hits), moves)
    if moves:
        clubs = Counter(market.club[p] for p in starters + rest)
        result.money = market.cash_after(moves)
        result.crowded = tuple(c for c, n in clubs.items() if n > 3)
        result.paid_hits = paid
        old = planner.evaluate(squad, (), advice.weeks, market, advice.pending_hits)
        new = planner.evaluate(squad, moves, advice.weeks, market, hits)
        result.gain = new.points - old.points
    return result


USAGE = ("Escribilo así:\n"
         "/probar Silva por Calafiori\n"
         "/probar Silva por Calafiori, capitán Groß\n"
         "/probar De Cuyper por Vuskovic\n\n"
         "Primero va el que entra. Si no está en tu equipo, lo tomo como una transferencia.")


def parse(text, advice, bootstrap):
    """The arguments for try_changes, from "A por B, C por D, capitán E"."""
    base = advice.saved or advice.mine
    squad = base.starters + base.bench
    start, bench, moves, captain = [], [], [], None
    for part in (p.strip() for p in re.split(r"[,;\n]", text)):
        if not part:
            continue
        if found := re.fullmatch(r"capit[aá]n:?\s+(.+)", part, re.IGNORECASE):
            captain = found[1]
            continue
        found = re.fullmatch(r"(.+?)\s+por\s+(.+)", part, re.IGNORECASE)
        if not found:
            raise Rejected(f"No entendí \"{part}\". {USAGE}")
        owned = planner.apply(squad, moves)
        out = pick_one(found[2], bootstrap, lambda p: p in owned, "no está en tu equipo.")
        mine = find_players(found[1], bootstrap) & set(owned)
        if not mine:
            into = pick_one(found[1], bootstrap)
            moves = [tuple(m) for m in merge([*moves, (out, into)])]
            continue
        into = pick_one(found[1], bootstrap, lambda p: p in owned)
        eleven = planner.apply(base.starters, moves)
        if into in eleven or out not in eleven:
            raise Rejected(f"{part}: el primero tiene que estar en el banco y el segundo, "
                           "entre los titulares.")
        start.append(into)
        bench.append(out)
    if not (start or moves or captain):
        raise Rejected(USAGE)
    if len(set(start)) < len(start) or len(set(bench)) < len(bench):
        raise Rejected("Hay un jugador repetido.")
    if len({a for a, _ in moves}) < len(moves) or len({b for _, b in moves}) < len(moves):
        raise Rejected("Hay un jugador repetido.")
    if captain:
        eleven = [p for p in planner.apply(base.starters, moves) if p not in bench] + start
        captain = pick_one(captain, bootstrap, lambda p: p in eleven, "no sería titular.")
    return {"start": start, "bench": bench, "captain": captain, "moves": moves}
