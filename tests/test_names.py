import pytest

from names import Rejected, pick_club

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
