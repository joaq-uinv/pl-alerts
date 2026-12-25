"""Lineup, transfer and chip advice for the next H2H match, sent by Telegram before each deadline.

Usage: python advisor.py [--preview] [--force]
Notices go out about 48 h and 24 h before the deadline, plus a last one about
3 h before it, only if something important changed.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import captures as cp
import chips as ch
import journal
import lineup as lu
import market as mk
import pending as pd
import planner
import venue
from alerts import season_name
from clients import GameUpdating, fetch, send, send_album, send_photo
from names import find_clubs, find_players
from projections import project

ROOT = Path(__file__).parent
CONFIG = ROOT / "config.json"
PREFERENCES = ROOT / "preferences.json"
STATE = ROOT / "advisor_state.json"

# Hours before the deadline. The last one is 4 so that an hourly job lands at 3 to 4.
SLOTS = (48, 24, 4)
FINAL_SLOT = 4
PLAYABLE = 0.5
DAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
CHIP_NAMES = {"3xc": "Triple Captain", "wildcard": "Wildcard", "bboost": "Bench Boost",
              "freehit": "Free Hit"}
LINES = ((1, "ARQ"), (2, "DEF"), (3, "MED"), (4, "DEL"))


@dataclass
class Advice:
    gameweek: int
    deadline: datetime
    mine: lu.Lineup
    my_last: lu.Lineup
    rival_name: str | None
    rival_last: lu.Lineup | None       # what the rival really played last gameweek
    rival_estimate: lu.Lineup | None
    odds: lu.Odds | None
    plan: planner.Plan | None = None
    plan_lineup: lu.Lineup | None = None      # best lineup once the transfers are made
    plan_odds: lu.Odds | None = None
    horizon_gain: float = 0.0
    free: int = 1
    market: planner.Market | None = None
    outlook: dict = field(default_factory=dict)   # player -> points over the horizon
    chips: list = field(default_factory=list)
    unknown: list = field(default_factory=list)   # preferences that match nobody
    pending: list = field(default_factory=list)   # transfers the user already made
    pending_hits: int = 0
    active_chip: str | None = None                # chip the user already activated
    weeks: list = field(default_factory=list)
    splits: dict = field(default_factory=dict)    # player -> {is_home: venue.Split}
    rival_seen: str | None = None                 # when the rival's lineup was captured
    saved: lu.Lineup | None = None                # the user's own lineup, from a capture
    saved_odds: lu.Odds | None = None


def due_slot(hours_left, last_sent):
    """The notice to send now, or None. `last_sent` is the slot already covered."""
    if hours_left <= 0:
        return None
    current = min((s for s in SLOTS if hours_left <= s), default=None)
    if current is None or (last_sent is not None and last_sent <= current):
        return None
    return current


def find_rival(matches, manager_id):
    for m in matches:
        sides = [(m["entry_1_entry"], m["entry_1_name"]), (m["entry_2_entry"], m["entry_2_name"])]
        if manager_id in (sides[0][0], sides[1][0]):
            other = sides[1] if sides[0][0] == manager_id else sides[0]
            return other if other[0] else None
    return None


def next_event(bootstrap):
    return next((e for e in bootstrap["events"] if e["is_next"]), None)


def deadline_of(event):
    return datetime.fromisoformat(event["deadline_time"].replace("Z", "+00:00"))


def later_availability(player, projection):
    """After the next gameweek, doubts and suspensions are assumed to clear up."""
    return 0.0 if projection.availability == 0 and player["status"] != "s" else 1.0


def who_can_play(players, projections, later=None):
    """{player: bool} next gameweek, or in the later one whose projections are given."""
    if later is None:
        return {p: x.availability >= PLAYABLE and not x.banned for p, x in projections.items()}
    return {p: later_availability(players[p], x) > 0 and not later[p].banned
            for p, x in projections.items()}


def read_preferences(preferences, bootstrap):
    """Player ids for each preference, plus the entries that match nobody.

    Players are written as "Name" or "Name (CLUB)"; clubs by short or full name.
    """
    unknown = []

    def players(key):
        found = set()
        for entry in preferences.get(key, []):
            ids = find_players(entry, bootstrap)
            if not ids:
                unknown.append(entry)
            found |= ids
        return found

    avoided = set()
    for entry in preferences.get("avoid_clubs", []):
        ids = find_clubs(entry, bootstrap)
        if not ids:
            unknown.append(entry)
        avoided |= ids
    never_buy = players("never_buy") | {p["id"] for p in bootstrap["elements"]
                                        if p["team"] in avoided}
    return players("never_sell"), never_buy, unknown


def advise(bootstrap, event, config, preferences, pending, captures=None):
    captures = captures or {}
    gameweek, me = event["id"], config["manager_id"]
    if gameweek == 1:
        raise SystemExit("No squads are public before gameweek 1.")
    players = {p["id"]: p for p in bootstrap["elements"]}
    position = {p: x["element_type"] for p, x in players.items()}
    ahead = range(gameweek, min(gameweek + ch.HORIZON, bootstrap["events"][-1]["id"] + 1))

    with ThreadPoolExecutor(6) as pool:
        fixtures = pool.submit(fetch, "fixtures/")
        history = pool.submit(fetch, f"entry/{me}/history/")
        transfers = pool.submit(fetch, f"entry/{me}/transfers/")
        past = range(1, gameweek)
        lives = dict(zip(past, pool.map(lambda n: fetch(f"event/{n}/live/"), past)))
        league = config["league_id"]
        matches = pool.map(lambda n: fetch(
            f"leagues-h2h-matches/league/{league}/?event={n}&entry={me}")["results"], ahead)
        rivals = {n: find_rival(m, me) for n, m in zip(ahead, matches)}
    fixtures, history, transfers = fixtures.result(), history.result(), transfers.result()

    projections = project(bootstrap, fixtures, lives, gameweek)
    points = {gameweek: {p: x.points for p, x in projections.items()}}
    can_play = {gameweek: who_can_play(players, projections)}
    for n in ahead[1:]:
        later = project(bootstrap, fixtures, lives, n, False)
        points[n] = {p: x.points * later_availability(players[p], projections[p])
                     for p, x in later.items()}
        can_play[n] = who_can_play(players, projections, later)

    cache = {}

    def picks(manager, n):
        if (manager, n) not in cache:
            cache[manager, n] = fetch(f"entry/{manager}/event/{n}/picks/")
        return cache[manager, n]

    def kept(manager):
        return lu.from_picks(lu.permanent_picks(lambda n: picks(manager, n), gameweek))

    weeks = []
    for n in ahead:
        rival = rivals[n]
        weeks.append(planner.Week(
            n, points[n],
            lu.estimate_rival(kept(rival[0]), position, points[n], can_play[n]) if rival else None,
            rival[1] if rival else None))
    if rivals[gameweek] and "rival" in captures:
        weeks[0].rival = cp.lineup(captures["rival"])

    my_last, now = kept(me), points[gameweek]
    owned = my_last.starters + my_last.bench
    made, active = [tuple(m) for m in pending["moves"]], pending["chip"]
    squad = planner.apply(owned, made)
    used = {c["event"]: c["name"] for c in history["chips"]}
    free = mk.free_transfers(history["current"], used)
    spent_hits = 0 if active == "wildcard" else max(0, len(made) - free)
    free = planner.MAX_TRANSFERS if active == "wildcard" else max(0, free - len(made))
    captain = 3 if active == "3xc" else 2
    estimate, rival = weeks[0].rival, rivals[gameweek]
    mine = lu.best_lineup(squad, position, now, estimate)
    advice = Advice(
        gameweek, deadline_of(event), mine, my_last, rival[1] if rival else None,
        lu.from_picks(picks(rival[0], gameweek - 1)["picks"]) if rival else None,
        estimate, lu.match_odds(mine, estimate, now, mk.HIT_COST * spent_hits, captain)
        if rival else None)
    advice.pending, advice.pending_hits, advice.active_chip = made, spent_hits, active
    advice.weeks, advice.splits = weeks, venue.splits(bootstrap, fixtures, lives, gameweek)
    if rival and "rival" in captures:
        advice.rival_seen = captures["rival"]["at"]
    if "mine" in captures:
        saved = cp.lineup(captures["mine"])
        if set(saved.starters + saved.bench) == set(squad):     # else it is out of date
            advice.saved = saved
            if rival:
                advice.saved_odds = lu.match_odds(saved, estimate, now,
                                                  mk.HIT_COST * spent_hits, captain)

    never_sell, never_buy, advice.unknown = read_preferences(preferences, bootstrap)
    price = {p: x["now_cost"] for p, x in players.items()}
    paid = mk.purchase_prices(owned, players, transfers, used)
    selling = {p: mk.selling_price(paid[p], price[p]) for p in owned}
    bank = picks(me, gameweek - 1)["entry_history"]["bank"]
    bank += sum(selling[out] - price[into] for out, into in made)
    selling |= {into: price[into] for _, into in made}
    advice.market = market = planner.Market(
        position, {p: x["team"] for p, x in players.items()}, price,
        selling, bank,
        {p for p, x in projections.items() if x.availability >= PLAYABLE
         and x.minutes >= planner.MIN_MINUTES and p not in never_buy},
        set(squad) - never_sell)
    advice.free = free
    advice.outlook = {p: sum(w.points[p] for w in weeks) for p in players}
    advice.plan, nothing = planner.best_transfers(squad, weeks, market, free, spent_hits)
    advice.horizon_gain = advice.plan.points - nothing.points
    if advice.plan.moves:
        advice.plan_lineup = lu.best_lineup(planner.apply(squad, advice.plan.moves), position,
                                            now, estimate)
        if rival:
            advice.plan_odds = lu.match_odds(advice.plan_lineup, estimate, now,
                                             mk.HIT_COST * advice.plan.hits, captain)

    left = ch.chips_left(bootstrap["chips"], history["chips"], gameweek)
    left.pop(active, None)
    if "3xc" in left:
        triple = ch.advise_triple_captain(squad, weeks[1:] if active else weeks, position,
                                          left["3xc"])
        advice.chips += [triple] if triple else []
    if "wildcard" in left:
        taken = gameweek if active else advice.chips[0].play_in if advice.chips else None
        advice.chips.append(ch.advise_wildcard(squad, weeks, market, advice.plan,
                                               left["wildcard"], taken))
    return advice, projections


def snapshot(advice, projections):
    """What must change for the last notice to be worth sending."""
    watched = set(advice.mine.starters + advice.mine.bench)
    if advice.rival_estimate:
        watched |= set(advice.rival_estimate.starters)
    moves = advice.plan.moves if advice.plan else ()
    watched |= {into for _, into in moves}
    return {"starters": sorted(advice.mine.starters), "captain": advice.mine.captain,
            "transfers": sorted(map(list, moves)),
            "chips": [[c.chip, c.play_in] for c in advice.chips],
            "doubts": {str(p): projections[p].availability for p in sorted(watched)
                       if projections[p].availability < 1}}


def number(x):
    return f"{x:.1f}".replace(".", ",")


def why(new, old, projections):
    """Main reason to start `new` over `old`, in plain Spanish."""
    a, b = projections[new], projections[old]
    if b.availability < a.availability:
        return "el otro está en duda" if b.availability else "el otro no está disponible"
    if b.banned:
        return "el otro está a préstamo y enfrenta a su club"
    if not b.fixtures:
        return "el otro no juega esta fecha"
    fdr_a, fdr_b = (min((f[2] for f in x.fixtures), default=5) for x in (a, b))
    if a.minutes - b.minutes >= 15:
        return "se esperan más minutos"
    if fdr_a < fdr_b:
        return f"fixture más fácil (FDR {fdr_a} contra {fdr_b})"
    if a.xgi90 - b.xgi90 >= 0.05:
        return "genera más peligro de gol"
    return "mejor pronóstico general"


def million(tenths):
    return number(tenths / 10) + " M"


def transfer_block(advice, name, detail, grouped, lists):
    plan, market = advice.plan, advice.market
    gratis = "1 gratis" if advice.free == 1 else f"{advice.free} gratis"
    if advice.active_chip == "wildcard":
        gratis = "ilimitadas por el Wildcard"
    rows = [f"🔁 <b>Transferencias ({gratis}, {million(market.bank)} en el banco)</b>"]
    if not plan.moves:
        saved = "" if advice.active_chip == "wildcard" or not (
            0 < advice.free < mk.MAX_FREE_TRANSFERS) else " Guardá la transferencia."
        return rows + ["Ninguna mejora lo suficiente a tu equipo." + saved]
    for out, into in plan.moves:
        rows.append(f"Sale {name(out)} ({million(market.selling[out])}), "
                    f"entra <b>{name(into)}</b> ({million(market.price[into])})")
        rows.append(f"   {detail(into)} · en {ch.HORIZON} fechas: "
                    f"{number(advice.outlook[into])} contra {number(advice.outlook[out])}")
    if plan.hits > advice.pending_hits:
        rows.append(f"Incluye un hit de −{mk.HIT_COST * (plan.hits - advice.pending_hits)}, ya descontado.")
    if advice.plan_odds:
        rows.append(f"Ganar esta fecha: {advice.odds.win:.0%} → {advice.plan_odds.win:.0%}")
    rows.append(f"Mejora esperada en {ch.HORIZON} fechas: {number(advice.horizon_gain)} pts")
    rows.append(f"Quedan {million(market.cash_after(plan.moves))} en el banco")
    return rows + (["<b>Titulares con el cambio</b>", *grouped(advice.plan_lineup)] if lists
                   else [])


def venue_block(advice, projections, name):
    """Players about to play at the venue where they usually do much worse."""
    def decimal(x):
        return f"{x:.2f}".replace(".", ",")

    rows = []
    for whose, line in (("", advice.mine), (" (rival)", advice.rival_estimate)):
        for p in line.starters + (line.bench if line is advice.mine else []) if line else []:
            split = advice.splits.get(p)
            better = venue.notable(split) if split else None
            homes = {home for _, home, _ in projections[p].fixtures}
            if better is None or homes != {not better}:
                continue
            here, there = split[not better], split[better]
            where, other = ("visitante", "local") if better else ("local", "visitante")
            rows.append(f"{name(p)}{whose} juega de {where}: {decimal(here.xgi90)} xG+xA por 90' "
                        f"y {number(here.average)} pts, contra {decimal(there.xgi90)} y "
                        f"{number(there.average)} de {other}")
    rows = list(dict.fromkeys(rows))
    return ["🏟️ <b>Local y visitante</b>", *rows,
            "Es solo un dato: son pocos partidos y no cambia el consejo."] if rows else []


def chip_block(advice, name):
    rows = ["🃏 <b>Chips</b>"]
    if advice.active_chip:
        rows.append(f"Cargaste {CHIP_NAMES[advice.active_chip]} para esta fecha.")
    for c in advice.chips:
        if c.chip == "3xc":
            what = f"{name(c.captain)}, +{number(c.gain)} pts"
            if c.rival_name:
                what += f" y +{c.odds_gain * 100:.0f} puntos de probabilidad"
            if c.play_in == advice.gameweek:
                text = f"usalo <b>esta fecha</b> con {what}"
            elif c.play_in:
                text = f"esperá a la <b>fecha {c.play_in}</b> ({what})"
            else:
                text = "guardalo"
            label = "Triple Captain"
        else:
            gain = f"{c.gain:+.0f} pts en {ch.HORIZON} fechas sobre las transferencias normales"
            if c.play_in == advice.gameweek:
                text = f"conviene <b>esta fecha</b>: unos {gain}. Reemplaza al cambio de arriba"
            elif c.play_in:
                text = f"conviene en la <b>fecha {c.play_in}</b>: unos {gain}"
            else:
                text = f"guardalo ({gain})"
            label = "Wildcard"
        rows.append(f"{label}: {text}. Vence en la fecha {c.expires}.")
    return rows


def pictures(advice, projections, bootstrap):
    """The lineups worth seeing: the user's, with the transfers, and the rival's."""
    import pitch       # here because review.py imports this file and runs without Pillow

    position = {p["id"]: p["element_type"] for p in bootstrap["elements"]}
    colors = "Franja: dificultad del partido (verde fácil, gris media, rojo difícil)."

    def draw(line, title, subtitle="", **options):
        parts = [line.formation(position)] + ([subtitle] if subtitle else [])
        return pitch.draw_lineup(line, projections, bootstrap, title, " · ".join(parts), **options)

    def outlook(odds):
        return f"{number(odds.mine)} pts esperados · ganar {odds.win:.0%}" if odds else ""

    result = [draw(advice.mine, f"Tu equipo · fecha {advice.gameweek}", outlook(advice.odds),
                   note=colors)]
    if advice.plan_lineup:
        result.append(draw(advice.plan_lineup, "Con las transferencias", outlook(advice.plan_odds),
                           note="En amarillo, los que comprás.",
                           marked={into for _, into in advice.plan.moves}))
    if advice.rival_estimate:
        real, guess = advice.rival_last, advice.rival_estimate
        source = "según tu captura" if advice.rival_seen else "estimado"
        if guess.chip:
            source += f" · {CHIP_NAMES[guess.chip]}"
        result.append(draw(guess, f"{advice.rival_name} · {source}",
                           f"{number(advice.odds.rival)} pts esperados", note=colors))
        same = (set(real.starters) == set(guess.starters)
                and (real.captain, real.vice) == (guess.captain, guess.vice))
        if not same:
            result.append(draw(real, f"{advice.rival_name} · fecha {advice.gameweek - 1}",
                               "lo que jugó de verdad", detail=False))
    return result


def send_advice(advice, projections, bootstrap, zone, headline=None):
    """Pictures and then the text. If they cannot be sent, the text lists the lineups."""
    try:
        album = pictures(advice, projections, bootstrap)
        if len(album) > 1:
            send_album(album)
        else:
            send_photo(album[0], "")
        shown = True
    except (Exception, SystemExit) as e:
        print(f"Pictures not sent: {e!r}")
        shown = False
    send(build_message(advice, projections, bootstrap, zone, headline, lists=not shown))


def build_message(advice, projections, bootstrap, zone, headline=None, lists=True):
    """`lists` spells out the lineups, for when there are no pictures."""
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    position = {p: x["element_type"] for p, x in players.items()}

    def name(p):
        return escape(players[p]["web_name"], quote=False)

    def doubt(p):
        a = projections[p].availability
        return "" if a == 1 else f" ⚠️{round(a * 100)}%"

    def detail(p):
        x = projections[p]
        games = ", ".join(f"{'vs' if home else '@'} {clubs[club]} FDR {fdr}"
                          for club, home, fdr in x.fixtures) or "no juega"
        return f"{games} · {number(x.points)}{doubt(p)}"

    def grouped(line):
        rows = []
        for n, label in LINES:
            who = [name(p) + (" (C)" if p == line.captain else " (V)" if p == line.vice else "")
                   for p in line.starters if position[p] == n]
            rows.append(f"{label}: {', '.join(who)}")
        return rows

    local = advice.deadline.astimezone(ZoneInfo(zone))
    mine, last = advice.mine, advice.my_last
    title = f"Fecha {advice.gameweek}"
    if advice.rival_name:
        title += f" vs {escape(advice.rival_name, quote=False)}"
    head = [f"🧠 <b>{title}</b>", f"⏰ Cierre: {DAYS[local.weekday()]} {local:%d/%m %H:%M}"]
    if headline:
        head.insert(0, f"🚨 <b>{headline}</b>")
    if advice.odds:
        o = advice.odds
        head.append(f"📊 Ganar {o.win:.0%} · empatar {o.draw:.0%} · perder {o.loss:.0%}")
        source = "según tu captura" if advice.rival_seen else "estimado"
        head.append(f"Pronóstico: {number(o.mine)} a {number(o.rival)} (rival {source})")
    if advice.saved_odds:
        head.append(f"Con la formación que me mandaste: ganar {advice.saved_odds.win:.0%}")
    blocks = [head]

    rows = [f"🟢 <b>Tu equipo ({mine.formation(position)})</b>"]
    for n, label in LINES:
        rows.append(f"<b>{label}</b>")
        for p in (p for p in mine.starters if position[p] == n):
            mark = " (C)" if p == mine.captain else " (V)" if p == mine.vice else ""
            rows.append(f"{name(p)}{mark} · {detail(p)}")
    rows.append("<b>Banco, en orden</b>")
    rows += [f"{name(p)} · {detail(p)}" for p in mine.bench]
    if lists:
        blocks.append(rows)

    c = projections[mine.captain]
    reasons = [f"Capitán {name(mine.captain)}: {number(c.points)} pts esperados, "
               f"{c.xgi90:.2f} xG+xA por 90'.".replace(f"{c.xgi90:.2f}",
                                                       f"{c.xgi90:.2f}".replace(".", ","))]
    entering = sorted((p for p in mine.starters if p not in last.starters),
                      key=lambda p: position[p])
    leaving = sorted((p for p in last.starters if p not in mine.starters),
                     key=lambda p: position[p])
    sold = {out for out, _ in advice.pending}
    for new, old in zip(entering, leaving):
        if old in sold:
            reasons.append(f"Entra {name(new)}: ya vendiste a {name(old)}.")
            continue
        reasons.append(f"Entra {name(new)} por {name(old)}: {why(new, old, projections)} "
                       f"({number(projections[new].points)} contra "
                       f"{number(projections[old].points)}).")
    if not entering:
        reasons.append("Los titulares son los mismos que la fecha pasada.")
    blocks.append(["💡 <b>Por qué</b>", *reasons])

    if rows := venue_block(advice, projections, name):
        blocks.append(rows)
    if advice.plan:
        blocks.append(transfer_block(advice, name, detail, grouped, lists))
    if advice.chips or advice.active_chip:
        blocks.append(chip_block(advice, name))

    if advice.rival_estimate:
        real, guess = advice.rival_last, advice.rival_estimate
        if lists:
            blocks.append([f"🔴 <b>Rival en la fecha {advice.gameweek - 1} "
                           f"({real.formation(position)})</b>", *grouped(real),
                           "Banco: " + ", ".join(name(p) for p in real.bench)])
        rows = ["🔮 <b>Rival estimado para esta fecha</b>"]
        if advice.rival_seen:
            seen = datetime.fromisoformat(advice.rival_seen).astimezone(ZoneInfo(zone))
            rows = [f"📸 <b>Rival según tu captura ({DAYS[seen.weekday()]} {seen:%d/%m %H:%M}, "
                    "puede cambiar)</b>", *(grouped(guess) if lists else [])]
            if guess.chip:
                rows.append(f"Activó {CHIP_NAMES[guess.chip]}")
        ins = [name(p) for p in guess.starters if p not in real.starters]
        outs = [name(p) + doubt(p) for p in real.starters if p not in guess.starters]
        if ins or outs:
            rows.append(f"Entran {', '.join(ins)}; salen {', '.join(outs)}")
        else:
            rows.append("Mismos titulares que la fecha pasada")
        shared = [name(p) for p in mine.starters if p in guess.starters]
        only_him = sorted((p for p in guess.starters if p not in mine.starters),
                          key=lambda p: -projections[p].points)
        only_me = sorted((p for p in mine.starters if p not in guess.starters),
                         key=lambda p: -projections[p].points)
        rows += [f"En común: {', '.join(shared) or 'ninguno'}",
                 "Tu ventaja: " + ", ".join(f"{name(p)} {number(projections[p].points)}"
                                            for p in only_me[:4]),
                 "Su amenaza: " + ", ".join(f"{name(p)} {number(projections[p].points)}"
                                            for p in only_him[:4])]
        blocks.append(rows)

    if advice.unknown:
        blocks.append(["⚠️ No encontré en preferences.json: "
                       + escape(", ".join(advice.unknown), quote=False)])
    if advice.pending or advice.active_chip:
        rows = ["✍️ <b>Cambios que cargaste</b>"]
        rows += [f"Sale {name(out)}, entra {name(into)}" for out, into in advice.pending]
        if advice.pending_hits:
            rows.append(f"Hit de −{mk.HIT_COST * advice.pending_hits}, ya descontado.")
        if advice.market and advice.market.bank < 0:
            rows.append("⚠️ Según los precios de hoy no te alcanzaba: revisá si está bien cargado.")
        blocks.append([*rows, "Si hacés más, contame con /hice. /deshacer borra todo."])
    else:
        blocks.append([f"ℹ️ Usa tu plantel de la fecha {advice.gameweek - 1}. "
                       "Si ya hiciste cambios, contame: /hice De Cuyper por Vuskovic."])
    return "\n\n".join("\n".join(b) for b in blocks)


def remember(advice, projections, event, slot=None):
    """What the user saw last, to tell a real last-minute change from old news."""
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if slot is None and state.get("deadline") == event["deadline_time"]:
        slot = state.get("slot")
    STATE.write_text(json.dumps({"deadline": event["deadline_time"], "slot": slot,
                                 "snapshot": snapshot(advice, projections)}) + "\n")


def main(argv=None, now=None):
    ap = argparse.ArgumentParser(description="H2H lineup advice via Telegram")
    ap.add_argument("--preview", action="store_true", help="print the message without sending it")
    ap.add_argument("--force", action="store_true", help="send even if no notice is due")
    args = ap.parse_args(argv)

    bootstrap = fetch("bootstrap-static/")
    event = next_event(bootstrap)
    if event is None:
        print("No upcoming gameweek.")
        return
    deadline = deadline_of(event)
    hours = (deadline - (now or datetime.now(timezone.utc))).total_seconds() / 3600
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("deadline") != event["deadline_time"]:
        state = {}
    slot = due_slot(hours, state.get("slot"))
    if slot is None and not (args.preview or args.force):
        print(f"No notice due: {hours:.1f} h to the gameweek {event['id']} deadline.")
        return

    config = json.loads(CONFIG.read_text())
    preferences = json.loads(PREFERENCES.read_text())
    advice, projections = advise(bootstrap, event, config, preferences,
                                 pd.load(event["deadline_time"]),
                                 cp.load(event["deadline_time"]))
    current = snapshot(advice, projections)
    final = slot == FINAL_SLOT and "snapshot" in state
    unchanged = final and state["snapshot"] == current
    if args.preview:
        print(build_message(advice, projections, bootstrap, config["timezone"]))
        return
    if unchanged and not args.force:
        print("Nothing important changed since the last notice.")
    else:
        send_advice(advice, projections, bootstrap, config["timezone"],
                    "Cambio de último momento" if final and not unchanged else None)
        print(f"Advice sent: gameweek {event['id']}, {hours:.1f} h before the deadline.")
    remember(advice, projections, event, slot)
    journal.record(season_name(bootstrap["events"]), advice)


if __name__ == "__main__":
    try:
        main()
    except GameUpdating as e:
        print(e)
