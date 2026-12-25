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


def test_reads_several_transfers_and_a_chip():
    assert pending.parse("odegaard por P8, Muñoz POR p13\nTriple Captain", SQUAD, BOOTSTRAP) == (
        [[8, 20], [13, 23]], "3xc")


def test_a_player_just_bought_can_be_sold():
    moves, _ = pending.parse("odegaard por P8, silva (c17) por odegaard", SQUAD, BOOTSTRAP)
    assert pending.merge(moves) == [[8, 21]]


@pytest.mark.parametrize("text, reason", [
    ("", "Contame"),
    ("P8", "No entendí"),
    ("munoz por odegaard", "no está en tu equipo"),
    ("P9 por P8", "ya está en tu equipo"),
    ("Nobody por P8", "no encontré"),
    ("silva por P8", "Silva (C17), Silva (C18)"),
    ("munoz por P8", "misma posición"),
    ("odegaard por P8, silva (c17) por P8", "no está en tu equipo"),
])
def test_rejects_with_a_clear_reason(text, reason):
    with pytest.raises(pending.Rejected) as e:
        pending.parse(text, SQUAD, BOOTSTRAP)
    assert reason in str(e.value)


def test_merge_collapses_chains_and_reversals():
    assert pending.merge([[1, 2], [2, 3]]) == [[1, 3]]
    assert pending.merge([[1, 2], [2, 1]]) == []


def test_records_expire_with_the_deadline(monkeypatch, tmp_path):
    monkeypatch.setattr(pending, "FILE", tmp_path / "pending.json")
    pending.save({"deadline": "D17", "moves": [[8, 21]], "chip": "3xc"})
    assert pending.load("D17")["moves"] == [[8, 21]]
    assert pending.load("D18") == {"deadline": "D18", "moves": [], "chip": None}
