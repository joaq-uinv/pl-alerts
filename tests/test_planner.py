import random

import chips
import lineup as lu
import market as mk
import planner

# Squad 1-15 (2-5-5-3) and 16-30 with the same positions, all at different clubs.
POSITION = {p: 1 if (q := (p - 1) % 15) < 2 else 2 if q < 7 else 3 if q < 12 else 4
            for p in range(1, 31)}
SQUAD = list(range(1, 16))


def make_market(bank=0, **changes):
    fields = dict(position=POSITION, club={p: p for p in POSITION},
                  price={p: 50 for p in POSITION}, selling={p: 50 for p in SQUAD}, bank=bank,
                  buyable=set(range(16, 31)), sellable=set(SQUAD))
    return planner.Market(**{**fields, **changes})


def make_weeks(boost, count=5):
    rival = lu.top_lineup(SQUAD, POSITION, {p: 4.0 for p in POSITION})
    return [planner.Week(17 + i, {p: 4.0 + boost.get(p, 0) for p in POSITION}, rival, "R")
            for i in range(count)]


def test_top_lineup_matches_exhaustive_search():
    rng = random.Random(1)
    for _ in range(20):
        points = {p: rng.uniform(0, 8) for p in SQUAD}
        fast, slow = (f(SQUAD, POSITION, points) for f in (lu.top_lineup, lu.best_lineup))
        assert lu.is_valid(fast.starters, POSITION)
        assert set(fast.starters) == set(slow.starters)
        assert (fast.captain, fast.vice, fast.bench) == (slow.captain, slow.vice, slow.bench)


def test_free_transfers():
    def weeks(*made):
        return [{"event": i + 1, "event_transfers": n} for i, n in enumerate(made)]
    assert mk.free_transfers(weeks(0), {}) == 1
    assert mk.free_transfers(weeks(0, 0), {}) == 2
    assert mk.free_transfers(weeks(0, 3), {}) == 1
    assert mk.free_transfers(weeks(*[0] * 9), {}) == 5
    assert mk.free_transfers(weeks(0, 0, 11), {3: "wildcard"}) == 2


def test_selling_price_keeps_half_the_profit():
    assert [mk.selling_price(50, now) for now in (47, 50, 51, 53)] == [47, 50, 50, 51]


def test_purchase_prices_ignore_free_hit():
    players = {1: {"now_cost": 60, "cost_change_start": 5}, 2: {"now_cost": 70,
               "cost_change_start": 0}}
    transfers = [{"time": "a", "event": 3, "element_in": 2, "element_in_cost": 66},
                 {"time": "b", "event": 4, "element_in": 1, "element_in_cost": 58}]
    assert mk.purchase_prices([1, 2], players, transfers, {4: "freehit"}) == {1: 55, 2: 66}


def test_recommends_a_clear_upgrade_and_ignores_a_trivial_one():
    plan, nothing = planner.best_transfers(SQUAD, make_weeks({30: 3}), make_market(), 1)
    assert [into for _, into in plan.moves] == [30] and plan.hits == 0
    assert plan.points > nothing.points
    assert planner.best_transfers(SQUAD, make_weeks({30: 0.05}), make_market(), 1)[0].moves == ()


def test_respects_budget_clubs_and_preferences():
    weeks = make_weeks({30: 3})
    prices = {p: 50 for p in POSITION} | {30: 60}
    dear = make_market(price=prices)
    assert planner.best_transfers(SQUAD, weeks, dear, 1)[0].moves == ()
    crowded = make_market(club={p: 1 if p in (1, 2, 3, 30) else p for p in POSITION},
                          sellable=set(SQUAD) - {1, 2, 3})
    assert planner.best_transfers(SQUAD, weeks, crowded, 1)[0].moves == ()
    keep = make_market(sellable=set(SQUAD) - {13, 14, 15})
    assert all(out < 13 for out, _ in planner.best_transfers(SQUAD, weeks, keep, 1)[0].moves)


def test_downgrade_can_pay_for_an_upgrade():
    prices = {p: 50 for p in POSITION} | {30: 60, 16: 40}
    plan, _ = planner.best_transfers(SQUAD, make_weeks({30: 4}), make_market(price=prices), 2)
    assert {into for _, into in plan.moves} == {30, 16}


def test_one_weak_player_does_not_crowd_out_the_others():
    weeks = make_weeks({15: -4.0, 25: 1.0})
    singles = [(out, into) for out in SQUAD for into in range(16, 31)
               if POSITION[out] == POSITION[into]] + [(15, p) for p in range(16, 31)]
    prices = {p: 50 for p in POSITION}
    kept = planner._shortlist(singles, weeks, prices, prices)
    assert {out for out, _ in kept} == set(SQUAD)
    assert sum(out == 15 for out, _ in kept) == planner.PER_PLAYER
    assert (10, 25) in kept


def test_transfers_already_made_leave_no_room_for_another_hit():
    weeks = make_weeks({30: 9, 27: 9})
    plan, nothing = planner.best_transfers(SQUAD, weeks, make_market(), 0, spent_hits=1)
    assert plan.moves == () and nothing.hits == 1


def test_hit_only_when_it_raises_this_weeks_odds():
    market = make_market()
    small = planner.best_transfers(SQUAD, make_weeks({30: 3, 27: 3}), market, 1)[0]
    assert small.hits == 0 and len(small.moves) == 1
    large = planner.best_transfers(SQUAD, make_weeks({30: 9, 27: 9}), market, 1)[0]
    assert large.hits == 1 and len(large.moves) == 2


ALL_CHIPS = [{"name": "3xc", "start_event": 1, "stop_event": 19},
             {"name": "3xc", "start_event": 20, "stop_event": 38},
             {"name": "wildcard", "start_event": 2, "stop_event": 19}]


def test_chips_left_by_half():
    used = [{"name": "3xc", "event": 5}]
    assert chips.chips_left(ALL_CHIPS, used, 17) == {"wildcard": 19}
    assert chips.chips_left(ALL_CHIPS, used, 20) == {"3xc": 38}


def test_triple_captain_waits_for_best_week_before_expiry():
    weeks = make_weeks({})
    for week in weeks:
        week.rival = None
    weeks[1].points[15] = 8.0
    weeks[4].points[15] = 20.0      # after the chip expires
    advice = chips.advise_triple_captain(SQUAD, weeks, POSITION, 19)
    assert (advice.play_in, advice.captain) == (18, 15)
    assert chips.advise_triple_captain(SQUAD, make_weeks({}), POSITION, 38).play_in is None


def test_wildcard_never_shares_a_gameweek_with_another_chip():
    weeks, market = make_weeks({p: 2 for p in range(16, 31)}), make_market()
    plan, _ = planner.best_transfers(SQUAD, weeks, market, 1)
    assert chips.advise_wildcard(SQUAD, weeks, market, plan, 19).play_in == 17
    assert chips.advise_wildcard(SQUAD, weeks, market, plan, 19, taken=17).play_in == 18
    assert chips.advise_wildcard(SQUAD, weeks, market, plan, 17, taken=17).play_in is None
