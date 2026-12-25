import copy

import pytest

from projections import project

SCORING = {
    "short_play": 1, "long_play": 2, "assists": 3, "saves": 1, "bonus": 1, "yellow_cards": -1,
    "goals_scored": {"GKP": 10, "DEF": 6, "MID": 5, "FWD": 4},
    "clean_sheets": {"GKP": 4, "DEF": 4, "MID": 1, "FWD": 0},
    "goals_conceded": {"GKP": -1, "DEF": -1, "MID": 0, "FWD": 0},
    "defensive_contribution": {"GKP": 0, "DEF": 2, "MID": 2, "FWD": 2},
}


def stats(minutes=90, xg="0.50"):
    return {"minutes": minutes, "expected_goals": xg, "expected_assists": "0.10", "saves": 0,
            "bonus": 0, "yellow_cards": 0, "defensive_contribution": 0,
            "expected_goals_conceded": "1.20"}


def player(pid, club, status="a", chance=None):
    return {"id": pid, "team": club, "element_type": 4, "status": status,
            "chance_of_playing_next_round": chance}


def fixture(fid, event, home, away, fdr_home=3, fdr_away=3, finished=False):
    return {"id": fid, "event": event, "team_h": home, "team_a": away, "finished": finished,
            "team_h_difficulty": fdr_home, "team_a_difficulty": fdr_away}


@pytest.fixture
def world():
    bootstrap = {"game_config": {"scoring": SCORING}, "elements": [player(1, 1), player(2, 2)]}
    fixtures = [fixture(1, 1, 1, 2, finished=True), fixture(2, 2, 2, 1, finished=True),
                fixture(3, 3, 1, 2)]
    live = lambda f: {"elements": [{"id": p, "stats": stats(), "explain": [{"fixture": f}]}
                                   for p in (1, 2)]}
    return bootstrap, fixtures, {1: live(1), 2: live(2)}


def test_easier_fixture_is_worth_more(world):
    bootstrap, fixtures, lives = world
    normal = project(bootstrap, fixtures, lives, 3)[1].points
    fixtures[2]["team_h_difficulty"] = 2
    assert project(bootstrap, fixtures, lives, 3)[1].points > normal


def test_availability_scales_points(world):
    bootstrap, fixtures, lives = world
    full = project(bootstrap, fixtures, lives, 3)[1].points
    bootstrap["elements"][0].update(status="d", chance_of_playing_next_round=50)
    assert project(bootstrap, fixtures, lives, 3)[1].points == pytest.approx(full / 2)
    bootstrap["elements"][0].update(status="i", chance_of_playing_next_round=None)
    assert project(bootstrap, fixtures, lives, 3)[1].points == 0


def test_blank_and_double_gameweeks(world):
    bootstrap, fixtures, lives = world
    single = project(bootstrap, fixtures, lives, 3)[1].points
    assert project(bootstrap, fixtures, lives, 4)[1].points == 0
    fixtures.append(dict(fixtures[2], id=4))
    assert project(bootstrap, fixtures, lives, 3)[1].points == pytest.approx(2 * single)


def test_future_and_unfinished_matches_are_ignored(world):
    bootstrap, fixtures, lives = world
    before = project(bootstrap, fixtures, lives, 3)[1].points
    changed = copy.deepcopy(lives)
    changed[3] = {"elements": [{"id": 1, "stats": stats(xg="9"), "explain": [{"fixture": 3}]}]}
    assert project(bootstrap, fixtures, changed, 3)[1].points == before
    assert project(bootstrap, fixtures, changed, 4)[1].xgi90 < 1   # fixture 3 not finished


def test_a_loanee_scores_nothing_only_against_their_club(world):
    bootstrap, fixtures, lives = world
    fixtures.append(fixture(4, 4, 1, 2))
    normal = project(bootstrap, fixtures, lives, 4)[1].points
    bootstrap["elements"][0]["scout_risks"] = [{"property": "loan_ineligible", "gameweek": 3}]
    banned = project(bootstrap, fixtures, lives, 3)[1]
    assert banned.points == 0 and banned.banned
    assert banned.minutes > 0 and banned.availability == 1      # still worth buying for later
    assert project(bootstrap, fixtures, lives, 3, False)[1].points == 0
    assert project(bootstrap, fixtures, lives, 4)[1].points == normal > 0


def test_a_loanee_can_play_the_other_match_of_a_double_gameweek(world):
    bootstrap, fixtures, lives = world
    fixtures.append(fixture(4, 3, 1, 2))
    both = project(bootstrap, fixtures, lives, 3)[1].points
    bootstrap["elements"][0]["scout_risks"] = [{"property": "loan_ineligible", "gameweek": 3}]
    one = project(bootstrap, fixtures, lives, 3)[1]
    assert one.points == pytest.approx(both / 2) and not one.banned
