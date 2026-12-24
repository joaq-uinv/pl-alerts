"""Transfers and chips over the next few gameweeks, against the rivals actually scheduled."""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations

import lineup as lu
from market import HIT_COST

WEIGHTS = (1.0, 0.8, 0.65, 0.5, 0.4)   # the next gameweek counts most
MAX_TRANSFERS = 3
MAX_HITS = 1
MIN_GAIN = 0.05            # weighted win odds a transfer must add: 1 to 3 projected points
CANDIDATES = 35            # per position
PER_PLAYER = 5             # replacements kept per player sold when combining moves
MIN_MINUTES = 45
BENCH_WEIGHT = 0.1


@dataclass
class Week:
    gameweek: int
    points: dict                       # player -> projected points
    rival: lu.Lineup | None = None
    rival_name: str | None = None


@dataclass
class Market:
    position: dict
    club: dict
    price: dict                        # buying price, tenths of a million
    selling: dict                      # selling price of the players owned
    bank: int
    buyable: set
    sellable: set

    def cash_after(self, moves):
        return self.bank + sum(self.selling[out] - self.price[into] for out, into in moves)


@dataclass
class Plan:
    moves: tuple                       # ((out, in), ...)
    hits: int
    value: float                       # weighted win odds over the horizon
    win_now: float
    points: float                      # projected points over the horizon, after hits


def apply(squad, moves):
    swap = dict(moves)
    return [swap.get(p, p) for p in squad]


def evaluate(squad, moves, weeks, market, hits=0):
    value = points = win_now = 0.0
    new = apply(squad, moves)
    for i, (weight, week) in enumerate(zip(WEIGHTS, weeks)):
        line = lu.top_lineup(new, market.position, week.points)
        hit = HIT_COST * hits if i == 0 else 0
        total = sum(week.points[p] for p in line.starters) + week.points[line.captain] - hit
        points += total
        if week.rival:
            odds = lu.match_odds(line, week.rival, week.points, hit)
            result = odds.win + odds.draw / 3
        else:
            result = total / 50        # one point is worth about 2% of win odds
        value += weight * result
        if i == 0:
            win_now = result
    return Plan(tuple(moves), hits, value, win_now, points)


def _horizon(player, weeks):
    return sum(w * week.points[player] for w, week in zip(WEIGHTS, weeks))


def _single_moves(squad, weeks, market):
    owned = set(squad)
    best = {}
    for n in lu.LIMITS:
        pool = [p for p in market.buyable if market.position[p] == n and p not in owned]
        pool.sort(key=lambda p: (-_horizon(p, weeks), p))
        cheap = sorted(pool, key=lambda p: (market.price[p], -_horizon(p, weeks)))[:5]
        best[n] = list(dict.fromkeys(pool[:CANDIDATES] + cheap))
    return [(out, into) for out in squad if out in market.sellable
            for into in best[market.position[out]]]


def _shortlist(singles, weeks, selling, price):
    """The best replacements for every player, plus the best ones that free up money.

    Keeping a few per player sold stops one weak player from filling the whole list.
    """
    by_out = {}
    for m in sorted(singles, key=lambda m: (-_horizon(m[1], weeks), m[1])):
        by_out.setdefault(m[0], []).append(m)
    chosen = []
    for out, moves in by_out.items():
        chosen += moves[:PER_PLAYER]
        chosen += [m for m in moves if price[m[1]] < selling[out]][:2]
        chosen += [m for m in moves if price[m[1]] <= selling[out] - 10][:1]
    return list(dict.fromkeys(chosen))


def _legal(squad, moves, market):
    if len({o for o, _ in moves}) < len(moves) or len({i for _, i in moves}) < len(moves):
        return False
    return (market.cash_after(moves) >= 0
            and max(Counter(market.club[p] for p in apply(squad, moves)).values()) <= 3)


def best_transfers(squad, weeks, market, free, spent_hits=0):
    """The best plan, which may be making no transfer, and the plan of doing nothing.

    `spent_hits` were already taken for this gameweek and count in every plan.
    """
    nothing = evaluate(squad, (), weeks, market, spent_hits)
    singles = _single_moves(squad, weeks, market)
    # Moves that free up money can pay for an upgrade elsewhere.
    shortlist = _shortlist(singles, weeks, market.selling, market.price)

    levels = [[(m,) for m in singles], list(combinations(shortlist, 2))]
    plans, limit = [], min(free + max(0, MAX_HITS - spent_hits), MAX_TRANSFERS)
    for count in range(1, limit + 1):
        if count == 3:
            pairs = sorted((p for p in plans if len(p.moves) == 2), key=lambda p: -p.value)[:20]
            level = {tuple(sorted((*p.moves, m))) for p in pairs for m in shortlist
                     if m not in p.moves}
        else:
            level = levels[count - 1]
        hits = spent_hits + max(0, count - free)
        plans += [evaluate(squad, moves, weeks, market, hits) for moves in level
                  if _legal(squad, moves, market)]

    def net(plan):
        # A free transfer can be saved for later, unless the allowance is already full.
        used = len(plan.moves) - (1 if free >= 5 and plan.moves else 0)
        return plan.value - MIN_GAIN * used

    without_hit = max([nothing, *(p for p in plans if p.hits == spent_hits)], key=net)
    with_hit = [p for p in plans if p.hits > spent_hits and p.win_now > without_hit.win_now
                and net(p) > net(without_hit)]
    return max(with_hit, key=net, default=without_hit), nothing


def horizon_points(squad, weeks, position):
    """Projected lineup points over the horizon, with a little credit for the bench."""
    total = 0.0
    for week in weeks:
        line = lu.top_lineup(squad, position, week.points)
        total += (sum(week.points[p] for p in line.starters) + week.points[line.captain]
                  + BENCH_WEIGHT * sum(week.points[p] for p in line.bench))
    return total


def rebuild(squad, weeks, market, rounds=12):
    """A strong squad within budget, improving one or two players at a time.

    Used to size what a Wildcard is worth, not to propose the exact squad.
    """
    current, money = list(squad), dict(market.selling)
    bank = market.bank
    score = horizon_points(current, weeks, market.position)
    for _ in range(rounds):
        here = Market(market.position, market.club, market.price, money, bank,
                      market.buyable, market.sellable | (set(current) - set(squad)))
        singles = _single_moves(current, weeks, here)
        short = _shortlist(singles, weeks, money, market.price)
        options = [(m,) for m in short] + list(combinations(short, 2))
        best, best_score = None, score + 0.05
        for moves in options:
            if _legal(current, moves, here):
                s = horizon_points(apply(current, moves), weeks, market.position)
                if s > best_score:
                    best, best_score = moves, s
        if best is None:
            break
        bank = here.cash_after(best)
        for _, into in best:
            money[into] = market.price[into]
        current, score = apply(current, best), best_score
    return current


def triple_captain(squad, weeks, position):
    """[(week, captain, added win odds, added points)] for each gameweek."""
    result = []
    for week in weeks:
        line = lu.top_lineup(squad, position, week.points)
        extra = week.points[line.captain]
        gain = extra / 50
        if week.rival:
            normal = lu.match_odds(line, week.rival, week.points)
            triple = lu.match_odds(line, week.rival, week.points, captain_multiplier=3)
            gain = triple.win + triple.draw / 3 - normal.win - normal.draw / 3
        result.append((week, line.captain, gain, extra))
    return result
