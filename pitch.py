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

WIDTH, BANNER, TOP, ROW = 1080, 96, 150, 246
CARD, BOX, SHIRT = 176, 156, 150
NAME, GAME = 34, 36
SURROUND, INK, WHITE, PLATE, PURPLE = "#26002b", "#37003c", "#ffffff", "#efefef", "#37003c"
GRASS, GRASS_DARK = "#00a551", "#009a4a"
YELLOW, AMBER = "#ffe45c", "#ffb020"
FDR = {1: "#2f6b2f", 2: "#00d873", 3: "#b9b9b9", 4: "#ff1751", 5: "#80072d"}
POSITIONS = {1: "ARQ", 2: "DEF", 3: "MED", 4: "DEL"}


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


def drawable(text):
    """The text without emoji and other characters the font would show as empty boxes."""
    face = font(24)
    missing = bytes(face.getmask("\uffff"))
    return " ".join("".join(c for c in text if bytes(face.getmask(c)) != missing).split())


def fit(draw, text, width, size, bold=False):
    """The largest font up to `size` in which the text fits."""
    while size > 16 and draw.textlength(text, font(size, bold)) > width:
        size -= 1
    return font(size, bold)


def _plate(draw, x, y, height, fill, text, bold):
    draw.rectangle((x, y, x + CARD - 1, y + height), fill=fill)
    draw.text((x + CARD / 2, y + height / 2), text, INK, fit(draw, text, CARD - 12, 28, bold),
              anchor="mm")


def strip(fixtures):
    """The colour of the hardest match, or None in a gameweek without one."""
    return FDR[max(f for *_, f in fixtures)] if fixtures else None


def _card(image, draw, x, y, player, projection, clubs, badge, marked, detail):
    club = clubs[player["team"]]
    picture, middle = shirt(shirt_code(player, clubs)), x + CARD // 2
    image.paste(Image.new("RGB", (CARD, BOX), "#0b2a1c"), (x, y), Image.new("L", (CARD, BOX), 90))
    if picture:
        # Cut at the bottom, where the name goes, as FPL does.
        cut = picture.crop((0, 0, picture.width, min(picture.height, BOX - 10)))
        image.paste(cut, (middle - cut.width // 2, y + 10), cut)
    else:
        draw.rounded_rectangle((middle - 42, y + 20, middle + 42, y + BOX), 12, fill=PLATE)
        draw.text((middle, y + 84), club["short_name"], INK, font(32, True), anchor="mm")
    if badge:
        draw.ellipse((x + 6, y + 8, x + 46, y + 48), fill=PURPLE, outline=WHITE, width=2)
        draw.text((x + 26, y + 28), badge, WHITE, font(27, True), anchor="mm")
    if detail and projection.availability < 1:
        draw.rounded_rectangle((x + CARD - 60, y + 8, x + CARD - 6, y + 40), 7, fill=AMBER)
        draw.text((x + CARD - 33, y + 24), f"{round(100 * projection.availability)}%", INK,
                  font(24, True), anchor="mm")
    y += BOX
    _plate(draw, x, y, NAME, YELLOW if marked else WHITE, player["web_name"], True)
    if not detail:
        _plate(draw, x, y + NAME, GAME, PLATE, club["short_name"], False)
        return
    games = ", ".join(f"{clubs[c]['short_name']} ({'L' if home else 'V'})"
                      for c, home, _ in projection.fixtures) or "no juega"
    points = f"{projection.points:.1f}".replace(".", ",")
    _plate(draw, x, y + NAME, GAME, PLATE, f"{games} · {points}", False)
    if color := strip(projection.fixtures):
        draw.rectangle((x, y + NAME + GAME, x + CARD - 1, y + NAME + GAME + 7), fill=color)


def _pitch(bottom):
    """The grass seen from behind the goal, wider at the front. Drawn large, then smoothed."""
    scale = 2
    size = (WIDTH * scale, bottom * scale)
    image = Image.new("RGB", size, SURROUND)
    draw = ImageDraw.Draw(image)
    top, near, far = BANNER, 460, 175       # `far` is the margin at the goal line

    def edge(y, inset=0):
        """Left border at a height; the sides open until `near` and then leave the picture."""
        return far * (near - y) / (near - top) + inset

    def points(*pairs):
        return [(x * scale, y * scale) for x, y in pairs]

    def line(*pairs, width=4):
        draw.line(points(*pairs), fill=WHITE, width=width * scale, joint="curve")

    band = 74
    for i, y in enumerate(range(top, bottom, band)):
        low = min(y + band, bottom)
        draw.polygon(points((edge(y), y), (WIDTH - edge(y), y),
                            (WIDTH - edge(low), low), (edge(low), low)),
                     fill=GRASS if i % 2 else GRASS_DARK)
    goal = top + 16
    line((edge(goal, 22), goal), (WIDTH - edge(goal, 22), goal))
    line((edge(goal, 22), goal), (edge(near + 60, 22), near + 60))
    line((WIDTH - edge(goal, 22), goal), (WIDTH - edge(near + 60, 22), near + 60))
    for half, spread, depth in ((225, 45, 92), (125, 22, 44)):
        line((WIDTH / 2 - half, goal), (WIDTH / 2 - half - spread, goal + depth),
             (WIDTH / 2 + half + spread, goal + depth), (WIDTH / 2 + half, goal))
    middle = TOP + 3 * ROW + 90
    line((0, middle), (WIDTH, middle))
    draw.ellipse([v * scale for v in (WIDTH / 2 - 200, middle - 105, WIDTH / 2 + 200,
                                      middle + 105)], outline=WHITE, width=4 * scale)
    draw.ellipse([v * scale for v in (WIDTH / 2 - 9, middle - 9, WIDTH / 2 + 9, middle + 9)],
                 fill=WHITE)
    return image.resize((WIDTH, bottom), Image.LANCZOS)


def _banner(image, draw, title, subtitle):
    title, subtitle = drawable(title), drawable(subtitle)
    left, right = Image.new("RGB", (1, 1), "#04e6ff"), Image.new("RGB", (1, 1), "#6a7bff")
    strip = Image.new("RGB", (2, 1))
    strip.paste(left, (0, 0))
    strip.paste(right, (1, 0))
    image.paste(strip.resize((WIDTH, BANNER), Image.BILINEAR), (0, 0))
    draw.text((WIDTH / 2, 32), title, INK, fit(draw, title, WIDTH - 60, 46, True), anchor="mm")
    draw.text((WIDTH / 2, 73), subtitle, INK, fit(draw, subtitle, WIDTH - 60, 32), anchor="mm")


def shirt_code(player, clubs):
    return str(clubs[player["team"]]["code"]) + ("_1" if player["element_type"] == 1 else "")


def draw_lineup(line, projections, bootstrap, title, subtitle, note="", marked=(), detail=True):
    """PNG bytes. `marked` players get a yellow name; without `detail` only clubs are shown."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t for t in bootstrap["teams"]}
    with ThreadPoolExecutor(8) as pool:      # fills the cache
        list(pool.map(shirt, {shirt_code(players[p], clubs) for p in line.starters + line.bench}))

    grass = TOP + 4 * ROW + 10
    bench_height = 360 if note else 316
    image = Image.new("RGB", (WIDTH, grass + bench_height), SURROUND)
    image.paste(_pitch(grass), (0, 0))
    draw = ImageDraw.Draw(image)
    _banner(image, draw, title, subtitle)

    def card(x, y, p):
        badge = "C" if p == line.captain else "V" if p == line.vice else ""
        _card(image, draw, round(x), y, players[p], projections[p], clubs, badge, p in marked,
              detail)

    for n in range(1, 5):
        row = [p for p in line.starters if players[p]["element_type"] == n]
        step = {1: 0, 2: 420, 3: 330, 4: 250, 5: 212}[len(row)]
        for i, p in enumerate(row):
            card(WIDTH / 2 + (i - (len(row) - 1) / 2) * step - CARD / 2, TOP + (n - 1) * ROW, p)

    # The bench panel fades from green into the surround.
    fade = Image.new("L", (1, 2))
    fade.putpixel((0, 0), 255)
    panel = Image.new("RGB", (WIDTH - 160, 290), "#6fd0a0")
    image.paste(panel, (80, grass), fade.resize(panel.size, Image.BILINEAR))
    subs = 0
    for i, p in enumerate(line.bench):
        x, kind = WIDTH / 2 + (i - 1.5) * 220 - CARD / 2, players[p]["element_type"]
        subs += kind != 1
        label = POSITIONS[1] if kind == 1 else f"{subs}. {POSITIONS[kind]}"
        draw.text((x + CARD / 2, grass + 26), label, INK, font(27, True), anchor="mm")
        card(x, grass + 48, p)
    if note:
        draw.text((WIDTH / 2, grass + bench_height - 28), note, WHITE,
                  fit(draw, note, WIDTH - 72, 27), anchor="mm")
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()
