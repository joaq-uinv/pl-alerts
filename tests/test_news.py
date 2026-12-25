import json
import urllib.error

import pytest

import captures
import news
import pending

DEADLINE = "2099-12-26T11:00:00Z"
EVENT = {"id": 17, "is_next": True, "deadline_time": DEADLINE}


def player(p, **other):
    return {"id": p, "web_name": f"P{p}", "team": 1, "status": "a", "news": "",
            "chance_of_playing_next_round": None, "scout_news_link": None, "scout_risks": []} | other


@pytest.fixture
def world(monkeypatch, tmp_path):
    """The user owns 1-15 and the rival 11-25."""
    data = {p: player(p) for p in range(1, 31)}
    picks = {5: range(1, 16), 9: range(11, 26)}

    def fetch(path):
        if "bootstrap" in path:
            return {"events": [EVENT], "elements": list(data.values()),
                    "teams": [{"id": 1, "short_name": "ONE"}]}
        if "h2h" in path:
            return {"results": [{"entry_1_entry": 5, "entry_1_name": "Me",
                                 "entry_2_entry": 9, "entry_2_name": "Him & Co"}]}
        manager = int(path.split("/")[1])
        return {"active_chip": None, "picks": [{"element": p} for p in picks[manager]]}

    config = tmp_path / "config.json"
    config.write_text(json.dumps({"manager_id": 5, "league_id": 1}))
    sent = []
    monkeypatch.setattr(news, "CONFIG", config)
    monkeypatch.setattr(news, "STATE", tmp_path / "news.json")
    monkeypatch.setattr(pending, "FILE", tmp_path / "pending.json")
    monkeypatch.setattr(captures, "FILE", tmp_path / "captures.json")
    monkeypatch.setattr(news, "fetch", fetch)
    monkeypatch.setattr(news, "send", sent.append)

    def hour(**changes):
        """One scheduled run after these players change; returns what was sent."""
        for name, change in changes.items():
            data[int(name[1:])] |= change
        sent.clear()
        news.main([])
        return "\n".join(sent)
    return hour


HURT = {"status": "d", "news": "Hamstring injury - 75% chance of playing",
        "chance_of_playing_next_round": 75, "scout_news_link": "https://club.example/a?b=1&c=2"}


@pytest.mark.parametrize("english, spanish", [
    ("Hamstring injury - 75% chance of playing",
     "Lesión en los isquiotibiales, 75% de chances de jugar"),
    ("Knee injury - Unknown return date", "Lesión de rodilla, sin fecha de regreso"),
    ("Concussion - Expected back 29 Dec", "Conmoción cerebral, vuelve cerca del 29/12"),
    ("Suspended until 2 Jan", "Suspendido hasta el 02/01"),
    ("Has joined Stoke City permanently", "Se fue a Stoke City"),
    ("has joined  Real Salt Lake on loan for the rest of the seaon.",
     "Se fue a préstamo a Real Salt Lake"),
    ("Something - Entirely new", "Something - Entirely new"),
])
def test_translates_what_it_knows_and_keeps_the_rest(english, spanish):
    assert news.translate(english) == spanish


def test_the_first_run_only_takes_note(world):
    assert world(p3=HURT) == ""


def test_tells_once_when_a_player_gets_hurt(world):
    world()
    text = world(p3=HURT)
    assert "P3" in text and "75% de chances de jugar" in text and "Tu equipo" in text
    assert 'href="https://club.example/a?b=1&amp;c=2"' in text and "Him" not in text
    assert world() == ""


def test_tells_about_the_rival_and_ignores_everyone_else(world):
    world()
    text = world(p20=HURT, p30=HURT)
    assert "Him &amp; Co" in text and "P20" in text and "P30" not in text and "Tu equipo" not in text


def test_tells_when_a_player_recovers(world):
    world(p3=HURT)
    text = world(p3={"status": "a", "news": "", "chance_of_playing_next_round": 100})
    assert "P3" in text and "disponible" in text
    assert "club.example" not in text


def test_one_yellow_from_a_ban_is_news_but_serving_it_is_not(world):
    risk = [{"property": "suspension_risk", "notes": "", "gameweek": None, "url": None}]
    world()
    assert "con la próxima amarilla queda suspendido" in world(p3={"scout_risks": risk})
    assert world(p3={"scout_risks": []}) == ""


def test_a_player_just_bought_is_not_news(world):
    world(p30=HURT)
    pending.save({"deadline": DEADLINE, "moves": [[3, 30]], "chip": None})
    assert world() == ""


def test_summary_covers_both_squads(world):
    world(p3=HURT, p20=HURT)
    text, _ = news.summary(news.fetch("bootstrap"), EVENT, {"manager_id": 5, "league_id": 1})
    assert "P3" in text and "P20" in text and "P4" not in text
    assert "Pronóstico de titulares" in text


def test_waits_while_the_new_gameweek_has_no_picks(world, monkeypatch):
    fetch = news.fetch

    def missing(path):
        if "picks" in path:
            raise urllib.error.HTTPError(path, 404, "Not found", None, None)
        return fetch(path)
    monkeypatch.setattr(news, "fetch", missing)
    assert world() == ""


def test_a_loanee_facing_their_club_cannot_play(world):
    world()
    loan = [{"property": "loan_ineligible", "notes": "", "gameweek": 17, "url": None}]
    assert "🔴 <b>P3</b>" in world(p3={"scout_risks": loan})


def test_summary_shows_a_recovery_not_told_yet(world):
    world(p3=HURT)
    bootstrap = news.fetch("bootstrap")
    bootstrap["elements"][2] |= {"status": "a", "news": "", "chance_of_playing_next_round": 100}
    text, _ = news.summary(bootstrap, EVENT, {"manager_id": 5, "league_id": 1})
    assert "🟢 <b>P3</b> (ONE): disponible" in text


def test_a_player_back_in_the_squad_is_still_followed(world):
    world()
    pending.save({"deadline": DEADLINE, "moves": [[3, 30]], "chip": None})
    world()
    pending.save({"deadline": DEADLINE, "moves": [], "chip": None})
    assert "P3" in world(p3=HURT)
    news.remember({}, "another deadline")
    assert news.told() == {}
