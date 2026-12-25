"""Drawing a lineup on a pitch, like the FPL app does."""
import io
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SHIRTS = "https://fantasy.premierleague.com/dist/img/shirts/standard/shirt_{}-220.png"
FONTS = Path(__file__).with_name("assets")

WIDTH, HEADER, ROW, BENCH, FOOT = 1080, 150, 252, 286, 56
CARD, SHIRT = 200, 128
INK, WHITE, PURPLE, GREY = "#1d1330", "#ffffff", "#37003c", "#e4e4e4"
GRASS, GRASS_DARK, LINE = "#1f9d57", "#1b9150", "#7fcfa2"
YELLOW, AMBER = "#ffe45c", "#ffb020"
FDR = {1: ("#2f6b2f", WHITE), 2: ("#5fe39a", INK), 3: (GREY, INK), 4: ("#f0325a", WHITE),
       5: ("#80072d", WHITE)}


@lru_cache(None)
def font(size, bold=False):
    name = "Bold" if bold else "SemiBold"
    return ImageFont.truetype(FONTS / f"BarlowSemiCondensed-{name}.ttf", size)


@lru_cache(None)
def shirt(code):
    """The club's shirt, or None if FPL does not serve it: a plain one is drawn instead."""
    request = urllib.request.Request(SHIRTS.format(code), headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            image = Image.open(io.BytesIO(r.read())).convert("RGBA")
    except (OSError, urllib.error.URLError):
        return None
    image.thumbnail((SHIRT, SHIRT), Image.LANCZOS)
    return image


def fit(draw, text, width, size, bold=False):
    """The largest font up to `size` in which the text fits."""
    while size > 16 and draw.textlength(text, font(size, bold)) > width:
        size -= 1
    return font(size, bold)


def _plate(draw, x, y, height, fill, text, ink, size, bold=False):
    draw.rectangle((x, y, x + CARD, y + height), fill=fill)
    draw.text((x + CARD / 2, y + height / 2), text, ink,
              fit(draw, text, CARD - 14, size, bold), anchor="mm")


def _card(image, draw, x, y, player, projection, clubs, badge, marked, detail):
    code = str(clubs[player["team"]]["code"]) + ("_1" if player["element_type"] == 1 else "")
    picture, middle = shirt(code), x + CARD // 2
    if picture:
        image.paste(picture, (middle - picture.width // 2, y), picture)
    else:
        draw.rounded_rectangle((middle - 38, y + 14, middle + 38, y + SHIRT - 6), 12, fill=GREY)
        draw.text((middle, y + 66), clubs[player["team"]]["short_name"], INK, font(30, True),
                  anchor="mm")
    if badge:
        draw.ellipse((x + 10, y + 4, x + 58, y + 52), fill=INK, outline=WHITE, width=3)
        draw.text((x + 34, y + 27), badge, WHITE, font(30, True), anchor="mm")
    if detail and projection.availability < 1:
        draw.rounded_rectangle((x + CARD - 66, y + 6, x + CARD - 4, y + 44), 8, fill=AMBER)
        draw.text((x + CARD - 35, y + 25), f"{round(100 * projection.availability)}%", INK,
                  font(26, True), anchor="mm")
    _plate(draw, x, y + SHIRT, 38, YELLOW if marked else WHITE, player["web_name"], INK, 29, True)
    if not detail:
        _plate(draw, x, y + SHIRT + 38, 34, PURPLE, clubs[player["team"]]["short_name"], WHITE, 25)
        return
    games = ", ".join(f"{clubs[c]['short_name']} ({'L' if home else 'V'})"
                      for c, home, _ in projection.fixtures) or "no juega"
    fill, ink = FDR[max((f for *_, f in projection.fixtures), default=3)]
    points = f"{projection.points:.1f}".replace(".", ",")
    _plate(draw, x, y + SHIRT + 38, 34, fill, f"{games} · {points}", ink, 25)


def _grass(draw, top, bottom):
    for i, y in enumerate(range(top, bottom, 126)):
        draw.rectangle((0, y, WIDTH, min(y + 126, bottom)), fill=GRASS if i % 2 else GRASS_DARK)
    draw.rectangle((24, top + 14, WIDTH - 24, bottom + 40), outline=LINE, width=4)
    draw.rectangle((WIDTH // 2 - 250, top + 14, WIDTH // 2 + 250, top + 190), outline=LINE, width=4)
    draw.rectangle((WIDTH // 2 - 110, top + 14, WIDTH // 2 + 110, top + 80), outline=LINE, width=4)
    draw.ellipse((WIDTH // 2 - 130, bottom - 130, WIDTH // 2 + 130, bottom + 130), outline=LINE,
                 width=4)


def draw_lineup(line, projections, bootstrap, title, subtitle, note="", marked=(), detail=True):
    """PNG bytes. `marked` players get a yellow name; without `detail` only clubs are shown."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t for t in bootstrap["teams"]}
    everyone = line.starters + line.bench
    with ThreadPoolExecutor(8) as pool:      # fills the cache
        list(pool.map(shirt, {str(clubs[players[p]["team"]]["code"])
                              + ("_1" if players[p]["element_type"] == 1 else "")
                              for p in everyone}))
    bench_top = HEADER + 4 * ROW + 20
    image = Image.new("RGB", (WIDTH, bench_top + BENCH + (FOOT if note else 0)), PURPLE)
    draw = ImageDraw.Draw(image)
    draw.text((36, 30), title, WHITE, fit(draw, title, WIDTH - 72, 56, True))
    draw.text((36, 98), subtitle, YELLOW, fit(draw, subtitle, WIDTH - 72, 34))
    _grass(draw, HEADER, bench_top)

    def card(x, y, p):
        badge = "C" if p == line.captain else "V" if p == line.vice else ""
        _card(image, draw, round(x), y, players[p], projections[p], clubs, badge, p in marked,
              detail)

    for n in range(1, 5):
        row = [p for p in line.starters if players[p]["element_type"] == n]
        gap = (WIDTH - len(row) * CARD) / (len(row) + 1)
        for i, p in enumerate(row):
            card(gap + i * (CARD + gap), HEADER + 26 + (n - 1) * ROW, p)

    draw.rectangle((0, bench_top, WIDTH, bench_top + BENCH), fill="#cfe9da")
    gap, subs = (WIDTH - 4 * CARD) / 5, 0
    for i, p in enumerate(line.bench):
        x = gap + i * (CARD + gap)
        keeper = players[p]["element_type"] == 1
        subs += not keeper
        draw.text((x + CARD / 2, bench_top + 28), "Arquero" if keeper else f"Suplente {subs}",
                  INK, font(28, True), anchor="mm")
        card(x, bench_top + 52, p)
    if note:
        draw.text((36, bench_top + BENCH + FOOT / 2), note, WHITE,
                  fit(draw, note, WIDTH - 72, 28), anchor="lm")
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()
