import json

import pytest

import alerts


def fixture(gameweek, home, hs, as_, away, goals=(), assists=(), finished=True):
    def entries(pairs):
        return [{"element": e, "value": v} for e, v in pairs]

    return {
        "id": 100 * (gameweek or 0) + home, "event": gameweek, "finished": finished, "team_h": home, "team_a": away,
        "team_h_score": hs, "team_a_score": as_,
        "stats": [
            {"identifier": "goals_scored", "h": entries(goals), "a": []},
            {"identifier": "assists", "h": [], "a": entries(assists)},
        ],
    }


def event(n, finished=True, checked=True):
    return {"id": n, "finished": finished, "data_checked": checked,
            "deadline_time": "2026-08-21T17:30:00Z"}


BASE = {
    "events": [event(1), event(2), event(3, checked=False), event(4, finished=False)],
    "teams": [{"id": 1, "name": "One"}, {"id": 2, "name": "Two & Co"}],
    "elements": [{"id": 10, "web_name": "Ten", "team": 1},
                 {"id": 20, "web_name": "Twenty", "team": 2}],
}
FIXTURES = [
    fixture(1, 1, 3, 1, 2, goals=[(10, 2)], assists=[(20, 1)]),
    fixture(2, 2, 0, 1, 1, goals=[(10, 1)]),
    fixture(3, 1, 9, 9, 2, goals=[(20, 9)]),
    fixture(None, 1, None, None, 2, finished=False),
]


def test_latest_gameweek_requires_confirmed_data():
    assert alerts.latest_gameweek(BASE["events"]) == 2
    assert alerts.latest_gameweek([event(1, finished=False)]) is None


def test_accumulates_up_to_gameweek_and_separates_its_own_share():
    t = alerts.compute(FIXTURES, 2)
    assert t["goals"] == ({10: 3}, {10: 1})
    assert t["assists"] == ({20: 1}, {})
    assert t["ga"] == ({10: 3, 20: 1}, {10: 1})


def test_ranking_shares_positions_and_reports_ties_cut_off():
    names = {i: f"P{i}" for i in range(1, 8)}
    lines = alerts.ranking({1: 9, 2: 5, 3: 5, 4: 2, 5: 1, 6: 1, 7: 1}, {2: 2}, names)
    assert lines == ["1. P1  9", "2. P2  5 (+2)", "2. P3  5", "4. P4  2",
                     "5. P5  1", "…y 2 más con 1"]


def test_messages_cover_clubs_and_players():
    scored, conceded, players = alerts.build_messages(BASE, FIXTURES, {}, 2)
    assert "Fin de la fecha 2" in scored
    assert "One</b>: 4 goles" in scored and "Two &amp; Co</b>: 4 goles" in conceded
    assert "Ten (One)  3 (+1)" in players


@pytest.fixture
def sent(monkeypatch, tmp_path):
    messages = []
    monkeypatch.setattr(alerts, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(alerts, "fetch",
                        lambda path: BASE if "bootstrap" in path
                        else {"elements": []} if "live" in path else FIXTURES)
    monkeypatch.setattr(alerts, "send", messages.append)
    return messages


def test_notifies_only_once_unless_forced(sent):
    alerts.main([])
    alerts.main([])
    assert len(sent) == 3
    alerts.main(["--force"])
    assert len(sent) == 6


def test_new_season_notifies_again(sent):
    alerts.STATE.write_text(json.dumps({"season": "2025-26", "gameweek": 38}))
    alerts.main([])
    assert len(sent) == 3


def test_failed_send_does_not_save_state(sent, monkeypatch):
    def fail(_):
        raise RuntimeError("no network")
    monkeypatch.setattr(alerts, "send", fail)
    with pytest.raises(RuntimeError):
        alerts.main([])
    assert not alerts.STATE.exists()


def test_preview_neither_sends_nor_saves(sent, capsys):
    alerts.main(["--preview"])
    assert sent == [] and not alerts.STATE.exists()
    assert "fecha 2" in capsys.readouterr().out
