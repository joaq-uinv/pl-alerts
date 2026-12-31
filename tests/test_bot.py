import json
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("anthropic")

import advisor
import bot
import captures
import chat
import claude
import lineup as lu
import planner
import pitch
import screenshot
import whatif
from names import Rejected
from projections import Projection

POSITION = {p: 1 if p <= 2 else 2 if p <= 7 else 3 if p <= 12 else 4 for p in range(1, 16)}
POSITION |= {20: 2, 21: 3, 22: 3}
BOOTSTRAP = {
    "events": [{"id": 17, "is_next": True, "deadline_time": "2099-12-26T11:00:00Z"}],
    "teams": [{"id": n, "short_name": f"C{n:02}", "name": f"Club {n}", "code": n} for n in range(1, 31)],
    "elements": [{"id": p, "web_name": "Silva" if p in (12, 22) else f"P{p}", "team": p,
                  "element_type": n, "now_cost": 50} for p, n in POSITION.items()],
}
OLD = list(range(1, 16))
ELEVEN = [1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15]
BENCH = [2, 12, 6, 7]


def reading(starters=ELEVEN, bench=BENCH, captain="P15", vice="P14", **other):
    def slots(ids):
        return [{"name": "Silva" if p in (12, 22) else f"P{p}", "opponent": None} for p in ids]
    return screenshot.Reading(**{"screen": "pick_team", "owner": "unknown", "chip": "none",
                                 "starters": slots(starters), "bench": slots(bench),
                                 "captain": captain, "vice": vice} | other)


def to_lineup(r, rival=(20, 21)):
    opponents = {p: {("C99", True)} for p in POSITION} | {22: {("WOL", False)}}
    return screenshot.to_lineup(r, {"me": set(OLD), "rival": set(rival)}, BOOTSTRAP, opponents)


def test_reads_the_users_team_and_settles_shared_names_by_squad():
    owner, line = to_lineup(reading())
    assert owner == "me" and line.starters == ELEVEN and line.bench == BENCH
    assert (line.captain, line.vice, line.chip) == (15, 14, None)


def test_shared_name_is_settled_by_fixture():
    r = reading()
    r.bench[1].opponent = "WOL (A)"
    known = set(OLD) | {22}
    opponents = {12: {("C99", True)}, 22: {("WOL", False)}}
    assert screenshot._find(r.bench[1], BOOTSTRAP, known, opponents) == 22


@pytest.mark.parametrize("change, reason", [
    ({"screen": "points"}, "ya jugada"),
    ({"screen": "other"}, "No veo un equipo"),
    ({"bench": BENCH[:3]}, "3 suplentes"),
    ({"bench": [2, 12, 6, 6]}, "dos veces"),
    ({"bench": [2, 12, 6, 21]}, "equipo válido"),
    ({"captain": None}, "capitán"),
    ({"captain": "P6"}, "P6: no está|P6: no encontré|distintos"),
    ({"captain": "P14"}, "distintos"),
    ({"chip": "freehit"}, "Free Hit"),
])
def test_rejects_what_cannot_be_right(change, reason):
    with pytest.raises(Rejected, match=reason):
        to_lineup(reading(**change))


def test_the_users_words_decide_whose_team_it_is():
    owner, line = to_lineup(reading(owner="rival", chip="3xc"))
    assert owner == "rival" and line.multipliers()[15] == 3


def test_transfers_come_from_the_difference():
    new = [p for p in OLD if p not in (3, 8)] + [21, 20]
    assert screenshot.moves_between(OLD, new, POSITION) == [[3, 20], [8, 21]]


def test_only_real_images_are_sent():
    assert screenshot.media_type(b"\xff\xd8\xff") == "image/jpeg"
    with pytest.raises(Rejected):
        screenshot.media_type(b"%PDF")


@pytest.fixture
def world(monkeypatch, tmp_path):
    """Real flow and odds, with FPL, Telegram and Claude replaced."""
    projections = {p: Projection(float(p), 90, 1.0, 0.1, [(2, True, 3)]) for p in POSITION}
    points = {p: x.points for p, x in projections.items()}
    rival = lu.Lineup(ELEVEN, BENCH, 14, 13)

    def advise(b, e, config, prefs, pending, caps=None):
        caps = caps or {}
        squad = planner.apply(OLD, [tuple(m) for m in pending["moves"]])
        facing = captures.lineup(caps["rival"]) if "rival" in caps else rival
        line = lu.best_lineup(squad, POSITION, points, facing)
        a = advisor.Advice(17, datetime(2099, 12, 26, 11, tzinfo=timezone.utc), line,
                           lu.Lineup(ELEVEN, BENCH, 15, 14), "Him", rival, facing,
                           lu.match_odds(line, facing, points))
        a.weeks = [planner.Week(17, points, facing, "Him")]
        a.market = planner.Market(POSITION, {p: p for p in POSITION}, dict.fromkeys(POSITION, 50),
                                  dict.fromkeys(squad, 50), 0, {20, 21, 22}, set(squad))
        a.plan = planner.evaluate(squad, (), a.weeks, a.market)
        a.outlook = points
        if "mine" in caps:
            a.saved = captures.lineup(caps["mine"])
            a.saved_odds = lu.match_odds(a.saved, facing, points)
        return a, projections

    config = tmp_path / "config.json"
    config.write_text(json.dumps({"timezone": "UTC", "monthly_budget_usd": 1}))
    for name in ("CONFIG", "PREFERENCES"):
        monkeypatch.setattr(advisor, name, config)
    monkeypatch.setattr(bot, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(advisor, "STATE", tmp_path / "advisor_state.json")
    monkeypatch.setattr(captures, "FILE", tmp_path / "captures.json")
    monkeypatch.setattr(bot.pd, "FILE", tmp_path / "pending.json")
    monkeypatch.setattr(bot, "fetch", lambda path: BOOTSTRAP if "bootstrap" in path else [])
    monkeypatch.setattr(advisor, "advise", advise)
    monkeypatch.setattr(bot, "telegram", lambda *a, **k: None)
    monkeypatch.setattr(bot, "download", lambda _: b"\xff\xd8")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "7")
    sent, words = [], []
    monkeypatch.setattr(bot, "send", lambda text, buttons=None: sent.append((text, buttons)))
    monkeypatch.setattr(bot, "send_photo",
                        lambda png, text, buttons=None: sent.append((text, buttons)))
    monkeypatch.setattr(pitch, "shirt", lambda code: None)

    class World:
        next_id, next_reading = 0, reading()

        def tell(self, **update):
            self.next_id = update.pop("id", self.next_id + 1)
            monkeypatch.setenv("UPDATE", json.dumps({"id": self.next_id, **update}))
            bot.main()
            return sent[-1][0] if sent else None

    w = World()
    w.sent, w.words = sent, words
    monkeypatch.setattr(screenshot, "read",
                        lambda image, said, *_: words.append(list(said)) or w.next_reading)
    monkeypatch.setattr(chat, "reply", lambda question, turns, *_: f"{question} <{len(turns)}>")
    return w


def test_nothing_is_saved_until_confirmed(world):
    text = world.tell(kind="photo", file="f")
    assert "tu equipo" in text and "capitán P15" in text and "Sin transferencias" in text
    assert world.sent[-1][1] == [("✅ Sí", "yes:1"), ("✏️ Corregir", "fix:1")]
    assert not captures.FILE.exists()
    assert "Ganar: <b>" in world.tell(kind="button", data="yes:1")
    assert captures.load("2099-12-26T11:00:00Z")["mine"]["captain"] == 15
    assert "ya no está vigente" in world.tell(kind="button", data="yes:1")


def test_correction_is_read_with_the_same_image(world):
    world.tell(kind="photo", file="f")
    world.tell(kind="button", data="fix:1")
    world.tell(kind="text", text="el capitán es P14")
    assert world.words == [[], ["el capitán es P14"]]
    assert "ya no está vigente" in world.tell(kind="button", data="yes:1")


def test_text_is_a_question_when_no_correction_is_expected(world):
    world.next_reading = reading(screen="other")
    assert "No veo un equipo" in world.tell(kind="photo", file="f")
    assert world.tell(kind="text", text="hola") == "hola &lt;0&gt;"
    assert world.tell(kind="text", text="y?") == "y? &lt;1&gt;"


def test_a_late_text_is_not_a_correction():
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    assert not bot.correcting({"draft": {"waiting": "correction", "at": old.isoformat()}})
    assert not bot.correcting({})


def test_transfers_in_a_capture_replace_the_recorded_ones(world):
    world.next_reading = reading([1, 20, 4, 5, 8, 9, 10, 11, 13, 14, 15])
    assert "Sale P3, entra P20" in world.tell(kind="photo", file="f")
    world.tell(kind="button", data="yes:1")
    assert bot.pd.load("2099-12-26T11:00:00Z")["moves"] == [[3, 20]]


def test_rival_capture_changes_the_odds(world):
    world.next_reading = reading(owner="rival", chip="3xc")
    assert "Triple Captain" in world.tell(kind="photo", file="f", text="rival")
    text = world.tell(kind="button", data="yes:1")
    now, estimated = (int(x.split("%")[0][-2:]) for x in text.split("ganar: <b>")[1].split(": "))
    assert now < estimated
    assert "chip" in captures.load("2099-12-26T11:00:00Z")["rival"]


def test_repeated_delivery_is_ignored(world):
    world.tell(kind="text", text="a")
    world.tell(kind="text", text="a", id=1)
    assert len(world.sent) == 1


def test_failures_reach_the_user_and_the_log(world, monkeypatch):
    def broken(*_):
        raise KeyError("x")
    monkeypatch.setattr(chat, "reply", broken)
    with pytest.raises(KeyError):
        world.tell(kind="text", text="a")
    assert "Algo falló" in world.sent[-1][0]
    assert json.loads(bot.STATE.read_text())["last_update"] == 1


def test_monthly_budget():
    state = {"spend": {"month": "2000-01", "usd": 9}}
    budget = claude.Budget(state, 1)
    budget.check()

    class Usage:
        input_tokens, output_tokens = 100_000, 50_000
        cache_read_input_tokens = cache_creation_input_tokens = None
    budget.add(Usage)
    assert state["spend"]["usd"] == pytest.approx(1.4)
    with pytest.raises(Rejected, match="tope"):
        budget.check()


def tools(world):
    advice, projections = bot.Game().advise()
    return {t.name: t for t in chat.build_tools(advice, projections, BOOTSTRAP)}


def test_try_changes_compares_and_checks(world):
    try_changes = tools(world)["try_changes"]
    result = json.loads(try_changes.call({"start": [], "bench": [], "captain": "P13"}))
    assert result["with_changes"]["win_odds_percent"] < result["starting_point"]["win_odds_percent"]
    result = json.loads(try_changes.call(
        {"start": [], "bench": [], "sell": ["P3", "P8"], "buy": ["P20", "P21"]}))
    assert result["transfers"]["possible"] and result["transfers"]["extra_hit_points"] == 4
    with pytest.raises(chat.ToolError, match="no está en el banco"):
        try_changes.call({"start": ["P15"], "bench": ["P14"]})
    with pytest.raises(chat.ToolError, match="misma posición"):
        try_changes.call({"start": [], "bench": [], "sell": ["P3"], "buy": ["P21"]})


def parse(text):
    advice, _ = bot.Game().advise()
    return whatif.parse(text, advice, BOOTSTRAP)


def test_parse_tells_swaps_from_transfers(world):
    # Defenders are interchangeable here: one starts and one is on the bench.
    advice, _ = bot.Game().advise()
    into = next(p for p in advice.mine.bench if POSITION[p] == 2)
    out = next(p for p in advice.mine.starters if POSITION[p] == 2)
    assert parse(f"P{into} por P{out}, Capitán P14") == {
        "start": [into], "bench": [out], "captain": 14, "moves": []}
    assert parse(f"P20 por P{into}\nP20 por P{out}") == {
        "start": [20], "bench": [out], "captain": None, "moves": [(into, 20)]}


@pytest.mark.parametrize("text, reason", [
    ("", "Escribilo así"), ("hola", "No entendí"), ("P20 por P21", "no está en tu equipo"),
    ("P14 por P15", "en el banco"), ("Nadie por P15", "no encontré"),
    ("P20 por P15", "misma posición"),
])
def test_try_out_explains_mistakes(world, text, reason):
    assert reason in world.tell(kind="text", text=f"/probar {text}")


def test_try_out_shows_odds_and_transfer_cost(world):
    text = world.tell(kind="text", text="/probar capitán P13")
    assert "Capitán: P13" in text and "(peor)" in text
    text = world.tell(kind="text", text="/probar P20 por P7, P21 por P9")
    assert "Comprás a P20 y vendés a P7" in text and "hit de −4" in text
    assert "Te quedarían 0,0 M" in text


def test_a_benched_player_takes_the_place_of_the_one_who_came_in(world):
    advice, _ = bot.Game().advise()
    advice.saved = lu.Lineup(ELEVEN, BENCH, 15, 14)
    after = whatif.try_changes(advice, [6], [3]).after
    assert after.bench == [2, 12, 3, 7] and 6 in after.starters


def test_consejo_sends_pictures_or_the_full_lists(world, monkeypatch, tmp_path):
    albums, texts = [], []
    monkeypatch.setattr(advisor, "send_album", albums.append)
    monkeypatch.setattr(advisor, "send", texts.append)
    monkeypatch.setattr(bot.journal, "FILE", tmp_path / "log.json")
    monkeypatch.setitem(BOOTSTRAP["events"][0], "deadline_time", "2099-12-26T11:00:00Z")
    world.tell(kind="text", text="/consejo")
    assert len(albums[0]) == 2 and all(p.startswith(b"\x89PNG") for p in albums[0])
    assert "Banco, en orden" not in texts[0] and "Rival en la fecha" not in texts[0]

    def refuse(_):
        raise SystemExit("Telegram rejected the message")
    monkeypatch.setattr(advisor, "send_album", refuse)
    world.tell(kind="text", text="/consejo")
    assert "Banco, en orden" in texts[1] and "Rival en la fecha" in texts[1]


def test_hice_adds_up_and_deshacer_clears(world, monkeypatch, tmp_path):
    monkeypatch.setattr(advisor, "send_album", lambda _: None)
    monkeypatch.setattr(advisor, "send", lambda _: None)
    monkeypatch.setattr(bot.journal, "FILE", tmp_path / "log.json")
    deadline = "2099-12-26T11:00:00Z"
    world.tell(kind="text", text="/hice P20 por P3")
    text = world.tell(kind="text", text="/hice P21 por P8, triple captain")
    assert "Compraste a P20 y vendiste a P3" in text and "Triple Captain" in text
    assert bot.pd.load(deadline) == {"deadline": deadline, "moves": [[3, 20], [8, 21]],
                                     "chip": "3xc"}
    captures.save(deadline, "mine", lu.Lineup(ELEVEN, BENCH, 15, 14), datetime.now(timezone.utc))
    world.tell(kind="text", text="/deshacer")
    assert bot.pd.load(deadline)["moves"] == [] and "mine" not in captures.load(deadline)


def test_probar_follows_a_player_bought_and_then_sold(world):
    direct = world.tell(kind="text", text="/probar P21 por P8")
    assert world.tell(kind="text", text="/probar Silva (C22) por P8, P21 por Silva (C22)") == direct


def test_replies_as_text_when_the_picture_cannot_be_sent(world, monkeypatch):
    def broken(*_):
        raise SystemExit("Telegram rejected the message")
    monkeypatch.setattr(bot, "send_photo", broken)
    text = world.tell(kind="text", text="/probar P21 por P8")
    assert "Ganar:" in text and "MED: " in text
    text = world.tell(kind="photo", file="f")
    assert "¿Está bien?" in text and "Banco: " in text
    assert [label for label, _ in world.sent[-1][1]] == ["✅ Sí", "✏️ Corregir"]


def test_advice_sent_by_the_bot_is_not_repeated_as_a_last_minute_change(world, monkeypatch, tmp_path):
    monkeypatch.setattr(advisor, "send_album", lambda _: None)
    monkeypatch.setattr(advisor, "send", lambda text: world.sent.append((text, None)))
    monkeypatch.setattr(advisor, "fetch", lambda _: BOOTSTRAP)
    monkeypatch.setattr(bot.journal, "FILE", tmp_path / "log.json")

    def scheduled(hours):
        before = len(world.sent)
        advisor.main([], now=datetime(2099, 12, 26, 11, tzinfo=timezone.utc) - timedelta(hours=hours))
        return len(world.sent) - before

    assert scheduled(24) == 1
    world.tell(kind="text", text="/hice P21 por P8")
    assert json.loads(advisor.STATE.read_text())["slot"] == 24
    assert scheduled(2) == 0


def test_noticias_is_not_repeated_by_the_hourly_check(world, monkeypatch):
    seen = []
    monkeypatch.setattr(bot.news, "summary", lambda *_: ("las novedades", {3: {}}, {3: "x"}))
    monkeypatch.setattr(bot.news, "remember", lambda *told: seen.append(told))
    assert world.tell(kind="text", text="/noticias") == "las novedades"
    assert seen == [({3: {}}, {3: "x"}, "2099-12-26T11:00:00Z")]


def test_goles_sends_the_same_summary_as_the_end_of_the_gameweek(world, monkeypatch):
    monkeypatch.setattr(bot.alerts, "current_messages", lambda *_: ["goleadores", "goleados", "G+A"])
    world.tell(kind="text", text="/goles")
    assert [text for text, _ in world.sent] == ["goleadores", "goleados", "G+A"]
    monkeypatch.setattr(bot.alerts, "current_messages", lambda *_: [])
    assert "Todavía no terminó" in world.tell(kind="text", text="/goles")


def test_goles_and_noticias_can_be_about_one_club(world, monkeypatch):
    monkeypatch.setattr(bot.alerts, "current_messages", lambda _, club=None: [f"goles de {club}"])
    monkeypatch.setattr(bot.news, "club_summary", lambda *args: f"noticias de {args[2]}")
    monkeypatch.setattr(bot.news, "remember", lambda *_: pytest.fail("only squads are remembered"))
    assert world.tell(kind="text", text="/goles club 7") == "goles de 7"
    assert world.tell(kind="text", text="/noticias C07") == "noticias de 7"
    assert world.tell(kind="text", text="/goles") == "goles de None"
    assert world.tell(kind="text", text="/goles@MyBot") == "goles de None"
    assert world.tell(kind="text", text="/goles@MyBot Club 7") == "goles de 7"
    assert "no encontré ese equipo" in world.tell(kind="text", text="/goles Boca")


def test_goles_and_noticias_link_the_charts_of_that_club(world, monkeypatch):
    monkeypatch.setattr(bot.alerts, "current_messages", lambda _, club=None: ["uno", "dos"])
    monkeypatch.setattr(bot.news, "club_summary", lambda *_: "noticias")
    monkeypatch.setattr(bot.news, "summary", lambda *_: ("novedades", {}, {}))
    monkeypatch.setattr(bot.news, "remember", lambda *_: None)

    def links(text, **update):
        world.sent.clear()
        world.tell(kind="text", text=text, **update)
        return [buttons and buttons[0][1] for _, buttons in world.sent]
    app = "https://w.dev/estadisticas/"
    assert links("/goles", app=app) == [None, f"{app}?ver=goles"]
    assert links("/goles club 7", app=app) == [None, f"{app}?ver=goles&equipo=7"]
    assert links("/noticias", app=app) == [f"{app}?ver=noticias"]
    assert links("/noticias club 7", app=app) == [f"{app}?ver=noticias&equipo=7"]
    assert links("/goles") == [None, None]       # the worker was not updated yet


def test_jugador_reads_that_players_matches(world, monkeypatch):
    finished = {"id": 16, "finished": True, "data_checked": True}
    coming = BOOTSTRAP["events"][0] | {"finished": False, "data_checked": False}
    base = BOOTSTRAP | {"events": [finished, coming]}
    pages = {"bootstrap-static/": base, "element-summary/9/": {"history": [{"round": 16, "minutes": 90}]}}
    monkeypatch.setattr(bot, "fetch", pages.__getitem__)
    monkeypatch.setattr(bot.players, "message", lambda player, _, history, gameweek:
                        f"{player['web_name']} {len(history)} {gameweek}")
    assert world.tell(kind="text", text="/jugador p9") == "P9 1 16"
    assert world.tell(kind="text", text="/jugador@MyBot P9") == "P9 1 16"
    world.tell(kind="text", text="/jugador P9", app="https://w.dev/estadisticas/")
    assert world.sent[-1][1] == [
        ("📊 Ver gráficos", "https://w.dev/estadisticas/?ver=jugador&equipo=9&jugador=9")]
    pages["element-summary/9/"] = {"history": [{"round": 17, "minutes": 90}]}      # not over yet
    world.tell(kind="text", text="/jugador P9", app="https://w.dev/estadisticas/")
    assert world.sent[-1][1] is None
    assert "hay más de uno" in world.tell(kind="text", text="/jugador Silva")
    assert "Escribí también el nombre" in world.tell(kind="text", text="/jugador")
    pages["bootstrap-static/"] = base | {"events": [coming]}
    assert "Todavía no terminó" in world.tell(kind="text", text="/jugador P9")
