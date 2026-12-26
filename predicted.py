"""What the Premier League's own predicted line-ups article says about some players.

The site publishes it in Spanish a day or two before each gameweek, with one paragraph per club.
It is an opinion about who may play or rest, so the projections do not use it.
"""
import http.client
import re
import urllib.request
from dataclasses import dataclass
from html import unescape

from names import normalize

SITE = "https://www.premierleague.com"
LANGUAGE = "es"
SITEMAP_PAGES = (1, 2)       # newest first, about ten days each
SENTENCES = 3                # per player
UNREADABLE = (OSError, ValueError, http.client.HTTPException)
CLUB_NAMES = {"Nott'm Forest": "Nottingham Forest", "Man Utd": "Manchester United",
              "Man City": "Manchester City", "Spurs": "Tottenham"}


@dataclass
class Article:
    url: str
    clubs: dict         # {club id: its paragraph}


def read(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=15) as r:
        return r.read().decode()


def find(gameweek):
    """The address of the gameweek's article, or None if it is not out yet."""
    for page in SITEMAP_PAGES:
        found = re.findall(rf"/news/(\d+)/(predicted-line-?ups-[a-z0-9-]*matchweek-{gameweek})<",
                           read(f"{SITE}/en/sitemap/news-{page}.xml"))
        if found:
            number, name = max(found, key=lambda x: int(x[0]))
            return f"{SITE}/{LANGUAGE}/news/{number}/{name}"
    return None


def paragraphs(page, bootstrap):
    """{club id: text} from the paragraphs that start with a club's name in bold."""
    clubs = {}
    for t in bootstrap["teams"]:
        for name in (t["name"], CLUB_NAMES.get(t["name"], t["name"])):
            clubs[normalize(name)] = t["id"]
    result = {}
    bold_first = r"<p[^>]*>\s*<strong>([^<]*?):?\s*</strong>(.*?)</p>"
    for label, body in re.findall(bold_first, page, re.S):
        wanted = normalize(label)
        club = clubs.get(wanted) or next(      # "Hull" is "Hull City" in FPL
            (c for name, c in clubs.items() if name.startswith(wanted + " ")), None)
        if club:
            result[club] = " ".join(unescape(re.sub(r"<[^>]+>", "", body)).split())
    return result


def article(bootstrap, gameweek):
    """The gameweek's Article, or None before it is out in Spanish. Raises one of UNREADABLE."""
    url = find(gameweek)
    if not url:
        return None
    clubs = paragraphs(read(url), bootstrap)
    if not clubs:
        raise ValueError(f"No clubs found in {url}")
    if not any(" que " in text for text in clubs.values()):
        return None     # the site serves the English text until the translation is ready
    return Article(url, clubs)


def words(text):
    """[(normalized word, starts with a capital)], with punctuation as words of its own."""
    text = text.replace("’", "'")
    return [(normalize(w), w[0].isupper())
            for w in re.findall(r"[^\W_]+(?:['-][^\W_]+)*|[^\w\s]", text)]


def known_as(player):
    """The ways a text may name a player, each as a tuple of normalized words."""
    first, last = player["first_name"], player["second_name"].split()[-1:]
    names = {re.sub(r"^\w{1,2}\.", "", player["web_name"]), player.get("known_name") or "",
             f"{first} {player['second_name']}", *last}
    names |= {f"{first.split()[0]} {n}" for n in last if first}
    return {tuple(w for w, _ in words(n)) for n in names if len(n) > 2}


def named(sentence, names, own):
    """Whether the sentence names the player. `own` are all the words in their full name.

    One word alone is not enough next to a stranger's: "Enzo Maresca" is not Enzo Fernández.
    A short form of the first name is not a stranger: "Ben White" is Benjamin White.
    """
    text = words(sentence)

    def stranger(i):
        return 0 <= i < len(text) and text[i][1] and text[i][0] not in own

    def short_form(i):
        return text[i][0][:2] == own[0][:2]

    def alone(i):
        return (text[i][1] and not stranger(i + 1)
                and not (i > 1 and stranger(i - 1) and not short_form(i - 1)))

    return any(tuple(w for w, _ in text[i:i + len(name)]) == name and (len(name) > 1 or alone(i))
               for name in names for i in range(len(text) - len(name) + 1))


def mentions(found, bootstrap, wanted):
    """{player id: the sentences about them} for the `wanted` players the article names."""
    result = {}
    for p in bootstrap["elements"]:
        if p["id"] not in wanted or p["team"] not in found.clubs:
            continue
        teammates = [q for q in bootstrap["elements"]
                     if q["team"] == p["team"] and q["id"] != p["id"] and q.get("status") != "u"]
        names = known_as(p) - {n for q in teammates for n in known_as(q)}
        if not names:
            continue
        own = [w for n in ("first_name", "second_name", "known_name")
               for w, _ in words(p.get(n) or "")]
        sentences = re.split(r"(?<=[.!?])\s+", found.clubs[p["team"]])
        about = [s for s in sentences if named(s, names, own)]
        if about:
            result[p["id"]] = " ".join(about[:SENTENCES])
    return result
