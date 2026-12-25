import pytest

import venue
from venue import Split


def world(home_xg="1.00", away_xg="0.20", matches=5):
    bootstrap = {"elements": [{"id": 1, "team": 1}]}
    fixtures, lives = [], {}
    for n in range(1, 2 * matches + 1):
        home = n % 2 == 1
        fixtures.append({"id": n, "team_h": 1 if home else 2, "team_a": 2 if home else 1})
        lives[n] = {"elements": [{"id": 1, "explain": [{"fixture": n}], "stats": {
            "minutes": 90, "total_points": 8 if home else 2, "expected_assists": "0.00",
            "expected_goals": home_xg if home else away_xg}}]}
    return bootstrap, fixtures, lives


def test_splits_by_venue_and_ignores_later_gameweeks():
    split = venue.splits(*world(), before=10)[1]
    assert (split[True].matches, split[False].matches) == (5, 4)
    assert (split[True].average, split[False].average) == (8, 2)
    assert split[True].xgi90 == pytest.approx(1.0)


def test_skips_double_gameweeks_and_matches_for_another_club():
    bootstrap, fixtures, lives = world(matches=1)
    lives[1]["elements"][0]["explain"] *= 2
    fixtures[1] |= {"team_h": 3, "team_a": 4}
    assert 1 not in venue.splits(bootstrap, fixtures, lives, 9)


@pytest.mark.parametrize("home, away, better", [
    (Split(8, 720, 60, 8.0), Split(8, 720, 20, 3.0), True),
    (Split(8, 720, 20, 3.0), Split(8, 720, 60, 8.0), False),
    (Split(8, 720, 60, 8.0), Split(3, 270, 5, 0.5), None),      # too few minutes away
    (Split(8, 720, 60, 1.6), Split(8, 720, 60, 0.4), None),     # both low
    (Split(8, 720, 60, 8.0), Split(8, 720, 60, 5.0), None),     # not that different
])
def test_notable(home, away, better):
    assert venue.notable({True: home, False: away}) is better


def test_factors_are_cautious():
    f = venue.factors(venue.splits(*world(), before=99))[1]
    assert 1 < f[True] < 1.0 / (0.6 * venue.HOME_ATTACK)
    assert f[False] < 1
