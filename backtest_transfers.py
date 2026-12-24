"""Replay transfer advice: did the suggested squads really score more afterwards?

Usage: python backtest_transfers.py DATA_DIR
Needs the backtest.py data plus element-summary_ID.json (for past prices).
Each case starts from a real squad, makes the advised transfers once and then keeps the
squad for five gameweeks, choosing each lineup with what was known before each deadline.
"""
import json
import re
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, stdev

import lineup as lu
import planner
from backtest import form, score
from projections import match_history, project

HORIZON, LAST = 5, 16
data = {}


def setup(folder):
    folder = Path(folder)

    def load(name):
        return json.loads((folder / f"{name}.json").read_text())

    data["bootstrap"], data["fixtures"] = load("bootstrap-static"), load("fixtures")
    data["lives"] = {n: load(f"event_{n}_live") for n in range(1, LAST + 1)}
    data["picks"] = defaultdict(dict)
    for path in folder.glob("entry_*_event_*_picks.json"):
        manager, gw = map(int, re.findall(r"\d+", path.name))
        data["picks"][manager][gw] = json.loads(path.read_text())
    data["price"] = defaultdict(dict)
    for path in folder.glob("element-summary_*.json"):
        pid = int(re.findall(r"\d+", path.name)[0])
        for row in json.loads(path.read_text())["history"]:
            data["price"][pid][row["round"]] = row["value"]


def replay(start):
    elements = data["bootstrap"]["elements"]
    position = {p["id"]: p["element_type"] for p in elements}
    club = {p["id"]: p["team"] for p in elements}

    def projected(week, known):
        lives = {n: x for n, x in data["lives"].items() if n < known}
        return project(data["bootstrap"], data["fixtures"], lives, week, use_availability=False)

    ahead = [projected(start + i, start) for i in range(HORIZON)]
    weekly = [projected(start + i, start + i) for i in range(HORIZON)]
    weeks = [planner.Week(start + i, {p: x.points for p, x in ahead[i].items()})
             for i in range(HORIZON)]
    recent = form(match_history(data["lives"], data["fixtures"], start))
    price = {p: v[start] for p, v in data["price"].items() if start in v}
    buyable = {p for p in price if ahead[0][p].minutes >= planner.MIN_MINUTES}

    def real(squad):
        total = 0
        for i in range(HORIZON):
            stats = {e["id"]: e["stats"] for e in data["lives"][start + i]["elements"]}
            line = lu.top_lineup(squad, position, {p: weekly[i][p].points for p in squad})
            total += score(line, position, stats)
        return total

    rows = []
    for manager, weeks_picked in data["picks"].items():
        chosen = weeks_picked[start]
        squad = [p["element"] for p in chosen["picks"]]
        if chosen["active_chip"] == "freehit" or any(p not in price for p in squad):
            continue
        market = planner.Market(position, club, price, {p: price[p] for p in squad},
                                chosen["entry_history"]["bank"], buyable, set(squad))
        base = real(squad)
        nothing = planner.evaluate(squad, (), weeks, market)
        one, _ = planner.best_transfers(squad, weeks, market, 1)
        two, _ = planner.best_transfers(squad, weeks, market, 2)
        moves = [((o, i),) for o in squad for i in buyable
                 if i not in squad and position[i] == position[o]]
        by_form = max((m for m in moves if planner._legal(squad, m, market)),
                      key=lambda m: recent[m[0][1]] - recent[m[0][0]])
        wild = planner.rebuild(squad, weeks, market)
        rows.append({
            "one": (one.points - nothing.points, real(planner.apply(squad, one.moves)) - base),
            "two": (two.points - nothing.points, real(planner.apply(squad, two.moves)) - base),
            "form": (0, real(planner.apply(squad, by_form)) - base),
            "wildcard": (planner.evaluate(wild, (), weeks, market).points - nothing.points,
                         real(wild) - base),
        })
    return start, rows


def main(folder):
    starts = range(6, LAST - HORIZON + 2)
    with Pool(initializer=setup, initargs=(folder,)) as pool:
        results = dict(pool.imap_unordered(replay, starts))
    gains = {}
    for name in ("one", "two", "form", "wildcard"):
        per_start = [mean(r[name][1] for r in results[s]) for s in starts]
        rows = [r[name] for s in starts for r in results[s]]
        gains[name] = mean(x[1] for x in rows)
        print(f"{name:9} n={len(rows)} expected {mean(x[0] for x in rows):+.1f}, "
              f"real {gains[name]:+.1f} over {HORIZON} gameweeks "
              f"(helped in {mean(x[1] > 0 for x in rows):.0%}, by start "
              f"{[round(x, 1) for x in per_start]}, spread {stdev(per_start):.1f})")
    passed = gains["one"] > max(0, gains["form"])
    print("PASS" if passed else "FAIL", "- one transfer must beat doing nothing and beat form")
    return passed


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) else 1)
