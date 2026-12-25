"""Expected FPL points per player for one gameweek, from public FPL data only."""
import math
from collections import defaultdict
from dataclasses import dataclass, field

POSITIONS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}

# FDR 3 at a neutral venue is 1.0; higher means easier to score / harder to concede.
FDR_ATTACK = {1: 1.30, 2: 1.15, 3: 1.00, 4: 0.87, 5: 0.75}
HOME_ATTACK, AWAY_ATTACK = 1.08, 0.92

MINUTES_HALF_LIFE = 2.5   # gameweeks: playing time changes quickly
RATES_HALF_LIFE = 10.0    # gameweeks: underlying quality changes slowly
PRIOR_90S = 4.0           # how many 90s of positional average each player starts with
PRIOR_MATCHES = 4.0       # same idea for clubs' expected goals conceded

RATE_STATS = ("expected_goals", "expected_assists", "saves", "bonus",
              "yellow_cards", "defcon_hit")


@dataclass
class Projection:
    points: float = 0.0
    minutes: float = 0.0          # expected minutes per fixture, availability included
    availability: float = 1.0
    xgi90: float = 0.0
    fixtures: list = field(default_factory=list)   # (rival club id, is_home, fdr)
    banned: bool = False          # on loan and facing their parent club


def availability(player):
    chance = player.get("chance_of_playing_next_round")
    if chance is not None:
        return chance / 100
    return 1.0 if player["status"] == "a" else 0.0


def loan_ban(player, gameweek):
    """On loan and facing their parent club. FPL still reports the player as available."""
    return any(r["property"] == "loan_ineligible" and r["gameweek"] == gameweek
               for r in player.get("scout_risks") or [])


def match_history(lives, fixtures, before):
    """{player: [(gameweek, matches, stats)]} from finished fixtures before a gameweek."""
    finished = {f["id"] for f in fixtures if f["finished"] or f.get("finished_provisional")}
    history = defaultdict(list)
    for gameweek, live in lives.items():
        if gameweek >= before:
            continue
        for e in live["elements"]:
            played = [x["fixture"] for x in e["explain"]]
            if played and all(f in finished for f in played):
                history[e["id"]].append((gameweek, len(played), e["stats"]))
    return history


def _decay(gameweek, latest, half_life):
    return 0.5 ** ((latest - gameweek) / half_life)


def _stat(stats, name, position):
    if name == "defcon_hit":
        if position == "GKP":
            return 0.0
        return float(stats["defensive_contribution"] >= (10 if position == "DEF" else 12))
    return float(stats[name])


def _club_xgc(players, history, latest):
    """Recency-weighted expected goals conceded per match, shrunk to the league average."""
    per_match = defaultdict(dict)
    for pid, rows in history.items():
        club = players[pid]["team"]
        for gameweek, matches, stats in rows:
            if stats["minutes"] >= 90 * matches:
                per_match[club][gameweek] = max(per_match[club].get(gameweek, 0.0),
                                                float(stats["expected_goals_conceded"]) / matches)
    values = [v for games in per_match.values() for v in games.values()]
    league = sum(values) / len(values) if values else 1.4
    result = defaultdict(lambda: league)
    for club, games in per_match.items():
        weights = {g: _decay(g, latest, RATES_HALF_LIFE) for g in games}
        result[club] = ((sum(weights[g] * v for g, v in games.items()) + PRIOR_MATCHES * league)
                        / (sum(weights.values()) + PRIOR_MATCHES))
    return result


def _playing_time(rows, latest):
    """Expected share of matches played at all, played 60+, and minutes per match."""
    total = any_ = sixty = minutes = 0.0
    for gameweek, matches, stats in rows:
        w = _decay(gameweek, latest, MINUTES_HALF_LIFE) * matches
        m = stats["minutes"] / matches
        total += w
        any_ += w * (m > 0)
        sixty += w * (m >= 60)
        minutes += w * min(m, 90)
    return (any_ / total, sixty / total, minutes / total) if total else (0.0, 0.0, 0.0)


def project(bootstrap, fixtures, lives, gameweek, use_availability=True, venue_factors=None):
    """{player id: Projection} for a gameweek, using only earlier gameweeks' stats.

    `venue_factors` applies each player's own home and away record; see venue.py.
    """
    scoring = bootstrap["game_config"]["scoring"]
    players = {p["id"]: p for p in bootstrap["elements"]}
    history = {pid: rows for pid, rows in match_history(lives, fixtures, gameweek).items()
               if pid in players}
    latest = gameweek - 1

    totals, pooled = {}, defaultdict(lambda: defaultdict(float))
    for pid, rows in history.items():
        position = POSITIONS[players[pid]["element_type"]]
        t = defaultdict(float)
        for gw, _, stats in rows:
            w = _decay(gw, latest, RATES_HALF_LIFE)
            t["90s"] += w * stats["minutes"] / 90
            for name in RATE_STATS:
                t[name] += w * _stat(stats, name, position)
        totals[pid] = t
        for name, value in t.items():
            pooled[position][name] += value

    club_xgc = _club_xgc(players, history, latest)
    schedule = defaultdict(list)
    for f in fixtures:
        if f["event"] == gameweek:
            schedule[f["team_h"]].append((f["team_a"], True, f["team_h_difficulty"]))
            schedule[f["team_a"]].append((f["team_h"], False, f["team_a_difficulty"]))

    result = {}
    for pid, player in players.items():
        position = POSITIONS[player["element_type"]]
        t, pool = totals.get(pid, defaultdict(float)), pooled[position]
        rate = {n: (t[n] + PRIOR_90S * (pool[n] / pool["90s"] if pool["90s"] else 0.0))
                / (t["90s"] + PRIOR_90S) for n in RATE_STATS}
        p_any, p_sixty, minutes = _playing_time(history.get(pid, ()), latest)
        available = availability(player) if use_availability else 1.0
        share = minutes / 90

        points = 0.0
        for _, home, fdr in schedule[player["team"]]:
            attack = FDR_ATTACK[fdr] * (HOME_ATTACK if home else AWAY_ATTACK)
            if venue_factors and pid in venue_factors:
                attack *= venue_factors[pid][home]
            conceded = club_xgc[player["team"]] / FDR_ATTACK[fdr]
            conceded *= AWAY_ATTACK if home else HOME_ATTACK
            points += (
                scoring["short_play"] * (p_any - p_sixty) + scoring["long_play"] * p_sixty
                + share * attack * (rate["expected_goals"] * scoring["goals_scored"][position]
                                    + rate["expected_assists"] * scoring["assists"])
                + share * (rate["bonus"] * scoring["bonus"]
                           + rate["yellow_cards"] * scoring["yellow_cards"]
                           + rate["saves"] / 3 * scoring["saves"]
                           + rate["defcon_hit"] * scoring["defensive_contribution"][position])
                + p_sixty * math.exp(-conceded) * scoring["clean_sheets"][position]
                + share * conceded / 2 * scoring["goals_conceded"][position] * 0.75
            )
        # The ban is for one gameweek, so it does not lower the availability, which can carry over.
        # FPL does not say which match it is, so a double gameweek loses an average one.
        matches = len(schedule[player["team"]])
        if banned := loan_ban(player, gameweek) and matches > 0:
            points *= (matches - 1) / matches
        result[pid] = Projection(points * available, minutes * available,
                                 available, rate["expected_goals"] + rate["expected_assists"],
                                 schedule[player["team"]], banned and matches == 1)
    return result
