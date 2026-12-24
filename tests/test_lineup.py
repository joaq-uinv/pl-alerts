import lineup as lu

# 2 keepers, 5 defenders, 5 midfielders, 3 forwards: ids 1-15, points equal to the id.
POSITION = {p: 1 if p <= 2 else 2 if p <= 7 else 3 if p <= 12 else 4 for p in range(1, 31)}
SQUAD = list(range(1, 16))
POINTS = {p: float(p) for p in SQUAD}


def test_best_lineup_is_valid_and_picks_top_scorers():
    best = lu.best_lineup(SQUAD, POSITION, POINTS)
    assert lu.is_valid(best.starters, POSITION)
    assert set(best.starters) == {2, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15}
    assert (best.captain, best.vice) == (15, 14)
    assert best.bench == [1, 8, 4, 3]
    assert best.formation(POSITION) == "3-4-3"


def test_shared_players_cancel_out():
    line = lu.best_lineup(SQUAD, POSITION, POINTS)
    odds = lu.match_odds(line, line, POINTS)
    assert odds.mine == odds.rival
    assert abs(odds.win - odds.loss) < 1e-9
    assert abs(odds.win + odds.draw + odds.loss - 1) < 1e-9


def test_better_team_is_favourite():
    strong = lu.best_lineup(SQUAD, POSITION, POINTS)
    weak = lu.best_lineup(SQUAD, POSITION, {p: -x for p, x in POINTS.items()})
    assert lu.match_odds(strong, weak, POINTS).win > 0.9


def test_rival_estimate_replaces_unavailable_starter_and_captain():
    last = lu.best_lineup(SQUAD, POSITION, POINTS)
    available = {p: p != 15 for p in SQUAD}
    guess = lu.estimate_rival(last, POSITION, POINTS, available)
    assert 15 not in guess.starters and 8 in guess.starters
    assert guess.captain == 14 and guess.vice != 14
    assert lu.is_valid(guess.starters, POSITION)


def test_free_hit_squad_is_skipped():
    weeks = {8: {"active_chip": None, "picks": "kept"},
             9: {"active_chip": "freehit", "picks": "one-off"}}
    assert lu.permanent_picks(weeks.get, 10) == "kept"
    assert lu.permanent_picks(weeks.get, 9) == "kept"
