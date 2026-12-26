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
    """The gameweek's Article, or None before it is published. Raises one of UNREADABLE."""
    url = find(gameweek)
    if not url:
        return None
    clubs = paragraphs(read(url), bootstrap)
    if not clubs:
        raise ValueError(f"No clubs found in {url}")
    return Article(url, clubs)


def known_as(player):
    """The ways a text may name a player, normalized."""
    last = player["second_name"].split()[-1:]
    names = {re.sub(r"^\w{1,2}\.", "", player["web_name"]), player.get("known_name") or "", *last,
             f"{player['first_name']} {player['second_name']}"}
    names |= {f"{player['first_name'].split()[0]} {n}" for n in last if player["first_name"]}
    return {normalize(n) for n in names if len(n) > 2}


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
        pattern = re.compile(rf"(?<!\w)({'|'.join(map(re.escape, names))})(?!\w)")
        sentences = re.split(r"(?<=[.!?])\s+", found.clubs[p["team"]])
        about = [s for s in sentences if pattern.search(normalize(s))]
        if about:
            result[p["id"]] = " ".join(about[:SENTENCES])
    return result
