import json

import pytest

import clubstats

EVENT = {"id": 2, "is_next": True, "deadline_time": "2099-12-26T11:00:00Z",
         "finished": False, "data_checked": False}
BASE = {
    "events": [{"id": 1, "is_next": False, "deadline_time": "2099-08-21T17:30:00Z",
                "finished": True, "data_checked": True}, EVENT],
    "teams": [{"id": 1, "name": "One", "short_name": "ONE"}, {"id": 2, "name": "Two", "short_name": "TWO"}],
    "elements": [{"id": p, "code": 100 + p, "web_name": f"P{p}", "team": team, "status": "a", "news": "",
                  "chance_of_playing_next_round": None, "goals_scored": 1, "assists": 0}
                 for p, team in ((10, 1), (11, 1), (20, 2))],
}


def fixture(**other):
    def entries(*pairs):
        return [{"element": e, "value": v} for e, v in pairs]
    return {"id": 5, "code": 900, "event": 1, "finished": True, "kickoff_time": "2099-08-22T14:00:00Z",
            "team_h": 1, "team_a": 2, "team_h_score": 3, "team_a_score": 0, "stats": [
                {"identifier": "goals_scored", "h": entries((10, 1), (11, 1)), "a": []},
                {"identifier": "own_goals", "h": [], "a": entries((20, 1))},
                {"identifier": "assists", "h": entries((11, 2)), "a": []}]} | other


def goal(player, time, kind="Goal", assist=None):
    return {"playerId": str(100 + player), "goalType": kind, "time": str(time),
            "timestamp": f"20990822T14{time:02}00+0000"} | (
                {"assistPlayerId": str(100 + assist)} if assist else {})


EVENTS = {"homeTeam": {"goals": [goal(11, 50, "Penalty"), goal(10, 7, assist=11), goal(20, 30, "Own")]},
          "awayTeam": {"goals": []}}
LIVE = {"elements": [{"id": p, "stats": {"expected_goals": xg, "expected_goal_involvements": "0.61"},
                       "explain": [{"fixture": 5, "stats": [
    {"identifier": "minutes", "value": 90},
    {"identifier": "goals_scored", "value": int(p != 20)}]}]} for p, xg in ((10, "0.51"), (11, "0.20"), (20, "0.00"))]}


@pytest.fixture
def world(monkeypatch, tmp_path):
    """Runs the script; `world.reads` counts how many matches were read from the site."""
    class World:
        events, fixture, base, reads = EVENTS, fixture(), BASE, 0

        def run(self):
            clubstats.main()
            return [json.loads(p.read_text()) for p in (clubstats.GOALS, clubstats.NEWS)]
    w = World()

    def fetch(path):
        return w.base if "bootstrap" in path else LIVE if "live" in path else [w.fixture]

    def match_events(code):
        w.reads += 1
        return w.events
    monkeypatch.setattr(clubstats, "GOALS", tmp_path / "data" / "goals.json")
    monkeypatch.setattr(clubstats, "NEWS", tmp_path / "data" / "news.json")
    monkeypatch.setattr(clubstats, "PLAYERS", tmp_path / "data" / "players.json")
    monkeypatch.setattr(clubstats, "fetch", fetch)
    monkeypatch.setattr(clubstats.alerts, "fetch", fetch)
    monkeypatch.setattr(clubstats, "match_events", match_events)
    return w


def test_goals_come_in_order_with_assist_and_minute(world):
    [match] = world.run()[0]["matches"]
    assert match["complete"] and match["goals"] == {"away": [], "home": [
        {"player": 10, "kind": "goal", "minute": 7, "assist": 11},
        {"player": 20, "kind": "own", "minute": 30, "assist": None},
        {"player": 11, "kind": "penalty", "minute": 50, "assist": None}]}
    assert match["fpl_assists"] == {"home": [11, 11], "away": []}


@pytest.mark.parametrize("events", [
    None, {}, {"homeTeam": {"goals": EVENTS["homeTeam"]["goals"][:2]}},
    {"homeTeam": {"goals": [goal(99, 1), goal(10, 2), goal(11, 3)]}},
    {"homeTeam": {"goals": [goal(10, 1, "New kind"), goal(10, 2), goal(11, 3)]}}])
def test_without_a_detail_that_adds_up_it_uses_fpls_scorers(world, events):
    world.events = events
    [match] = world.run()[0]["matches"]
    assert not match["complete"] and match["goals"]["home"] == [
        {"player": 10, "kind": "goal"}, {"player": 11, "kind": "goal"}, {"player": 20, "kind": "own"}]


def test_every_score_equals_its_list_of_goals(world):
    for events in (EVENTS, None):
        world.events = events
        for match in world.run()[0]["matches"]:
            assert {side: len(goals) for side, goals in match["goals"].items()} == match["score"]


def test_reads_a_match_again_only_until_it_is_complete(world):
    world.events = None
    world.run()
    world.events = EVENTS
    assert world.run()[0]["matches"][0]["complete"] and world.reads == 2
    world.run()
    assert world.reads == 2


def test_files_change_only_with_their_content(world, monkeypatch):
    world.run()
    before = [p.read_text() for p in (clubstats.GOALS, clubstats.NEWS)]
    monkeypatch.setattr(clubstats, "datetime", None)      # writing again would need the time
    world.run()
    assert [p.read_text() for p in (clubstats.GOALS, clubstats.NEWS)] == before


def test_expected_goals_and_players_by_club(world):
    goals, _ = world.run()
    assert goals["xg"] == {"1": {"1": 0.71}}
    assert goals["players"][0] == {"id": 10, "club": 1, "home": {"goals": 1, "assists": 0, "minutes": 90},
                                   "away": {"goals": 0, "assists": 0, "minutes": 0}}


def test_expected_goals_stay_with_the_club_a_player_left(world):
    moved = [{**p, "team": 2} if p["id"] == 10 else p for p in BASE["elements"]]
    world.base = {**BASE, "elements": moved}
    assert world.run()[0]["xg"] == {"1": {"1": 0.71}}


def test_news_by_club(world):
    hurt = [{**p, "news": "Knee injury - Unknown return date", "chance_of_playing_next_round": 0,
             "scout_news_link": "javascript:alert(1)",
             "scout_risks": [{"property": "suspension_risk", "gameweek": None}]} if p["id"] == 11 else p for p in BASE["elements"]]
    world.base = {**BASE, "elements": hurt}
    _, found = world.run()
    assert found["season"] == "2099-00" and found["gameweek"] == 2 and found["clubs"][1] == {
        "id": 2, "name": "Two", "short": "TWO", "involved": 1, "players": []}
    assert found["clubs"][0] == {
        "id": 1, "name": "One", "short": "ONE", "involved": 2, "players": [{
        "name": "P11", "status": "a", "chance": 0, "booked": True,
        "text": "Lesión de rodilla, sin fecha de regreso; con la próxima amarilla queda suspendido",
        "involved": 1, "link": None}]}


def test_before_the_first_gameweek_only_the_news(world):
    world.base = {**BASE, "events": [EVENT]}
    clubstats.main()
    assert clubstats.NEWS.exists() and not clubstats.GOALS.exists()


def next_gameweek(world):
    world.base = {**BASE, "events": [BASE["events"][0], {**EVENT, "is_next": False, "finished": True,
                                                         "data_checked": True}]}


def test_a_match_fpl_corrected_is_read_again(world):
    world.run()
    world.events = {**EVENTS, "homeTeam": {"goals": [goal(10, 7), goal(20, 30, "Own"), goal(10, 50)]}}
    stats = [{"identifier": "goals_scored", "h": [{"element": 10, "value": 2}], "a": []},
             *fixture()["stats"][1:]]
    world.fixture = fixture(stats=stats)
    next_gameweek(world)
    assert [g["player"] for g in world.run()[0]["matches"][0]["goals"]["home"]] == [10, 20, 10]


def test_a_match_that_did_not_change_is_not_read_again(world):
    world.run()
    next_gameweek(world)
    clubstats.main()
    assert world.reads == 1


def test_reading_matches_has_a_time_limit(world, monkeypatch):
    monkeypatch.setattr(clubstats, "READING_TIME", -1)
    [match] = world.run()[0]["matches"]
    assert world.reads == 0 and not match["complete"] and len(match["goals"]["home"]) == 3


def test_a_cut_off_answer_counts_as_unreadable(monkeypatch):
    def cut(*_, **__):
        raise clubstats.predicted.http.client.IncompleteRead(b"")
    monkeypatch.setattr(clubstats.urllib.request, "urlopen", cut)
    assert clubstats.match_events(900) is None


def test_an_older_match_without_detail_is_retried_every_run(world):
    world.events = None
    world.run()
    saved = json.loads(clubstats.GOALS.read_text())
    clubstats.GOALS.write_text(json.dumps({**saved, "gameweek": 1, "matches": [
        {**saved["matches"][0], "gameweek": 0}]}))
    world.events = EVENTS
    assert world.run()[0]["matches"][0]["complete"]


def test_a_failed_second_reading_keeps_the_detail(world):
    [before] = world.run()[0]["matches"]
    stats = [{**s, "h": s["h"][:1]} if s["identifier"] == "assists" else s
             for s in world.fixture["stats"]]
    world.fixture, world.events = {**world.fixture, "stats": stats}, None
    assert world.run()[0]["matches"] == [before]


@pytest.mark.parametrize("time, period, minute", [
    ("46", "FirstHalf", {"minute": 45, "added": 1}), ("46", "SecondHalf", {"minute": 46}),
    ("93", "SecondHalf", {"minute": 90, "added": 3}), ("7", None, {"minute": 7})])
def test_added_time_belongs_to_its_half(time, period, minute):
    assert clubstats.minute({"time": time, "period": period}) == minute


def test_players_have_every_match_for_any_club(world):
    moved = [{**p, "team": 3} if p["id"] == 20 else p for p in BASE["elements"]]
    world.base = {**BASE, "elements": moved}
    world.fixture = fixture(stats=[*fixture()["stats"], {
        "identifier": "bps", "h": [], "a": [{"element": 20, "value": 5}]}])
    world.run()
    found = json.loads(clubstats.PLAYERS.read_text())
    assert (found["season"], found["gameweek"]) == ("2099-00", 1)
    assert found["players"][0] == {"id": 10, "name": "P10", "club": 1, "verdict": "pocos minutos",
                                   "matches": [[1, 2, 1, 1, 0, 90]], "expected": {"1": 0.61}}
    assert found["players"][2]["club"] == 3 and found["players"][2]["matches"] == [[1, 1, 0, 0, 0, 90]]


def test_players_without_minutes_or_a_known_side_are_left_out(world):
    moved = [{**p, "team": 3} if p["id"] == 20 else p for p in BASE["elements"]]
    bench = {"elements": [{**e, "explain": [{"fixture": 5, "stats": [
        {"identifier": "minutes", "value": 0 if e["id"] == 11 else 90}]}]} for e in LIVE["elements"]]}
    found = clubstats.players_data({**BASE, "elements": moved}, [fixture()], {1: bench}, 1)
    assert [p["id"] for p in found["players"]] == [10, 20]       # an own goal says 20's side
    found = clubstats.players_data({**BASE, "elements": moved}, [fixture(stats=[])], {1: bench}, 1)
    assert [p["id"] for p in found["players"]] == [10]


@pytest.mark.parametrize("new_club", [1, 3])        # the rival of that day, or neither
def test_a_transfer_does_not_change_past_matches(world, new_club):
    world.fixture = fixture(stats=[])               # FPL's lists do not name anyone
    world.run()
    moved = [{**p, "team": new_club, "status": "u"} if p["id"] == 20 else p for p in BASE["elements"]]
    world.base = {**BASE, "elements": moved}
    world.run()
    twenty = json.loads(clubstats.PLAYERS.read_text())["players"][2]
    assert twenty["matches"] == [[1, 1, 0, 0, 0, 90]]
    assert (twenty["club"], twenty["left"]) == (new_club, True)
