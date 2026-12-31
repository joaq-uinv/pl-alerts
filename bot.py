"""Answers one message sent to the Telegram bot. worker/ starts it through GitHub Actions.

Usage: UPDATE='{"id": 1, "kind": "text", "text": "..."}' python bot.py
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

import anthropic

import advisor
import alerts
import captures as cp
import chat
import claude
import journal
import lineup as lu
import news
import pending as pd
import pitch
import players
import screenshot
import whatif
from clients import GameUpdating, download, fetch, send, send_photo, telegram
from market import HIT_COST
from names import Rejected, pick_club, search_player

STATE = Path(__file__).with_name("bot_state.json")
MEMORY = timedelta(hours=3)      # how long earlier questions stay in the conversation
MAX_TURNS = 6
CORRECTING = timedelta(minutes=30)   # after this, a text is a question again
LIMIT = 4000                     # Telegram allows 4096 characters

HELP = """👋 Mandame:
• Una <b>captura de tu equipo</b>: la leo, la confirmás y te digo tus chances.
• Una <b>captura de tu rival</b>, con la palabra "rival": recalculo con su formación.
• Una <b>pregunta</b>, por ejemplo "¿y si pongo a Rogers?".
Todo eso usa Claude y necesita créditos.

Gratis:
• /consejo: el consejo actual, con las formaciones en imagen.
• /probar Silva por Calafiori: cómo cambian tus chances. Primero va el que entra. \
Podés probar varios cambios separados por comas, transferencias y "capitán Groß".
• /hice De Cuyper por Vuskovic: me contás una transferencia que ya hiciste en FPL y recalculo. \
También "triple captain" o "wildcard".
• /goles: equipos más goleadores y goleados, de local y de visitante, y sus jugadores principales. \
Con un equipo, como /goles Arsenal, te cuento solo la temporada de ese.
• /jugador Bruno Fernandes: sus goles y asistencias, de local y de visitante.
• /noticias: lesiones, sanciones, dudas y posibles rotaciones de tu equipo y tu rival. \
Si algo cambia, te aviso solo. Con un equipo, como /noticias Arsenal, ves todo su plantel.
• /deshacer: olvido las transferencias, el chip y la formación que me contaste."""

COMMANDS = {"consejo": "Ver el consejo actual", "probar": "Probar cambios sin guardar nada",
            "hice": "Contar lo que ya hiciste en FPL", "goles": "Goles de la liga o de un equipo",
            "jugador": "Goles y asistencias de un jugador",
            "noticias": "Lesiones y dudas, tuyas o de un equipo",
            "deshacer": "Olvidar lo que me contaste",
            "ayuda": "Qué puedo hacer"}


class Game:
    """The next gameweek, and the advice for it."""

    def __init__(self):
        self.bootstrap = fetch("bootstrap-static/")
        self.event = advisor.next_event(self.bootstrap)
        if self.event is None:
            raise Rejected("No hay una próxima fecha.")
        self.config = json.loads(advisor.CONFIG.read_text())
        self.position = {p["id"]: p["element_type"] for p in self.bootstrap["elements"]}
        self.names = {p["id"]: escape(p["web_name"], quote=False)
                      for p in self.bootstrap["elements"]}

    @property
    def deadline(self):
        return self.event["deadline_time"]

    def advise(self, with_captures=True):
        return advisor.advise(
            self.bootstrap, self.event, self.config,
            json.loads(advisor.PREFERENCES.read_text()), pd.load(self.deadline),
            cp.load(self.deadline) if with_captures else None)

    def message(self, advice, projections):
        """The advice as text only, with the lineups spelled out."""
        return advisor.build_message(advice, projections, self.bootstrap, self.config["timezone"])

    def opponents(self):
        """{player: {(rival club, at home)}} for the coming gameweek."""
        short = {t["id"]: t["short_name"] for t in self.bootstrap["teams"]}
        games = {t: set() for t in short}
        for f in fetch("fixtures/"):
            if f["event"] == self.event["id"]:
                games[f["team_h"]].add((short[f["team_a"]], True))
                games[f["team_a"]].add((short[f["team_h"]], False))
        return {p["id"]: games[p["team"]] for p in self.bootstrap["elements"]}


def number(x):
    return advisor.number(x)


def lineup_text(line, game):
    def name(p):
        return game.names[p] + (" (C)" if p == line.captain else " (V)" if p == line.vice else "")
    rows = [f"{role}: " + ", ".join(name(p) for p in line.starters if game.position[p] == n)
            for n, role in enumerate(("ARQ", "DEF", "MED", "DEL"), 1)]
    return "\n".join([*rows, "Banco: " + ", ".join(name(p) for p in line.bench)])


def show_lineup(line, projections, game, title, subtitle, text, buttons=None, **options):
    """The lineup as a picture with the text under it, or all as text if that fails."""
    try:
        send_photo(pitch.draw_lineup(line, projections, game.bootstrap, title, subtitle,
                                     **options), text, buttons)
    except (Exception, SystemExit) as e:
        print(f"Picture not sent: {e!r}")
        send(f"{lineup_text(line, game)}\n\n{text}", buttons)


def read_capture(update, state, budget):
    """A new screenshot, or a correction to the last one: show what was read and ask."""
    game = Game()
    draft = state.get("draft") or {}
    if update["kind"] == "photo":
        draft = {"file": update["file"], "words": []}
    if update.get("text"):
        draft["words"] = [*draft["words"], update["text"]]
    draft |= {"id": update["id"], "deadline": game.deadline, "waiting": "correction",
              "at": datetime.now(timezone.utc).isoformat()}
    state["draft"] = draft       # kept even if the reading fails, so it can be corrected

    advice, projections = game.advise(with_captures=False)
    last = advice.my_last.starters + advice.my_last.bench
    squads = {"me": set(last) | set(advice.mine.starters + advice.mine.bench)}
    if advice.rival_last:
        squads["rival"] = set(advice.rival_last.starters + advice.rival_last.bench)
    reading = screenshot.read(download(draft["file"]), draft["words"], squads,
                              game.bootstrap, budget)
    if reading.screen != "pick_team":
        del state["draft"]       # no correction can fix the wrong screen
    try:
        owner, line = screenshot.to_lineup(reading, squads, game.bootstrap, game.opponents())
    except Rejected as e:
        if "draft" not in state:
            raise
        raise Rejected(f"{e}\n\nPodés corregirme por escrito o mandar otra captura.") from None

    whose = "tu equipo" if owner == "me" else f"el equipo de {advice.rival_name}, tu rival"
    before = last if owner == "me" else advice.rival_last.starters + advice.rival_last.bench
    moves = screenshot.moves_between(before, line.starters + line.bench, game.position)
    rows = [f"📸 Leí <b>{escape(whose, quote=False)}</b> para la fecha {game.event['id']}: "
            f"{line.formation(game.position)}, capitán {game.names[line.captain]}, "
            f"vice {game.names[line.vice]}"]
    rows += [f"Sale {game.names[a]}, entra {game.names[b]}" for a, b in moves] or [
        "Sin transferencias"]
    rows.append(f"Chip: {advisor.CHIP_NAMES[line.chip]}" if line.chip else "Sin chip")
    state["draft"] |= {"waiting": "answer", "owner": owner, "moves": moves,
                       "lineup": {"starters": line.starters, "bench": line.bench,
                                  "captain": line.captain, "vice": line.vice, "chip": line.chip}}
    show_lineup(line, projections, game, "Lo que leí", line.formation(game.position),
                "\n".join([*rows, "", "¿Está bien?"]),
                [("✅ Sí", f"yes:{draft['id']}"), ("✏️ Corregir", f"fix:{draft['id']}")],
                marked={b for _, b in moves})


def verdict_mine(game):
    """How the user's lineup compares with the best one, and the single swap that helps most."""
    advice, _ = game.advise()
    mine, best, week = advice.saved, advice.mine, advice.weeks[0]
    if not advice.saved_odds:
        return "Esta fecha no tenés un rival en la liga, así que no hay probabilidad para calcular."
    hit, multiplier = HIT_COST * advice.pending_hits, 3 if advice.active_chip == "3xc" else 2

    def odds(line):
        return lu.match_odds(line, week.rival, week.points, hit, multiplier)

    rows = [f"Ganar: <b>{advice.saved_odds.win:.0%}</b> ({number(advice.saved_odds.mine)} pts "
            f"esperados contra {number(advice.saved_odds.rival)})."]
    options = []
    for out in mine.starters:
        for into in mine.bench:
            eleven = [into if p == out else p for p in mine.starters]
            if out not in (mine.captain, mine.vice) and lu.is_valid(eleven, game.position):
                options.append((odds(lu.Lineup(eleven, [], mine.captain, mine.vice)).win,
                                out, into))
    top = max(options, default=None)
    if top and top[0] - advice.saved_odds.win >= 0.01:
        rows.append(f"Con {game.names[top[2]]} por {game.names[top[1]]}: {top[0]:.0%}.")
    ins = [game.names[p] for p in best.starters if p not in mine.starters]
    outs = [game.names[p] for p in mine.starters if p not in best.starters]
    ideal = odds(best).win
    if ideal - advice.saved_odds.win < 0.01:
        rows.append("Es prácticamente la mejor formación posible con tu plantel.")
    else:
        changes = f"entran {', '.join(ins)}; salen {', '.join(outs)}" if ins else ""
        if best.captain != mine.captain:
            changes += f"{'; ' if changes else ''}capitán {game.names[best.captain]}"
        rows.append(f"Con la que elegiría yo: {ideal:.0%} ({changes}).")
    if advice.plan.moves:
        swaps = " y ".join(f"{game.names[b]} por {game.names[a]}" for a, b in advice.plan.moves)
        rows.append(f"Transferencias que te sugiero: {swaps}. Con /consejo ves el detalle.")
    return "\n".join(rows)


def confirm(update, state):
    """The user pressed one of the buttons under a reading."""
    action, _, draft_id = update["data"].partition(":")
    draft = state.get("draft") or {}
    if str(draft.get("id")) != draft_id or draft.get("waiting") == "saved":
        raise Rejected("Ese mensaje ya no está vigente. Mandame la captura de nuevo.")
    if action == "fix":
        draft |= {"waiting": "correction", "at": datetime.now(timezone.utc).isoformat()}
        send("Decime qué está mal, por ejemplo: \"el capitán es Haaland y en el banco va "
             "Ajer, no Bogle\". También podés mandar otra captura.")
        return
    game = Game()
    if draft["deadline"] != game.deadline:
        raise Rejected("Esa captura era de una fecha que ya cerró.")

    line, now = cp.lineup(draft["lineup"]), datetime.now(timezone.utc)
    if draft["owner"] == "rival":
        before, _ = game.advise(with_captures=False)
        cp.save(game.deadline, "rival", line, now)
        after, _ = game.advise()
        text = (f"✅ Guardé la formación de tu rival. La puede cambiar hasta el cierre.\n"
                f"Con mi mejor formación para vos, ganar: <b>{after.odds.win:.0%}</b>. "
                f"Con la que yo le estimaba: {before.odds.win:.0%}.")
        if after.saved_odds:
            text += f"\nCon la formación que me mandaste: {after.saved_odds.win:.0%}."
    else:
        active = line.chip
        line.chip = None        # the user's own chip lives with the pending transfers
        pd.save({"deadline": game.deadline, "moves": draft["moves"], "chip": active})
        cp.save(game.deadline, "mine", line, now)
        text = "✅ Guardado.\n" + verdict_mine(game)
    draft["waiting"] = "saved"
    send(text)


def answer(update, state, budget):
    now = datetime.now(timezone.utc)
    recent = state.get("talk") or {}
    if not recent or now - datetime.fromisoformat(recent["at"]) > MEMORY:
        recent = {"turns": []}
    game = Game()
    advice, projections = game.advise()
    text = chat.reply(update["text"], recent["turns"], advice, projections, game.bootstrap,
                      game.message(advice, projections), budget)
    state["talk"] = {"at": now.isoformat(),
                     "turns": [*recent["turns"], [update["text"], text]][-MAX_TURNS:]}
    if len(text) > LIMIT:
        text = text[:LIMIT - 1] + "…"
    send(escape(text, quote=False))


def try_out(text):
    """The /probar command: the same sums as the chat, without Claude."""
    game = Game()
    advice, projections = game.advise()
    changes = whatif.parse(text, advice, game.bootstrap)
    o, names = whatif.try_changes(advice, **changes), game.names
    rows = ["🧪 <b>Tu prueba</b>"]
    rows += [f"Comprás a {names[b]} y vendés a {names[a]}" for a, b in o.moves]
    rows += [f"Entra {names[a]} por {names[b]}" for a, b in zip(changes["start"], changes["bench"])]
    if changes["captain"]:
        rows.append(f"Capitán: {names[changes['captain']]}")
    if o.money < 0:
        rows.append(f"⚠️ No te alcanza: faltan {advisor.million(-o.money)}.")
    if o.crowded:
        clubs = {t["id"]: t["short_name"] for t in game.bootstrap["teams"]}
        rows.append(f"⚠️ Tendrías más de 3 jugadores de {', '.join(clubs[c] for c in o.crowded)}.")
    rows.append("")
    subtitle = o.after.formation(game.position)
    if o.after_odds:
        old, new = o.before_odds, o.after_odds
        change = new.win - old.win
        verdict = "casi igual" if abs(change) < 0.02 else "mejor" if change > 0 else "peor"
        source = "la formación que me mandaste" if advice.saved else "la que te recomiendo"
        rows += [f"Ganar: {old.win:.0%} → <b>{new.win:.0%}</b> ({verdict})",
                 f"Puntos esperados: {number(old.mine)} → {number(new.mine)}",
                 f"Comparo con {source}."]
        subtitle += f" · {number(new.mine)} pts esperados · ganar {new.win:.0%}"
        if o.best_odds.win - new.win >= 0.01:
            rows.append(f"Con ese plantel, mi mejor formación llega a {o.best_odds.win:.0%}.")
    else:
        rows.append("Esta fecha no tenés rival, así que no hay probabilidad para calcular.")
    if o.moves:
        rows.append(f"En {len(advice.weeks)} fechas: {o.gain:+.1f} pts".replace(".", ",")
                    + (f", con un hit de −{HIT_COST * o.paid_hits} ya descontado"
                       if o.paid_hits else "") + ".")
        if o.possible:
            rows.append(f"Te quedarían {advisor.million(o.money)}.")
    marked = {b for _, b in o.moves} | set(changes["start"])
    show_lineup(o.after, projections, game, "Tu prueba", subtitle, "\n".join(rows),
                note="En amarillo, los que entran.", marked=marked)


def record_done(text):
    """The /hice command: add transfers and chips already played, and advise again."""
    game = Game()
    advice, _ = game.advise()
    moves, chip = pd.parse(text, advice.mine.starters + advice.mine.bench, game.bootstrap)
    state = pd.load(game.deadline)
    state["moves"], state["chip"] = pd.merge(state["moves"] + moves), chip or state["chip"]
    pd.save(state)
    rows = [f"Compraste a {game.names[b]} y vendiste a {game.names[a]}" for a, b in state["moves"]]
    if state["chip"]:
        rows.append(f"Activaste {advisor.CHIP_NAMES[state['chip']]}")
    send("\n".join(["✅ <b>Anotado para esta fecha</b>", *(rows or ["Sin cambios"]),
                    "Va el consejo recalculado. Si algo está mal, mandá /deshacer."]))
    current_advice()


def forget():
    """The /deshacer command. The rival's lineup stays: it is not something the user did."""
    game = Game()
    pd.save({"deadline": game.deadline, "moves": [], "chip": None})
    cp.forget(game.deadline, "mine")
    send("🗑️ Listo, olvidé tus transferencias, tu chip y tu formación de esta fecha. "
         "En FPL no cambió nada. Con /consejo ves el consejo de nuevo.")


def argument(text):
    """What comes after a command. In a group, Telegram adds the bot's name: "/goles@MyBot"."""
    return re.sub(r"^/[a-z]+(@\w+)?", "", text).strip()


def charts(app, view, club=None, player=None):
    """The button that opens the charts. `app` is their address, which the worker sends."""
    query = f"?ver={view}" + (f"&equipo={club}" if club else "")
    query += f"&jugador={player}" if player else ""
    return [("📊 Ver gráficos", app + query)] if app else None


def show_goals(club="", app=None):
    """The /goles command, about every club or only the one written after it."""
    bootstrap = fetch("bootstrap-static/")
    club = pick_club(club, bootstrap) if club else None
    texts = alerts.current_messages(bootstrap, club)
    if not texts:
        send("Todavía no terminó ninguna fecha de esta temporada.")
        return
    for text in texts[:-1]:
        send(text)
    send(texts[-1], charts(app, "goles", club))


def show_player(name, app=None):
    """The /jugador command: one player's goals and assists, at home and away."""
    if not name:
        raise Rejected("Escribí también el nombre, por ejemplo /jugador Bruno Fernandes.")
    bootstrap = fetch("bootstrap-static/")
    chosen = search_player(name, bootstrap)
    gameweek = alerts.latest_gameweek(bootstrap["events"])
    if gameweek is None:
        send("Todavía no terminó ninguna fecha de esta temporada.")
        return
    player = next(p for p in bootstrap["elements"] if p["id"] == chosen)
    history = fetch(f"element-summary/{chosen}/")["history"]
    played = any(m["minutes"] and m["round"] <= gameweek for m in history)
    send(players.message(player, bootstrap, history, gameweek),
         charts(app, "jugador", player["team"], chosen) if played else None)


def show_news(club="", app=None):
    """The /noticias command, about both squads or only the club written after it."""
    game = Game()
    if club:
        club = pick_club(club, game.bootstrap)
        send(news.club_summary(game.bootstrap, game.event, club), charts(app, "noticias", club))
        return
    text, current, said = news.summary(game.bootstrap, game.event, game.config)
    send(text, charts(app, "noticias"))
    news.remember(current, said, game.deadline)


def show_help():
    telegram("setMyCommands", commands=[{"command": c, "description": d}
                                        for c, d in COMMANDS.items()])
    send(HELP)


def current_advice():
    game = Game()
    advice, projections = game.advise()
    advisor.send_advice(advice, projections, game.bootstrap, game.config["timezone"])
    advisor.remember(advice, projections, game.event)
    journal.record(advisor.season_name(game.bootstrap["events"]), advice)


def correcting(state):
    draft = state.get("draft") or {}
    return (draft.get("waiting") == "correction"
            and datetime.now(timezone.utc) - datetime.fromisoformat(draft["at"]) < CORRECTING)


def handle(update, state):
    config = json.loads(advisor.CONFIG.read_text())
    budget = claude.Budget(state, config["monthly_budget_usd"])
    kind, text = update["kind"], (update.get("text") or "").strip()
    if kind == "button":
        confirm(update, state)
    elif kind == "photo":
        read_capture(update, state, budget)
    elif text.startswith("/consejo"):
        current_advice()
    elif text.startswith("/probar"):
        try_out(text.removeprefix("/probar"))
    elif text.startswith("/hice"):
        record_done(text.removeprefix("/hice"))
    elif text.startswith("/goles"):
        show_goals(argument(text), update.get("app"))
    elif text.startswith("/jugador"):
        show_player(argument(text), update.get("app"))
    elif text.startswith("/noticias"):
        show_news(argument(text), update.get("app"))
    elif text.startswith("/deshacer"):
        forget()
    elif text.startswith("/"):
        show_help()
    elif correcting(state):
        read_capture(update, state, budget)
    else:
        answer(update, state, budget)


def main():
    update = json.loads(os.environ["UPDATE"])
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if update["id"] <= state.get("last_update", 0):
        print("Already answered.")      # Telegram can deliver the same message twice
        return
    state["last_update"] = update["id"]
    failed = None
    try:
        telegram("sendChatAction", chat_id=os.environ["TELEGRAM_CHAT_ID"], action="typing")
        handle(update, state)
    except Rejected as e:
        send(f"⚠️ {escape(str(e), quote=False)}")
    except GameUpdating:
        send("⏳ FPL se está actualizando. Probá de nuevo en un rato.")
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        send("⚠️ La clave de la API de Claude no funciona. Revisá ANTHROPIC_API_KEY en GitHub.")
        failed = e
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
        send("⚠️ No pude consultar a Claude: puede faltar saldo o haber una caída. "
             "/consejo y /probar no lo necesitan.")
        failed = e
    except (Exception, SystemExit) as e:
        send("⚠️ Algo falló y no pude responderte. Quedó registrado en GitHub Actions.")
        failed = e
    finally:
        STATE.write_text(json.dumps(state, ensure_ascii=False) + "\n")
    if failed:
        raise failed


if __name__ == "__main__":
    main()
