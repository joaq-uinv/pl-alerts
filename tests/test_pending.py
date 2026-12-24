import json

import pytest

import pending
from names import find_players

BOOTSTRAP = {
    "events": [{"id": 17, "is_next": True, "deadline_time": "D17"}],
    "teams": [{"id": n, "name": f"Club {n}", "short_name": f"C{n}"} for n in range(1, 21)],
    "elements": [
        *({"id": p, "web_name": f"P{p}", "team": p, "element_type": 1 if p < 3 else 2 if p < 8
           else 3 if p < 13 else 4} for p in range(1, 16)),
        {"id": 20, "web_name": "Ødegaard", "team": 16, "element_type": 3},
        {"id": 21, "web_name": "Silva", "team": 17, "element_type": 3},
        {"id": 22, "web_name": "Silva", "team": 18, "element_type": 4},
        {"id": 23, "web_name": "Muñoz", "team": 19, "element_type": 4},
    ],
}
SQUAD = set(range(1, 16))


@pytest.mark.parametrize("typed", ["odegaard", "Ødegaard", " ODEGAARD (c16) "])
def test_names_ignore_case_and_accents(typed):
    assert find_players(typed, BOOTSTRAP) == {20}


def test_pairs_by_position_whatever_the_order():
    assert pending.pair(["P8", "P13"], ["munoz", "odegaard"], SQUAD, BOOTSTRAP) == [
        [8, 20], [13, 23]]


@pytest.mark.parametrize("outs, ins, reason", [
    (["P8"], [], "misma cantidad"),
    (["odegaard"], ["munoz"], "no está en tu equipo"),
    (["P8"], ["P9"], "ya está en tu equipo"),
    (["P8"], ["Nobody"], "no encontré"),
    (["P8"], ["silva"], "Silva (C17), Silva (C18)"),
    (["P8"], ["munoz"], "misma posición"),
    (["P8", "P8"], ["odegaard", "silva (c17)"], "repetido"),
])
def test_rejects_with_a_clear_reason(outs, ins, reason):
    with pytest.raises(pending.Rejected) as e:
        pending.pair(outs, ins, SQUAD, BOOTSTRAP)
    assert reason in str(e.value)


def test_merge_collapses_chains_and_reversals():
    assert pending.merge([[1, 2], [2, 3]]) == [[1, 3]]
    assert pending.merge([[1, 2], [2, 1]]) == []


def test_records_accumulate_clear_and_expire(monkeypatch, tmp_path):
    (tmp_path / "config.json").write_text('{"manager_id": 1}')
    monkeypatch.setattr(pending, "ROOT", tmp_path)
    monkeypatch.setattr(pending, "FILE", tmp_path / "pending.json")
    picks = {"active_chip": None, "picks": [{"element": p} for p in SQUAD]}
    monkeypatch.setattr(pending, "fetch", lambda p: BOOTSTRAP if "bootstrap" in p else picks)
    pending.main(["--out", "P8", "--in", "odegaard"])
    pending.main(["--out", "odegaard", "--in", "silva (c17)", "--chip", "Triple Captain"])
    assert pending.load("D17") == {"deadline": "D17", "moves": [[8, 21]], "chip": "3xc"}
    assert pending.load("D18")["moves"] == []
    pending.main(["--clear"])
    assert json.loads(pending.FILE.read_text())["moves"] == []
