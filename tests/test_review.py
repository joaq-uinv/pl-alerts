import json

import pytest

import lineup as lu
import review

POSITION = {p: 1 if p <= 2 else 2 if p <= 7 else 3 if p <= 12 else 4 for p in range(1, 17)}


def line(starters, bench, captain, vice):
    return {"starters": starters, "bench": bench, "captain": captain, "vice": vice}


GOOD = line([1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15], [2, 12, 6, 7], 15, 14)
STATS = {p: {"minutes": 90, "total_points": 2} for p in POSITION} | {
    15: {"minutes": 90, "total_points": 10}, 16: {"minutes": 90, "total_points": 12}}


def test_score_substitutes_and_falls_back_to_vice():
    stats = STATS | {15: {"minutes": 0, "total_points": 0},
                     12: {"minutes": 30, "total_points": 5}}
    # 15 is out: 12 comes in, and 14 doubles.
    assert lu.score(lu.Lineup(**GOOD), POSITION, stats) == 9 * 2 + 5 + 2 * 2


def test_score_with_chips():
    assert lu.score(lu.Lineup(**GOOD), POSITION, STATS) == 40
    assert lu.score(lu.Lineup(**GOOD), POSITION, STATS, captain_multiplier=3) == 50
    assert lu.score(lu.Lineup(**GOOD), POSITION, STATS, bench_boost=True) == 48


@pytest.fixture
def world(monkeypatch, tmp_path):
    entry = {"lineup": GOOD, "win": 0.53, "hits": 1, "chip": None, "active_chip": None,
             "full": line([*GOOD["starters"][:-1], 16], GOOD["bench"], 16, 14),
             "moves": [[15, 16]]}
    log = {"season": "2026-27", "gameweeks": {"17": entry, "18": entry}}
    (tmp_path / "log.json").write_text(json.dumps(log))
    (tmp_path / "config.json").write_text('{"manager_id": 1, "league_id": 5}')

    def fetch(path):
        if "bootstrap" in path:
            return {"events": [{"id": n, "finished": n == 17, "data_checked": n == 17,
                                "deadline_time": "2026-08-21T17:30:00Z"} for n in (17, 18)],
                    "elements": [{"id": p, "element_type": n, "web_name": f"P{p}"}
                                 for p, n in POSITION.items()]}
        if "live" in path:
            return {"elements": [{"id": p, "stats": s} for p, s in STATS.items()]}
        if "h2h" in path:
            return {"results": [{"entry_1_entry": 1, "entry_1_name": "Me",
                                 "entry_2_entry": 2, "entry_2_name": "Him"}]}
        points = 30 if "entry/1/" in path else 35
        return {"active_chip": None,
                "entry_history": {"points": points, "event_transfers_cost": 0}}

    sent = []
    monkeypatch.setattr(review.journal, "FILE", tmp_path / "log.json")
    monkeypatch.setattr(review, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(review, "fetch", fetch)
    monkeypatch.setattr(review, "send", sent.append)
    monkeypatch.setattr(review, "measure_venue", lambda *_: {"normal": 50.0, "venue": 48.5})
    return sent


def test_review_is_sent_once_and_shows_a_changed_result(world):
    review.main([])
    review.main([])
    assert len(world) == 1
    text = world[0]
    assert "Vos 30 – 35 Him: <b>perdido</b>" in text
    assert "Alineación y capitán: 40 (+10), el cruce era <b>ganado</b>" in text
    assert "Más P15 → P16: 40 (+10)" in text     # 44 minus a four-point hit
    assert "Acumulado en 1 fecha<" in text
    assert "en prueba: -1,5 puntos por fecha (1 medida" in text
