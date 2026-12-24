"""Replay past gameweeks with only the data available before each deadline.

Usage: python backtest.py DATA_DIR [first] [last]

DATA_DIR holds raw FPL responses: bootstrap-static.json, fixtures.json,
event_N_live.json, leagues-h2h_ID_standings.json and entry_ID_event_N_picks.json.
Known limits: past injury news is not available, and FDR is today's rating.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

import lineup as lu
from projections import match_history, project


def score(line, position, stats):
    """Real points of a lineup, with automatic substitutions and vice-captain."""
    played = {p for p in line.starters + line.bench if stats[p]["minutes"] > 0}
    starters, bench = list(line.starters), [p for p in line.bench if p in played]
    for out in [p for p in starters if p not in played]:
        for sub in bench:
            trial = [sub if p == out else p for p in starters]
            if lu.is_valid(trial, position):
                starters = trial
                bench.remove(sub)
                break
    captain = line.captain if line.captain in played else line.vice
    return sum(stats[p]["total_points"] * (2 if p == captain else 1) for p in starters)


def form(history, window=4):
    """Average points over recent gameweeks: what FPL's own ep_next amounts to."""
    result = defaultdict(float)
    for pid, rows in history.items():
        recent = [s["total_points"] for _, _, s in sorted(rows, key=lambda r: r[0])[-window:]]
        result[pid] = mean(recent) if recent else 0.0
    return result


def main(data, first=6, last=16):
    data = Path(data)

    def load(name):
        return json.loads((data / f"{name}.json").read_text())

    bootstrap, fixtures = load("bootstrap-static"), load("fixtures")
    position = {p["id"]: p["element_type"] for p in bootstrap["elements"]}
    lives = {n: load(f"event_{n}_live") for n in range(1, last + 1)}
    picks = defaultdict(dict)
    for path in data.glob("entry_*_picks.json"):
        manager, gw = map(int, re.findall(r"\d+", path.name))
        picks[manager][gw] = json.loads(path.read_text())

    gains, won, rows, briers, sums = [], [], [], [], defaultdict(list)
    for gw in range(first, last + 1):
        projected = project(bootstrap, fixtures, lives, gw, use_availability=False)
        points = {p: x.points for p, x in projected.items()}
        baseline = form(match_history(lives, fixtures, gw))
        stats = {e["id"]: e["stats"] for e in lives[gw]["elements"]}
        everyone = defaultdict(lambda: True)
        for p, x in projected.items():
            if x.minutes >= 30 and p in stats:
                rows.append((x.points, baseline[p], stats[p]["total_points"]))
        week = []
        for manager in picks:
            squad = [p["element"] for p in picks[manager][gw]["picks"]]
            actual = lu.from_picks(picks[manager][gw]["picks"])
            by_model = lu.best_lineup(squad, position, points)
            by_form = lu.best_lineup(squad, position, {p: baseline[p] for p in squad})
            results = [score(x, position, stats) for x in (by_model, by_form, actual)]
            for name, value in zip(("model", "form", "manager"), results):
                sums[name].append(value)
            week.append(results[0] - results[1])
            for other in picks:
                if other == manager:
                    continue
                guess = lu.estimate_rival(lu.from_picks(lu.permanent_picks(picks[other].get, gw)),
                                          position, points, everyone)
                odds = lu.match_odds(actual, guess, points)
                diff = results[2] - score(lu.from_picks(picks[other][gw]["picks"]),
                                          position, stats)
                outcome = 1.0 if diff > 0 else 0.5 if diff == 0 else 0.0
                briers.append((odds.win + odds.draw / 2 - outcome) ** 2)
        gains.append(mean(week))
        won.append(gw)

    def corr(i):
        xs, ys = [r[i] for r in rows], [r[2] for r in rows]
        mx, my = mean(xs), mean(ys)
        return (sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                / (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5)

    print("Points per lineup:", {k: round(mean(v), 2) for k, v in sums.items()})
    print("Model minus form by gameweek:", {g: round(x, 1) for g, x in zip(won, gains)})
    print(f"Mean gain {mean(gains):+.2f}, standard error {stdev(gains) / len(gains) ** .5:.2f}")
    print(f"Correlation with real points: model {corr(0):.3f}, form {corr(1):.3f}")
    print(f"Bias: projected {mean(r[0] for r in rows):.2f}, real {mean(r[2] for r in rows):.2f}")
    for lo, hi in ((0, 2), (2, 3), (3, 4), (4, 5), (5, 99)):
        bucket = [r for r in rows if lo <= r[0] < hi]
        if bucket:
            print(f"  projected {lo}-{hi}: n={len(bucket)} mean projected "
                  f"{mean(r[0] for r in bucket):.2f} real {mean(r[2] for r in bucket):.2f} "
                  f"variance {mean((r[2] - r[0]) ** 2 for r in bucket):.1f}")
    print(f"Win odds Brier score: {mean(briers):.3f} (0.250 is a coin flip)")
    passed = mean(gains) > 0
    print("PASS" if passed else "FAIL", "- requires beating form on lineup points")
    return passed


if __name__ == "__main__":
    ok = main(sys.argv[1], *map(int, sys.argv[2:4]))
    sys.exit(0 if ok else 1)
