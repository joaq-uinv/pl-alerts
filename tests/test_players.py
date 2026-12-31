import players

BASE = {"teams": [{"id": 1, "name": "One"}, {"id": 2, "name": "Two & Co"}]}
TEN = {"id": 10, "web_name": "Ten", "team": 1}


def match(gameweek, home, goals=0, assists=0, minutes=90):
    return {"round": gameweek, "was_home": home, "opponent_team": 2, "goals_scored": goals,
            "assists": assists, "minutes": minutes, "kickoff_time": f"2026-08-{gameweek:02}T14:00:00Z"}


def test_splits_goals_and_assists_by_venue():
    history = [match(n, n % 2 == 1, goals=n % 2, assists=int(n == 1)) for n in range(1, 9)]
    text = players.message(TEN, BASE, [*history, match(9, True, goals=5)], 8)   # 9 is not over
    title, venues, recent, _ = text.split("\n\n")
    assert title.splitlines() == ["⚽ <b>Ten</b> (One), hasta la fecha 8",
                                  "<b>5 G+A</b>: 4 goles y 1 asistencia"]
    assert venues.splitlines()[1:] == ["Local: 4 G, 1 A en 4 partidos (1,25 cada 90 min)",
                                       "Visitante: 0 G, 0 A en 4 partidos (0,00 cada 90 min)",
                                       "Rinde mejor de local"]
    assert len(recent.splitlines()) == 6
    assert recent.splitlines()[1] == "Fecha 8: 0 G, 0 A contra Two &amp; Co, de visitante"


def test_matches_on_the_bench_do_not_count():
    text = players.message(TEN, BASE, [match(1, True, goals=1), match(2, False, minutes=0)], 2)
    assert "<b>1 G+A</b>: 1 gol y 0 asistencias" in text and "en 1 partido (" in text
    assert "Visitante: todavía no jugó" in text and "Fecha 2:" not in text
    assert "pocos minutos para comparar" in text


def test_no_verdict_without_goals_or_assists():
    text = players.message(TEN, BASE, [match(n, n % 2 == 1) for n in range(1, 9)], 8)
    assert "0 G+A" in text and "Rinde" not in text


def test_a_player_who_has_not_played():
    assert "No jugó ningún partido" in players.message(TEN, BASE, [match(1, True, minutes=0)], 1)
