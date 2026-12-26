import pytest

import predicted

BOOTSTRAP = {
    "teams": [{"id": 1, "name": "Man City"}, {"id": 2, "name": "Nott'm Forest"},
              {"id": 3, "name": "Hull City"}],
    "elements": [
        {"id": 1, "web_name": "Haaland", "first_name": "Erling", "second_name": "Haaland", "team": 1},
        {"id": 2, "web_name": "Nunes", "first_name": "Matheus", "second_name": "Nunes", "team": 1},
        {"id": 3, "web_name": "M.Silva", "first_name": "Mario", "second_name": "Silva", "team": 2},
        {"id": 4, "web_name": "J.Silva", "first_name": "João", "second_name": "Silva", "team": 2},
        {"id": 5, "web_name": "Ødegård", "first_name": "Ola", "second_name": "Ødegård", "team": 3},
    ],
}
PAGE = """<p>Intro con Haaland.</p>
<p data-pm-slice="1 1 []"><strong>Man City: </strong>Habrá cambios. Podría descansar
<a href="#">Erling Haaland</a> &amp; otro. Vuelve <em>Matheus Nunes</em>.</p>
<p><strong>Ver:</strong> <a href="x">Haaland descansa</a></p>
<p><strong>Nottingham Forest:</strong> João Silva es duda. Silva no viajó.</p>
<p><strong>Hull:</strong> Odegard sale. Odegardson entra, aunque dicen que no.</p>"""


@pytest.fixture
def site(monkeypatch):
    pages = {"news-1.xml": "<loc>https://x/en/news/9/predicted-line-ups-for-pl-teams-matchweek-17</loc>"
                           "<loc>https://x/en/news/7/predicted-line-ups-for-pl-teams-in-matchweek-1</loc>",
             "news-2.xml": "", "matchweek-17": PAGE, "matchweek-1": "<p>otra cosa</p>"}
    monkeypatch.setattr(predicted, "read",
                        lambda url: next(t for end, t in pages.items() if url.endswith(end)))


def test_finds_the_article_of_the_gameweek_in_spanish(site):
    found = predicted.article(BOOTSTRAP, 17)
    assert found.url.startswith("https://www.premierleague.com/es/news/9/")
    assert set(found.clubs) == {1, 2, 3}
    assert predicted.article(BOOTSTRAP, 18) is None


def test_an_article_it_cannot_understand_is_an_error(site):
    with pytest.raises(predicted.UNREADABLE):
        predicted.article(BOOTSTRAP, 1)


def test_takes_only_the_sentences_about_each_player(site):
    said = predicted.mentions(predicted.article(BOOTSTRAP, 17), BOOTSTRAP, {1, 3, 4, 5})
    assert said == {1: "Podría descansar Erling Haaland & otro.", 4: "João Silva es duda.",
                    5: "Odegard sale."}


@pytest.mark.parametrize("web, first, second, sentence, about", [
    # Real sentences that name somebody else.
    ("Enzo", "Enzo", "Fernández", "Sin duda, Enzo Maresca realizará rotaciones.", False),
    ("Raya", "David", "Raya Martín", "Martin Zubimendi debería integrar la convocatoria.", False),
    ("Bradley", "Conor", "Bradley", "Bradley Barcola también volverá.", False),
    ("James", "Daniel", "James", "Es duda, igual que James Justin, por molestias.", False),
    ("Haaland", "Erling", "Haaland", "Vuelve Alfie Haaland.", False),
    # The same players, really named.
    ("Enzo", "Enzo", "Fernández", "Puede volver Enzo.", True),
    ("Enzo", "Enzo", "Fernández", "Enzo Fernandez descansa.", True),
    ("James", "Daniel", "James", "Si James no llega, entra otro.", True),
    ("N.Jackson", "Nicolas", "Jackson", "Podría salir Nicolas Jackson.", True),
    ("Haaland", "Erling", "Haaland", "A menos que \"Haaland\" descanse.", True),
    # Nicknames, a common word and a curly apostrophe.
    ("White", "Benjamin", "White", "Se espera que Ben White sea titular.", True),
    ("Robertson", "Andrew", "Robertson", "Udogie podría sustituir a Andy Robertson.", True),
    ("Rúben", "Rúben", "Santos Dias", "Lleva tres días entrenando.", False),
    ("O'Reilly", "Nico", "O'Reilly", "Descansan Gvardiol o Nico O’Reilly.", True),
])
def test_does_not_confuse_people_who_share_a_name(web, first, second, sentence, about):
    bootstrap = {"elements": [{"id": 1, "web_name": web, "first_name": first,
                               "second_name": second, "team": 1}]}
    article = predicted.Article("", {1: sentence})
    assert predicted.mentions(article, bootstrap, {1}) == ({1: sentence} if about else {})


def test_waits_for_the_translation(site, monkeypatch):
    english = "<p><strong>Hull:</strong> Odegard is out, so the rest of the team stays.</p>"
    real = predicted.read
    monkeypatch.setattr(predicted, "read", lambda url: english if "/es/" in url else real(url))
    assert predicted.article(BOOTSTRAP, 17) is None
