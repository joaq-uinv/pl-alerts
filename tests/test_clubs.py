import clubs

BASE = {
    "teams": [{"id": n, "name": name, "short_name": name[:3].upper()}
              for n, name in enumerate(("One", "Two & Co", "Three"), 1)],
    "elements": [{"id": 10, "web_name": "Ten", "team": 1}, {"id": 11, "web_name": "Eleven", "team": 1},
                 {"id": 20, "web_name": "Twenty", "team": 2}],
}


def match(i, gameweek, home, hs, as_, away, h=(), a=(), assists_h=(), finished=True):
    def entries(pairs):
        return [{"element": e, "value": v} for e, v in pairs]
    return {"id": i, "event": gameweek, "finished": finished, "team_h": home, "team_a": away,
            "team_h_score": hs, "team_a_score": as_,
            "stats": [{"identifier": "goals_scored", "h": entries(h), "a": entries(a)},
                      {"identifier": "assists", "h": entries(assists_h), "a": []}]}


FIXTURES = [
    match(1, 1, 1, 3, 0, 2, h=[(10, 2), (11, 1)], assists_h=[(11, 1)]),
    match(2, 2, 2, 2, 1, 1, h=[(20, 2)], a=[(10, 1)]),
    match(3, 3, 1, 9, 9, 3, h=[(10, 9)]),
    match(4, None, 1, None, None, 2, finished=False),
]


def live(fixture, minutes):
    return {"elements": [{"id": p, "explain": [{"fixture": fixture, "stats": [
        {"identifier": "minutes", "value": m}]}]} for p, m in minutes.items()]}


LIVES = {1: live(1, {10: 90, 11: 90, 20: 90}), 2: live(2, {10: 90, 11: 0, 20: 90}),
         3: live(3, {10: 90})}


def test_splits_goals_by_venue_up_to_the_gameweek():
    one = clubs.records(FIXTURES, 2)[1]
    assert (one[True].scored, one[True].conceded, one[True].average) == (3, 0, 3)
    assert (one[False].scored, one[False].conceded, one[False].average) == (1, 2, 0)


def test_player_goals_count_only_for_the_current_club():
    result = clubs.contributions(BASE, FIXTURES, LIVES, 2)
    assert (result[10][True].goals, result[10][False].goals, result[10][False].minutes) == (2, 1, 90)
    moved = {**BASE, "elements": [{"id": 10, "web_name": "Ten", "team": 3}]}
    assert 10 not in clubs.contributions(moved, FIXTURES, LIVES, 2)


def test_messages_cover_the_last_match_the_venues_and_the_main_players():
    scored, conceded = clubs.messages(BASE, FIXTURES, LIVES, 2)
    assert "goleadores" in scored and "goleados" in conceded
    first = scored.split("\n\n")[1]
    assert first.splitlines() == [
        "<b>1. One</b>: 4 goles (+1)",
        "Fecha 2: 1-2 contra Two &amp; Co, de visitante",
        "Local: 3 hechos, 0 recibidos en 1 partido",
        "Visitante: 1 hecho, 2 recibidos en 1 partido",
        "Rinde mejor de local: 3,0 pts de liga por partido contra 0,0",
        "• Ten: 3 G, 0 A (local 2, visitante 1), pocos minutos",
        "• Eleven: 1 G, 1 A (local 2, visitante 0), pocos minutos",
    ]
    assert "<b>1. Two &amp; Co</b>: 4 goles (+1)" in conceded


def test_a_club_without_a_match_in_the_gameweek():
    text = clubs.messages(BASE, FIXTURES, LIVES, 3)[0]
    assert "Fecha 3: no jugó" in text


def test_a_player_needs_minutes_at_both_venues_and_a_clear_gap():
    def verdict(home, away):
        return clubs.better({True: clubs.Output(*home), False: clubs.Output(*away)})
    assert verdict((6, 2, 720), (1, 0, 720)) == "mejor de local"
    assert verdict((1, 0, 720), (6, 2, 720)) == "mejor de visitante"
    assert verdict((3, 1, 720), (3, 0, 720)) == "parejo"
    assert verdict((6, 2, 720), (0, 0, 200)) == "pocos minutos"


def test_players_who_left_are_not_main_players():
    gone = [{**p, "status": "u" if p["id"] == 10 else "a"} for p in BASE["elements"]]
    text = clubs.messages({**BASE, "elements": gone}, FIXTURES, LIVES, 2)[0]
    assert "• Eleven" in text and "• Ten" not in text and "4 goles" in text


def test_one_club_shows_its_own_season():
    text = clubs.club_message(BASE, FIXTURES, LIVES, 2, 1)
    assert text.startswith("⚽ <b>One</b>, hasta la fecha 2")
    assert "Goles hechos: <b>4</b> (1.º equipo más goleador)" in text
    assert "Goles recibidos: <b>2</b> (2.º equipo menos goleado)" in text
    recent = text.split("<b>Últimos partidos</b>\n")[1].splitlines()
    assert recent[:2] == ["Fecha 2: 1-2 contra Two &amp; Co, de visitante",
                          "Fecha 1: 3-0 contra Two &amp; Co, de local"]
    assert "Fecha 3" not in text and "• Ten: 3 G, 0 A" in text


def test_a_club_that_has_not_played():
    text = clubs.club_message(BASE, FIXTURES, LIVES, 2, 3)
    assert "Todavía no jugó" in text and "Todavía nadie hizo goles" in text
