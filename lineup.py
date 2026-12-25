"""Picking a lineup from a squad, and the odds of an H2H match."""
import math
from dataclasses import dataclass
from itertools import combinations

HIT_COST = 4
LIMITS = {1: (1, 1), 2: (3, 5), 3: (2, 5), 4: (1, 3)}

# Variance of a player's gameweek score as a function of the projection,
# and the extra spread from not knowing the rival's lineup. See backtest.py.
VARIANCE_BASE, VARIANCE_SLOPE = 3.0, 2.2
RIVAL_VARIANCE = 40.0


@dataclass
class Lineup:
    starters: list
    bench: list          # goalkeeper first, then outfield in substitution order
    captain: int
    vice: int
    chip: str | None = None     # only set for a rival's confirmed lineup

    def multipliers(self):
        playing = self.starters + (self.bench if self.chip == "bboost" else [])
        captain = 3 if self.chip == "3xc" else 2
        return {p: captain if p == self.captain else 1 for p in playing}

    def formation(self, position):
        return "-".join(str(sum(position[p] == n for p in self.starters)) for n in (2, 3, 4))


@dataclass
class Odds:
    win: float
    draw: float
    loss: float
    mine: float
    rival: float


def is_valid(starters, position):
    counts = {n: 0 for n in LIMITS}
    for p in starters:
        counts[position[p]] += 1
    return len(starters) == 11 and all(lo <= counts[n] <= hi for n, (lo, hi) in LIMITS.items())


def from_picks(picks):
    """The lineup a manager actually locked, starters first."""
    ordered = sorted(picks, key=lambda p: p["position"])
    captain = next(p["element"] for p in ordered if p["is_captain"])
    vice = next(p["element"] for p in ordered if p["is_vice_captain"])
    ids = [p["element"] for p in ordered]
    return Lineup(ids[:11], ids[11:], captain, vice)


def score(line, position, stats, captain_multiplier=2, bench_boost=False):
    """Real points of a lineup, with automatic substitutions and vice-captain."""
    played = {p for p in line.starters + line.bench if stats[p]["minutes"] > 0}
    starters, bench = list(line.starters), [p for p in line.bench if p in played]
    if bench_boost:
        starters += line.bench
    else:
        for out in [p for p in starters if p not in played]:
            for sub in bench:
                trial = [sub if p == out else p for p in starters]
                if is_valid(trial, position):
                    starters = trial
                    bench.remove(sub)
                    break
    captain = line.captain if line.captain in played else line.vice
    return sum(stats[p]["total_points"] * (captain_multiplier if p == captain else 1)
               for p in starters)


def permanent_picks(get_picks, gameweek):
    """Last picks known before a gameweek, skipping a Free Hit squad: it is not kept."""
    last = get_picks(gameweek - 1)
    if last["active_chip"] == "freehit" and gameweek > 2:
        last = get_picks(gameweek - 2)
    return last["picks"]


def _cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _odds(diff, variance, mine, rival):
    sd = math.sqrt(variance)
    loss, not_win = _cdf((-0.5 - diff) / sd), _cdf((0.5 - diff) / sd)
    return Odds(1 - not_win, not_win - loss, loss, mine, rival)


def _variance(points):
    return VARIANCE_BASE + VARIANCE_SLOPE * max(points, 0.0)


def match_odds(mine, rival, points, hit=0, captain_multiplier=2):
    """Players on both sides with the same multiplier cancel out."""
    a, b = mine.multipliers(), rival.multipliers()
    a[mine.captain] = captain_multiplier
    total_a = sum(m * points[p] for p, m in a.items()) - hit
    total_b = sum(m * points[p] for p, m in b.items())
    variance = RIVAL_VARIANCE + sum((a.get(p, 0) - b.get(p, 0)) ** 2 * _variance(points[p])
                                    for p in a.keys() | b.keys())
    return _odds(total_a - total_b, variance, total_a, total_b)


def top_lineup(squad, position, points):
    """Lineup with the most projected points, fast.

    A squad holds exactly the maximum of each position, so filling the minimums and then
    taking the best of the rest is always valid and optimal.
    """
    ranked = sorted(squad, key=lambda p: (-points[p], p))
    need = {n: low for n, (low, _) in LIMITS.items()}
    starters, rest = [], []
    for p in ranked:
        if need[position[p]]:
            need[position[p]] -= 1
            starters.append(p)
        elif position[p] != 1:
            rest.append(p)
    starters += rest[:4]
    captain, vice = sorted(starters, key=lambda p: (-points[p], p))[:2]
    chosen = set(starters)
    bench = sorted((p for p in ranked if p not in chosen), key=lambda p: position[p] != 1)
    return Lineup(starters, bench, captain, vice)


def best_lineup(squad, position, points, rival=None):
    """Lineup with the most projected points or, given a rival lineup, the best win odds."""
    def key(p):
        return points[p], -p

    valid = [xi for keeper in (p for p in squad if position[p] == 1)
             for xi in ([keeper, *rest] for rest in
                        combinations([p for p in squad if position[p] != 1], 10))
             if is_valid(xi, position)]
    if not valid:
        raise ValueError("squad has no valid lineup")

    best, best_score = None, None
    for xi in valid:
        ranked = sorted(xi, key=key, reverse=True)
        for captain in ranked[:4] if rival else ranked[:1]:
            candidate = Lineup(xi, [], captain, next(p for p in ranked if p != captain))
            total = sum(points[p] for p in xi) + points[captain]
            if rival:
                odds = match_odds(candidate, rival, points)
                score = (odds.win + odds.draw / 3, total)
            else:
                score = (total,)
            if best_score is None or score > best_score:
                best, best_score = candidate, score
    best.starters.sort(key=lambda p: (position[p], -points[p]))
    best.bench = sorted((p for p in squad if p not in best.starters),
                        key=lambda p: (position[p] != 1, -points[p]))
    return best


def estimate_rival(last, position, points, available):
    """Assume the rival repeats their lineup, replacing starters who cannot play."""
    starters, bench = list(last.starters), list(last.bench)
    for out in [p for p in starters if not available[p]]:
        for sub in bench:
            trial = [sub if p == out else p for p in starters]
            if available[sub] and is_valid(trial, position):
                starters, bench = trial, [out if p == sub else p for p in bench]
                break
    ranked = sorted((p for p in starters if available[p]), key=lambda p: -points[p])
    choices = [p for p in (last.captain, last.vice, *ranked) if p in ranked]
    choices = list(dict.fromkeys(choices)) or starters
    return Lineup(starters, bench, choices[0], choices[1])
