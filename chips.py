"""Which chips are left, and when to play Triple Captain and Wildcard."""
from dataclasses import dataclass

import planner

HORIZON = len(planner.WEIGHTS)
TRIPLE_MIN_POINTS = 9.0          # when there is no hurry, wait for something this good
WILDCARD_MIN_GAIN = 8.0          # projected points over the horizon, if it is about to expire
WILDCARD_MIN_GAIN_EARLY = 35.0   # and when it is not


@dataclass
class ChipAdvice:
    chip: str                    # "3xc" or "wildcard"
    expires: int                 # last gameweek it can be played
    play_in: int | None          # suggested gameweek, None to keep it
    gain: float                  # projected points
    odds_gain: float = 0.0
    captain: int | None = None
    rival_name: str | None = None


def chips_left(all_chips, used, gameweek):
    """{chip: last gameweek it can be played} for chips usable in this gameweek."""
    return {c["name"]: c["stop_event"] for c in all_chips
            if c["start_event"] <= gameweek <= c["stop_event"]
            and not any(u["name"] == c["name"]
                        and c["start_event"] <= u["event"] <= c["stop_event"] for u in used)}


def advise_triple_captain(squad, weeks, position, expires):
    """None if there is no gameweek left to play it."""
    options = planner.triple_captain(squad, [w for w in weeks if w.gameweek <= expires], position)
    if not options:
        return None
    week, captain, odds_gain, points = max(options, key=lambda o: (o[2], o[3]))
    hurry = expires <= weeks[-1].gameweek
    worth_it = hurry or points >= TRIPLE_MIN_POINTS
    return ChipAdvice("3xc", expires, week.gameweek if worth_it else None, points, odds_gain,
                      captain, week.rival_name)


def advise_wildcard(squad, weeks, market, plan, expires, taken=None):
    """`taken` is a gameweek already used by another chip: only one is allowed per gameweek."""
    rebuilt = planner.rebuild(squad, weeks, market)
    gain = planner.evaluate(rebuilt, (), weeks, market).points - plan.points
    first = weeks[0].gameweek
    play_in = first + 1 if taken == first else first
    hurry = expires <= weeks[-1].gameweek
    worth_it = gain >= (WILDCARD_MIN_GAIN if hurry else WILDCARD_MIN_GAIN_EARLY)
    return ChipAdvice("wildcard", expires,
                      play_in if worth_it and play_in <= expires else None, gain)
