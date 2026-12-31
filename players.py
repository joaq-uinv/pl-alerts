"""One player's goals and assists this season, at home and away."""
from html import escape

from clubs import Output, better, count, number

RECENT = 5
VERDICTS = {"pocos minutos": "Todavía jugó pocos minutos para comparar", "parejo": "Rinde parejo",
            "mejor de local": "Rinde mejor de local",
            "mejor de visitante": "Rinde mejor de visitante"}
LEGEND = ("G y A: goles y asistencias, como los cuenta FPL. Son todos sus partidos de esta "
          "temporada en la Premier League, también si jugó en otro club.")


def message(player, bootstrap, history, gameweek):
    """`history` is the player's matches, as FPL's element-summary gives them."""
    names = {t["id"]: escape(t["name"], quote=False) for t in bootstrap["teams"]}
    played = sorted((m for m in history if m["round"] <= gameweek and m["minutes"]),
                    key=lambda m: m["kickoff_time"], reverse=True)
    venues = {home: [m for m in played if m["was_home"] == home] for home in (True, False)}
    output = {home: Output(*(sum(m[k] for m in matches)
                             for k in ("goals_scored", "assists", "minutes")))
              for home, matches in venues.items()}

    def venue(home):
        o, label = output[home], "Local" if home else "Visitante"
        if not o.minutes:
            return f"{label}: todavía no jugó"
        return (f"{label}: {o.goals} G, {o.assists} A en {count(len(venues[home]), 'partido')} "
                f"({number(o.per90, 2)} cada 90 min)")

    def match(m):
        return (f"Fecha {m['round']}: {m['goals_scored']} G, {m['assists']} A contra "
                f"{names[m['opponent_team']]}, de {'local' if m['was_home'] else 'visitante'}")

    title = (f"⚽ <b>{escape(player['web_name'], quote=False)}</b> ({names[player['team']]}), "
             f"hasta la fecha {gameweek}")
    if not played:
        return f"{title}\nTodavía no jugó esta temporada."
    goals, assists = (sum(getattr(o, k) for o in output.values()) for k in ("goals", "assists"))
    rows = [venue(True), venue(False)]
    if goals + assists:
        rows.append(VERDICTS[better(output)])
    return "\n\n".join([
        f"{title}\n<b>{goals + assists} G+A</b>: {goals} gol{'' if goals == 1 else 'es'} "
        f"y {count(assists, 'asistencia')}",
        "\n".join(["<b>De local y de visitante</b>", *rows]),
        "\n".join(["<b>Últimos partidos que jugó</b>", *map(match, played[:RECENT])]),
        LEGEND])
