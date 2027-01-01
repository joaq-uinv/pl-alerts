"""Every club's goals and news as data files, for the charts to draw.

Usage: python clubstats.py
Runs hourly and rewrites a file only when its content changed. docs/data-files.md describes them.
"""
import json
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import alerts
import clubs
import news
import predicted
from advisor import next_event
from clients import GameUpdating, fetch

DATA = Path(__file__).with_name("data")
GOALS, NEWS, PLAYERS = DATA / "goals.json", DATA / "news.json", DATA / "players.json"
# The data behind the Premier League's site. FPL does not say which assist goes with which goal.
EVENTS = "https://sdp-prem-prod.premier-league-prod.pulselive.com/api/v1/matches/{}/events"
READING_TIME = 60            # seconds for all the matches; the rest wait for the next run
HALVES = {"FirstHalf": 45, "SecondHalf": 90}
KINDS = {"Goal": "goal", "Penalty": "penalty", "Own": "own"}
SIDES = {"home": ("h", "a"), "away": ("a", "h")}


def match_events(code):
    """The match's events from the Premier League's site, or None if they cannot be read."""
    request = urllib.request.Request(EVENTS.format(code), headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=15) as r:
            return json.load(r)
    except predicted.UNREADABLE as e:
        print(f"Goals of match {code} not read: {e!r}")
        return None


def stat(fixture, name, side):
    """[(player id, amount)] FPL gives for one side of a match."""
    return [(x["element"], x["value"]) for s in fixture["stats"] if s["identifier"] == name
            for x in s[side]]


def minute(goal):
    """The minute, with the time added at the end of the half apart: 46 in the first is 45+1."""
    time, end = int(goal["time"]), HALVES.get(goal.get("period"), 90)
    return {"minute": min(time, end), **({"added": time - end} if time > end else {})}


def detailed(events, side, score, by_code):
    """The goals in order, with minute and assist, or None if they do not add up to the score."""
    try:
        goals = [{"player": by_code[int(g["playerId"])], "kind": KINDS[g["goalType"]], **minute(g),
                  "assist": by_code[int(g["assistPlayerId"])] if g.get("assistPlayerId") else None}
                 for g in sorted(events[f"{side}Team"]["goals"], key=lambda g: g["timestamp"])]
    except (KeyError, TypeError, ValueError):
        return None
    return goals if len(goals) == score else None


def plain(fixture, side):
    """The goals as FPL gives them: no order, no minute, and "assist" left out as unknown."""
    own, other = SIDES[side]
    return ([{"player": p, "kind": "goal"} for p, n in stat(fixture, "goals_scored", own)
             for _ in range(n)]
            + [{"player": p, "kind": "own"} for p, n in stat(fixture, "own_goals", other)
               for _ in range(n)])


def score_of(fixture):
    return {"home": fixture["team_h_score"], "away": fixture["team_a_score"]}


def fpl_assists(fixture):
    return {side: [p for p, n in stat(fixture, "assists", own) for _ in range(n)]
            for side, (own, _) in SIDES.items()}


def unchanged(old, fixture):
    """Whether FPL still says what it said when the match was read. It corrects some later."""
    def scorers(goals):
        return {side: sorted((g["player"], g["kind"] == "own") for g in goals[side])
                for side in SIDES}
    return (old["score"] == score_of(fixture) and old["fpl_assists"] == fpl_assists(fixture)
            and scorers(old["goals"]) == scorers({side: plain(fixture, side) for side in SIDES}))


def match(fixture, by_code, until):
    score = score_of(fixture)
    readable = any(score.values()) and time.monotonic() < until
    events = match_events(fixture["code"]) if readable else {}
    goals = {side: detailed(events, side, score[side], by_code) if score[side] else []
             for side in SIDES}
    complete = None not in goals.values()
    return {"id": fixture["id"], "gameweek": fixture["event"], "kickoff": fixture["kickoff_time"],
            "home": fixture["team_h"], "away": fixture["team_a"], "score": score,
            "complete": complete,
            "goals": goals if complete else {side: plain(fixture, side) for side in SIDES},
            # FPL gives more assists than the official ones, such as for winning a penalty.
            "fpl_assists": fpl_assists(fixture)}


def club_then(fixtures):
    """{(match, player): club} for the players FPL lists in each match. Some changed clubs later."""
    return {(f["id"], x["element"]): f[team] for f in fixtures for s in f["stats"]
            for key, team in (("h", "team_h"), ("a", "team_a")) for x in s[key]}


def expected_goals(bootstrap, fixtures, lives, gameweek):
    """{club: {gameweek: xG}}. Players count for the club they played for that gameweek."""
    club = {p["id"]: p["team"] for p in bootstrap["elements"]}
    by_id = {f["id"]: f for f in clubs.played(fixtures, gameweek)}
    side = club_then(by_id.values())
    result = defaultdict(lambda: defaultdict(float))
    for n, live in lives.items():
        for e in live["elements"]:
            xg = float(e["stats"].get("expected_goals") or 0)
            ids = [m["fixture"] for m in e["explain"] if m["fixture"] in by_id]
            if xg and ids:
                result[side.get((ids[0], e["id"]), club.get(e["id"]))][n] += xg
    return {c: {n: round(x, 2) for n, x in sorted(weeks.items())} for c, weeks in result.items()}


def players_data(bootstrap, fixtures, lives, gameweek, known=()):
    """Every player's matches up to a gameweek, for any club, as in /jugador.

    FPL does not always say which side someone with few minutes was on. `known` are the players
    saved before: they keep the side they had, even if they change clubs.
    """
    before = {(p["id"], n, rival) for p in known for n, rival, *_ in p["matches"]}
    by_id = {f["id"]: f for f in clubs.played(fixtures, gameweek)}
    then = club_then(by_id.values())
    matches, expected = defaultdict(list), defaultdict(dict)
    club = {p["id"]: p["team"] for p in bootstrap["elements"]}
    for n, live in sorted(lives.items()):
        for e in live["elements"]:
            played = []
            for m in e["explain"]:
                f, value = by_id.get(m["fixture"]), defaultdict(int)
                for s in m["stats"]:
                    value[s["identifier"]] += s["value"]
                if not f or not value["minutes"]:
                    continue
                team = then.get((f["id"], e["id"])) or next(
                    (f[own] for own, rival in (("team_h", "team_a"), ("team_a", "team_h"))
                     if (e["id"], n, f[rival]) in before), club.get(e["id"]))
                if team not in (f["team_h"], f["team_a"]):
                    continue            # nothing says which side the player was on
                home = team == f["team_h"]
                played.append((f["kickoff_time"], [
                    n, f["team_a" if home else "team_h"], int(home),
                    value["goals_scored"], value["assists"], value["minutes"]]))
            if played:
                matches[e["id"]] += [m for _, m in sorted(played)]
                # FPL gives it for the whole gameweek, also when there are two matches.
                expected[e["id"]][n] = float(e["stats"].get("expected_goal_involvements") or 0)

    def verdict(played):
        def output(home):
            return clubs.Output(*(sum(m[i] for m in played if m[2] == home) for i in (3, 4, 5)))
        return clubs.better({True: output(True), False: output(False)})
    return {
        "season": alerts.season_name(bootstrap["events"]), "gameweek": gameweek,
        "clubs": [{"id": t["id"], "name": t["name"], "short": t["short_name"]}
                  for t in bootstrap["teams"]],
        "players": [{"id": p["id"], "name": p["web_name"], "club": p["team"],
                     "verdict": verdict(matches[p["id"]]), "matches": matches[p["id"]],
                     "expected": {str(n): x for n, x in expected[p["id"]].items() if x},
                     **({"left": True} if p.get("status") == "u" else {})}
                    for p in bootstrap["elements"] if p["id"] in matches]}


def goals_data(bootstrap, fixtures, lives, gameweek, known=()):
    """Everything about goals up to a gameweek. `known` are matches read before."""
    by_code = {p["code"]: p["id"] for p in bootstrap["elements"]}
    done = {m["id"]: m for m in known if m["complete"]}

    until = time.monotonic() + READING_TIME

    def current(f):
        old = done.get(f["id"])
        if old and unchanged(old, f):
            return old
        new = match(f, by_code, until)
        # A failed second reading must not lose the detail; the next run tries again.
        return old if old and not new["complete"] and old["score"] == new["score"] else new

    played = sorted(clubs.played(fixtures, gameweek), key=lambda f: (f["kickoff_time"], f["id"]))
    with ThreadPoolExecutor(6) as pool:
        matches = list(pool.map(current, played))
    outputs = clubs.contributions(bootstrap, fixtures, lives, gameweek)
    named = {p for m in matches for goals in m["goals"].values() for g in goals
             for p in (g["player"], g.get("assist"))}
    named |= {p for m in matches for ids in m["fpl_assists"].values() for p in ids}
    here = {p["id"] for p in bootstrap["elements"] if p.get("status") != "u"}
    return {
        "season": alerts.season_name(bootstrap["events"]), "gameweek": gameweek,
        "clubs": [{"id": t["id"], "name": t["name"], "short": t["short_name"]}
                  for t in bootstrap["teams"]],
        "names": {str(p["id"]): p["web_name"] for p in bootstrap["elements"]
                  if p["id"] in named or p["id"] in outputs},
        "matches": matches,
        "xg": {str(c): {str(n): x for n, x in weeks.items()} for c, weeks in expected_goals(
            bootstrap, fixtures, lives, gameweek).items()},
        "players": [{"id": p["id"], "club": p["team"], **{
            "home" if home else "away": {"goals": o.goals, "assists": o.assists,
                                         "minutes": o.minutes}
            for home, o in outputs[p["id"]].items()}}
            for p in bootstrap["elements"] if p["id"] in outputs and p["id"] in here]}


def news_data(bootstrap, event):
    """Every club's injuries, suspensions and doubts, in the words of /noticias."""
    result = []
    for t in bootstrap["teams"]:
        squad = [p for p in bootstrap["elements"] if p["team"] == t["id"] and p["status"] != "u"]
        result.append({
            "id": t["id"], "name": t["name"], "short": t["short_name"],
            "involved": sum(map(news.involved, squad)),
            "players": [{
                "name": p["web_name"], "status": p["status"], "chance": now["chance"],
                "text": news.reason(now), "booked": "suspension_risk" in now["risks"],
                "involved": news.involved(p),
                "link": news.club_link(p)}
                for p, now in news.club_news(bootstrap, event, t["id"])]})
    return {"season": alerts.season_name(bootstrap["events"]), "gameweek": event["id"],
            "deadline": event["deadline_time"], "clubs": result}


def saved(path):
    return json.loads(path.read_text()) if path.exists() else {}


def save(path, content):
    """Write it with the time, only if something changed. Returns whether it did."""
    if {k: v for k, v in saved(path).items() if k != "changed"} == content:
        return False
    path.parent.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    path.write_text(json.dumps({"changed": now, **content}, ensure_ascii=False,
                               separators=(",", ":")) + "\n")
    return True


def main():
    bootstrap = fetch("bootstrap-static/")
    if event := next_event(bootstrap):
        print(f"News: {'saved' if save(NEWS, news_data(bootstrap, event)) else 'no change'}.")
    gameweek = alerts.latest_gameweek(bootstrap["events"])
    old = saved(GOALS)
    season = alerts.season_name(bootstrap["events"])
    if old.get("season") != season:
        old = {}
    if gameweek:         # every run: FPL corrects goals later, and players change clubs
        fixtures, lives = fetch("fixtures/"), alerts.fetch_lives(gameweek)
        players = saved(PLAYERS)
        known = players["players"] if players.get("season") == season else ()
        changed = save(PLAYERS, players_data(bootstrap, fixtures, lives, gameweek, known))
        print(f"Players up to gameweek {gameweek}: {'saved' if changed else 'no change'}.")
        changed = save(GOALS, goals_data(bootstrap, fixtures, lives, gameweek,
                                         old.get("matches", ())))
        print(f"Goals up to gameweek {gameweek}: {'saved' if changed else 'no change'}.")


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
