import json
from datetime import datetime, timedelta, timezone

import pytest

import advisor
import lineup as lu
from projections import Projection

DEADLINE = datetime(2026, 12, 26, 11, tzinfo=timezone.utc)
POSITION = {p: 1 if p <= 2 else 2 if p <= 7 else 3 if p <= 12 else 4 for p in range(1, 16)}


@pytest.mark.parametrize("hours, last, expected", [
    (60, None, None), (47, None, 48), (47, 48, None), (36, None, 48), (23, 48, 24),
    (23, 24, None), (3.5, 24, 4), (3.5, 4, None), (3.5, None, 4), (-1, None, None),
])
def test_due_slot(hours, last, expected):
    assert advisor.due_slot(hours, last) == expected


def test_find_rival_on_either_side():
    match = {"entry_1_entry": 7, "entry_1_name": "A", "entry_2_entry": 9, "entry_2_name": "B"}
    assert advisor.find_rival([match], 7) == (9, "B")
    assert advisor.find_rival([match], 9) == (7, "A")
    assert advisor.find_rival([match], 5) is None


@pytest.fixture
def world(monkeypatch, tmp_path):
    projections = {p: Projection(float(p), 90, 1.0, 0.1, [(2, True, 3)]) for p in POSITION}
    bootstrap = {
        "events": [{"id": 17, "is_next": True, "deadline_time": "2026-12-26T11:00:00Z"}],
        "teams": [{"id": 2, "short_name": "TWO"}],
        "elements": [{"id": p, "web_name": f"P{p}", "element_type": n}
                     for p, n in POSITION.items()],
    }

    def advise(*_):
        points = {p: x.points for p, x in projections.items()}
        line = lu.best_lineup(list(POSITION), POSITION, points)
        return advisor.Advice(17, DEADLINE, line, line, "Rival & Co", line, line,
                              lu.match_odds(line, line, points)), projections

    sent = []
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"timezone": "America/Argentina/Buenos_Aires"}))
    monkeypatch.setattr(advisor, "CONFIG", config)
    monkeypatch.setattr(advisor, "PREFERENCES", config)
    monkeypatch.setattr(advisor.journal, "FILE", tmp_path / "log.json")
    monkeypatch.setattr(advisor.pd, "FILE", tmp_path / "pending.json")
    monkeypatch.setattr(advisor, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(advisor, "fetch", lambda _: bootstrap)
    monkeypatch.setattr(advisor, "advise", advise)
    monkeypatch.setattr(advisor, "send", sent.append)
    return sent, projections


def run(hours, *args):
    advisor.main(list(args), now=DEADLINE - timedelta(hours=hours))


def test_message_shows_rival_formation_and_local_time(world):
    run(40)
    text = world[0][0]
    assert "Rival &amp; Co" in text and "sáb 26/12 08:00" in text
    assert "Rival en la fecha 16 (3-4-3)" in text


def test_final_notice_only_when_something_changed(world):
    sent, projections = world
    run(40), run(39), run(23)
    assert len(sent) == 2
    run(3.5)
    assert len(sent) == 2


def test_final_notice_warns_about_new_injury(world):
    sent, projections = world
    run(23)
    projections[15] = Projection(0.0, 0, 0.0, 0.1, [(2, True, 3)])
    run(3.5), run(2.5)
    assert len(sent) == 2
    assert "Cambio de último momento" in sent[1]


def test_failed_send_is_retried(world, monkeypatch):
    def fail(_):
        raise RuntimeError("no network")
    monkeypatch.setattr(advisor, "send", fail)
    with pytest.raises(RuntimeError):
        run(40)
    assert not advisor.STATE.exists()


def test_preview_neither_sends_nor_saves(world, capsys):
    run(100, "--preview")
    assert world[0] == [] and not advisor.STATE.exists()
    assert "Fecha 17" in capsys.readouterr().out


def test_preferences_match_names_and_report_typos():
    bootstrap = {"teams": [{"id": 1, "name": "Arsenal", "short_name": "ARS"},
                           {"id": 2, "name": "Chelsea", "short_name": "CHE"}],
                 "elements": [{"id": 10, "web_name": "Silva", "team": 1},
                              {"id": 11, "web_name": "Silva", "team": 2}]}
    never_sell, never_buy, unknown = advisor.read_preferences(
        {"never_sell": ["silva (che)"], "never_buy": ["Nobody"], "avoid_clubs": ["Arsenal"]},
        bootstrap)
    assert (never_sell, never_buy, unknown) == ({11}, {10}, ["Nobody"])


def test_suspension_clears_but_long_injury_does_not():
    out = Projection(availability=0.0)
    assert advisor.later_availability({"status": "s"}, out) == 1
    assert advisor.later_availability({"status": "i"}, out) == 0
    assert advisor.later_availability({"status": "d"}, Projection(availability=0.5)) == 1


def test_advice_is_logged_for_the_review(world):
    run(40)
    saved = json.loads(advisor.journal.FILE.read_text())
    assert saved["season"] == "2026-27" and saved["gameweeks"]["17"]["lineup"]["captain"] == 15


def test_a_loan_ban_rules_a_player_out_for_that_gameweek_only():
    fit, hurt = Projection(), Projection(availability=0.0)
    now = {1: fit, 2: Projection(banned=True), 3: hurt, 4: hurt}
    players = {1: {"status": "a"}, 2: {"status": "a"}, 3: {"status": "i"}, 4: {"status": "s"}}
    assert advisor.who_can_play(players, now) == {1: True, 2: False, 3: False, 4: False}
    later = {1: Projection(banned=True), 2: fit, 3: fit, 4: fit}
    assert advisor.who_can_play(players, now, later) == {1: False, 2: True, 3: False, 4: True}


def test_says_when_a_loan_ban_is_the_reason():
    fit, banned = (Projection(5, 90, 1.0, 0.1, [(2, True, 3)], b) for b in (False, True))
    assert "préstamo" in advisor.why(1, 2, {1: fit, 2: banned})
