import pytest

from names import Rejected, pick_club, search_player

BOOTSTRAP = {"teams": [{"id": n, "name": name, "short_name": short} for n, (name, short) in enumerate((
    ("Arsenal", "ARS"), ("Man City", "MCI"), ("Man Utd", "MUN"), ("Newcastle", "NEW"),
    ("Nott'm Forest", "NFO"), ("Spurs", "TOT")), 1)]}


@pytest.mark.parametrize("text, club", [
    ("Arsenal", 1), ("ars", 1), (" ÁRSENAL ", 1), ("man u", 3), ("Manchester United", 3),
    ("city", 2), ("new", 4), ("forest", 5), ("Nottingham", 5), ("tottenham", 6), ("spurs", 6),
    ("Newcastle United", 4), ("Tottenham Hotspur", 6),
    ("man united", 3), ("Man. Utd", 3), ("Manchester Utd", 3),
])
def test_finds_a_club_by_the_names_people_type(text, club):
    assert pick_club(text, BOOTSTRAP) == club


@pytest.mark.parametrize("text, answer", [
    ("man", "más de un equipo. Probá con: Man City, Man Utd\\."),
    ("united", "más de un equipo. Probá con: Man Utd, Newcastle\\."),
    ("new york", "no encontré ese equipo"),
    ("arsnal", "no encontré ese equipo. Probá con: Arsenal\\."),
    ("Boca", "no encontré ese equipo. Probá con: Arsenal, Man City, .*Spurs\\."),
])
def test_says_which_clubs_it_could_be(text, answer):
    with pytest.raises(Rejected, match=answer):
        pick_club(text, BOOTSTRAP)


def squad(*rows):
    return BOOTSTRAP | {"elements": [
        {"id": n, "first_name": first, "second_name": second, "web_name": web, "team": team, **other}
        for n, (first, second, web, team, other) in enumerate(rows, 1)]}


PLAYERS = squad(
    ("Bruno", "Borges Fernandes", "B.Fernandes", 3, {}), ("Bruno", "Guimarães", "Bruno G.", 4, {}),
    ("Cole", "Palmer", "Palmer", 1, {"minutes": 90}), ("Alex", "Palmer", "Palmer", 2, {"minutes": 900}),
    ("Martin", "Ødegaard", "Ødegaard", 1, {}), ("Dominic", "Calvert-Lewin", "Calvert-Lewin", 6, {}),
    ("Matt", "O'Riley", "O'Riley", 5, {}), ("Mateus", "Fernandes", "M.Fernandes", 5, {"status": "u"}),
    ("Gabriel", "Magalhães", "Gabriel", 1, {}), ("Gabriel", "Jesus", "G.Jesus", 1, {}))


@pytest.mark.parametrize("text, player", [
    ("Bruno Fernandes", 1), ("fernandes bruno", 1), ("b.fernandes", 1), ("bruno fern", 1),
    ("guimaraes", 2), ("Palmer (ARS)", 3), ("cole palmer", 3), ("odegaard", 5),
    ("calvert lewin", 6), ("oriley", 7), ("O’Riley", 7), ("gabriel", 9), ("jesus", 10),
    ("fernandes", 1), ("mateus fernandes", 8),
    ("Bruno Fernandes (MUN)", 1), ("bruno newcastle", 2), ("cole palmer ars", 3),
])
def test_finds_a_player_by_the_names_people_type(text, player):
    assert search_player(text, PLAYERS) == player


@pytest.mark.parametrize("text, answer", [
    ("Palmer", r"hay más de uno. Probá con: Palmer \(MCI\), Palmer \(ARS\)\."),
    ("bruno", "hay más de uno"),
    ("martin odegard", r"no encontré a ese jugador. Probá con: Ødegaard \(ARS\)\."),
    ("Maradona", r"no encontré a ese jugador\.$"),
    ("sun", r"no encontré a ese jugador\.$"),
    ("...", r"no encontré a ese jugador\.$"),
])
def test_says_which_players_it_could_be(text, answer):
    with pytest.raises(Rejected, match=answer):
        search_player(text, PLAYERS)


def test_a_short_name_does_not_hide_someone_who_plays_more():
    base = squad(("Mateus", "Fernandes", "Fernandes", 6, {"minutes": 900}),
                 ("Bruno", "Fernandes", "B.Fernandes", 3, {"minutes": 1500}),
                 ("Igor", "Julio", "Igor", 1, {"status": "u", "minutes": 0}),
                 ("Igor", "Thiago", "Thiago", 2, {"minutes": 1200}),
                 ("Leandro", "Silva", "Silva", 1, {"minutes": 800}),
                 ("Thiago", "Silva", "T.Silva", 1, {"minutes": 90}),
                 ("David", "Silva", "D.Silva", 2, {"status": "u", "minutes": 1500}),
                 ("João Pedro", "Junqueira", "João Pedro", 1, {"minutes": 600}),
                 ("João Pedro", "Loureiro", "Costinha", 2, {"minutes": 700}))
    with pytest.raises(Rejected, match=r"Fernandes \(TOT\), B.Fernandes \(MUN\)"):
        search_player("fernandes", base)
    assert search_player("Fernandes (TOT)", base) == 1
    with pytest.raises(Rejected, match=r"Igor \(ARS\), Thiago \(MCI\)"):    # the first one left
        search_player("igor", base)
    assert search_player("Silva Arsenal", base) == 5
    assert search_player("joão pedro", base) == 8       # two words are clear enough
    assert search_player("silva", base) == 5       # FPL's own name, and he plays more


def test_a_club_is_not_a_player():
    with pytest.raises(Rejected, match=r"no encontré a ese jugador\.$"):
        search_player("arsenal", PLAYERS)


def test_a_long_list_of_players_is_cut():
    many = squad(*(("John", f"Smith{n}", f"Smith{n}", 1, {}) for n in range(20)))
    with pytest.raises(Rejected, match=r"Smith7 \(ARS\) y 12 más\."):
        search_player("john", many)
