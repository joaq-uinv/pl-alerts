"""How players do at home and away. Shown as information: it does not change the advice.

Each split has few matches, so using it in the projections made them worse in past
gameweeks. `factors` is the cautious version that review.py keeps measuring.
"""
from collections import defaultdict
from dataclasses import dataclass

from projections import AWAY_ATTACK, HOME_ATTACK

NOTABLE_MINUTES = 360     # needed at both venues before pointing out a difference
NOTABLE_GAP = 0.3         # xG+xA per 90
NOTABLE_RATIO = 2.0
PRIOR_90S = 8.0           # 90s at a venue before a player's own split weighs half


@dataclass
class Split:
    matches: int = 0
    minutes: int = 0
    points: int = 0
    xgi: float = 0.0

    @property
    def average(self):
        return self.points / self.matches if self.matches else 0.0

    @property
    def xgi90(self):
        return 90 * self.xgi / self.minutes if self.minutes else 0.0


def splits(bootstrap, fixtures, lives, before):
    """{player: {is_home: Split}}, from gameweeks where the player's club had one match."""
    club = {p["id"]: p["team"] for p in bootstrap["elements"]}
    by_id = {f["id"]: f for f in fixtures}
    result = defaultdict(lambda: {True: Split(), False: Split()})
    for gameweek, live in lives.items():
        if gameweek >= before:
            continue
        for e in live["elements"]:
            stats = e["stats"]
            if len(e["explain"]) != 1 or not stats["minutes"]:
                continue
            f = by_id[e["explain"][0]["fixture"]]
            if club.get(e["id"]) not in (f["team_h"], f["team_a"]):
                continue           # played it for a previous club
            s = result[e["id"]][club[e["id"]] == f["team_h"]]
            s.matches += 1
            s.minutes += stats["minutes"]
            s.points += stats["total_points"]
            s.xgi += float(stats["expected_goals"]) + float(stats["expected_assists"])
    return result


def notable(split):
    """The venue where the player is clearly better (True for home), or None."""
    home, away = split[True], split[False]
    if min(home.minutes, away.minutes) < NOTABLE_MINUTES:
        return None
    low, high = sorted((home.xgi90, away.xgi90))
    if high - low < NOTABLE_GAP or high < NOTABLE_RATIO * low:
        return None
    return home.xgi90 > away.xgi90


def factors(all_splits):
    """{player: {is_home: multiplier}} on top of the general home advantage."""
    result = {}
    for player, split in all_splits.items():
        minutes = split[True].minutes + split[False].minutes
        overall = 90 * (split[True].xgi + split[False].xgi) / minutes
        if not overall:
            continue
        result[player] = {}
        for home, general in ((True, HOME_ATTACK), (False, AWAY_ATTACK)):
            expected = overall * general
            s = split[home]
            result[player][home] = ((s.xgi + PRIOR_90S * expected)
                                    / (s.minutes / 90 + PRIOR_90S) / expected)
    return result
