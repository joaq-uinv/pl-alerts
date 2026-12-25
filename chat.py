"""Answering questions about the gameweek. Claude explains; every number comes from the tools."""
import json
import re
from html import unescape

from anthropic import beta_tool
from anthropic.lib.tools import ToolError

import claude
import lineup as lu
import planner
import venue
from market import HIT_COST
from names import Rejected, find_clubs, label, pick_one

POSITION_NAMES = ("GKP", "DEF", "MID", "FWD")

SYSTEM = """You are the user's Fantasy Premier League (FPL) assistant on Telegram. They play a \
head-to-head league with friends and want to win each week's match and the league.

- Answer in Rioplatense Spanish (vos), in plain text without Markdown: short paragraphs, or \
simple lines starting with "-". Aim for under 120 words. Start with the answer.
- Every projection, probability, price or statistic must come from the advice below or from a \
tool. If you don't have a number, look it up or say you don't have it. Never estimate one.
- To judge an idea ("what if I start X?"), call try_changes and compare its win odds with the \
starting point. A gap of 2 percentage points or less is close to a tie: say so.
- Projections are averages, and one gameweek can go either way. When the user gives a good \
reason that the numbers miss, such as rotation or news, say so.
- Home and away records cover few matches. They are information and do not change projections.
- You cannot change anything in FPL. To record transfers or a lineup, the user sends you a \
screenshot of their team. A rival's screenshot works too, with the word "rival".
- If the question has nothing to do with FPL or football, say in one line what you can help with."""


def plain(html):
    return unescape(re.sub(r"<[^>]+>", "", html))


def build_tools(advice, projections, bootstrap):
    players = {p["id"]: p for p in bootstrap["elements"]}
    clubs = {t["id"]: t["short_name"] for t in bootstrap["teams"]}
    market, week = advice.market, advice.weeks[0]
    position = market.position
    base = advice.saved or advice.mine
    squad = base.starters + base.bench
    captain_multiplier = 3 if advice.active_chip == "3xc" else 2

    def tell(p):
        return label(p, bootstrap)

    def find(names, among=lambda p: True, where=""):
        return [pick_one(n, bootstrap, among, where) for n in names]

    def describe(line, hits):
        odds = (lu.match_odds(line, week.rival, week.points, HIT_COST * hits, captain_multiplier)
                if week.rival else None)
        total = (sum(week.points[p] for p in line.starters)
                 + (captain_multiplier - 1) * week.points[line.captain] - HIT_COST * hits)
        return {"formation": line.formation(position), "starters": [tell(p) for p in line.starters],
                "captain": tell(line.captain), "vice": tell(line.vice),
                "projected_points": round(total, 1),
                "win_odds_percent": round(100 * odds.win, 1) if odds else None}

    def answer(work):
        try:
            return json.dumps(work(), ensure_ascii=False)
        except Rejected as e:
            raise ToolError(str(e)) from None

    @beta_tool
    def try_changes(start: list[str], bench: list[str], captain: str | None = None,
                    sell: list[str] | None = None, buy: list[str] | None = None) -> str:
        """Win odds and projected points of the user's lineup after some changes.

        Starts from the lineup the user sent in a screenshot or, if there is none, from the
        advised one. The result includes that starting point and the best lineup possible with
        the resulting squad. Transfers are applied first; a player bought takes the place of
        the one sold.

        Args:
            start: Bench players to move into the starting 11. Empty if none.
            bench: Starters to move to the bench, as many as in `start`. Empty if none.
            captain: New captain. Leave out to keep the current one.
            sell: Players to sell, in the same order as `buy`.
            buy: Players to buy, each in the position of the one sold.
        """
        def work():
            outs = find(sell or [], lambda p: p in squad, "no está en tu equipo.")
            ins = find(buy or [], lambda p: p not in squad, "ya está en tu equipo.")
            if len(outs) != len(ins) or any(position[a] != position[b]
                                            for a, b in zip(outs, ins)):
                raise Rejected("Cada venta necesita una compra de la misma posición.")
            moves = tuple(zip(outs, ins))
            result = {"starting_point": describe(base, advice.pending_hits)}
            paid = 0 if advice.active_chip == "wildcard" else max(0, len(moves) - advice.free)
            hits = advice.pending_hits + paid
            if moves:
                owned = planner.apply(squad, moves)
                money = market.cash_after(moves)
                crowded = {clubs[market.club[p]] for p in owned
                           if sum(market.club[q] == market.club[p] for q in owned) > 3}
                before = planner.evaluate(squad, (), advice.weeks, market, advice.pending_hits)
                after = planner.evaluate(squad, moves, advice.weeks, market, hits)
                result["transfers"] = {
                    "possible": money >= 0 and not crowded, "money_left_millions": money / 10,
                    "over_three_players_from": sorted(crowded),
                    "extra_hit_points": HIT_COST * paid,
                    "projected_gain_next_gameweeks": round(after.points - before.points, 1),
                    "gameweeks_counted": len(advice.weeks)}
            starters, rest = (planner.apply(g, moves) for g in (base.starters, base.bench))
            entering = find(start, lambda p: p in rest, "no está en el banco.")
            leaving = find(bench, lambda p: p in starters, "no es titular.")
            eleven = [p for p in starters if p not in leaving] + entering
            if not lu.is_valid(eleven, position):
                raise Rejected("Esa formación no es válida: hacen falta 1 arquero, 3 a 5 "
                               "defensores, 2 a 5 mediocampistas y 1 a 3 delanteros.")
            swap = dict(moves)
            leader = (find([captain], lambda p: p in eleven, "no es titular.")[0] if captain
                      else swap.get(base.captain, base.captain))
            ranked = sorted(eleven, key=lambda p: -week.points[p])
            if leader not in eleven:
                leader = ranked[0]
            vice = swap.get(base.vice, base.vice)
            if vice not in eleven or vice == leader:
                vice = next(p for p in ranked if p != leader)
            subs = [p for p in rest if p not in entering] + leaving
            result["with_changes"] = describe(lu.Lineup(eleven, subs, leader, vice), hits)
            result["best_with_this_squad"] = describe(
                lu.best_lineup(starters + rest, position, week.points, week.rival), hits)
            return result
        return answer(work)

    @beta_tool
    def player_details(names: list[str]) -> str:
        """Projection, form at home and away, fixtures, price and news of some players.

        Args:
            names: Players as FPL shows them, such as "Haaland" or "Silva (BOU)".
        """
        def work():
            rows = []
            for p in find(names):
                x, raw, split = projections[p], players[p], advice.splits.get(p)
                rows.append({
                    "player": tell(p), "position": POSITION_NAMES[position[p] - 1],
                    "price_millions": raw["now_cost"] / 10,
                    "in_user_squad": p in squad,
                    "in_rival_lineup": bool(week.rival and p in week.rival.starters),
                    "next_fixtures": [{"rival": clubs[c], "home": h, "fdr": f}
                                      for c, h, f in x.fixtures],
                    "projected_points": {f"gameweek_{w.gameweek}": round(w.points[p], 1)
                                         for w in advice.weeks},
                    "expected_minutes": round(x.minutes),
                    "chance_of_playing_percent": round(100 * x.availability),
                    "news": raw.get("news") or None,
                    "season_points": raw.get("total_points"), "recent_form": raw.get("form"),
                    "home_and_away": {
                        "home" if home else "away": {
                            "matches": s.matches, "points_per_match": round(s.average, 1),
                            "xg_plus_xa_per_90": round(s.xgi90, 2)}
                        for home, s in split.items()} if split else None,
                    "clear_home_or_away_difference": bool(
                        split and venue.notable(split) is not None)})
            return rows
        return answer(work)

    @beta_tool
    def find_replacements(position_name: str, max_price: float | None = None,
                          club: str | None = None) -> str:
        """The players outside the user's squad with the best projections in one position.

        Args:
            position_name: One of "GKP", "DEF", "MID" or "FWD".
            max_price: Highest price, in millions. Leave out for no limit.
            club: Only players from this club. Leave out for all clubs.
        """
        def work():
            if position_name not in POSITION_NAMES:
                raise Rejected("La posición tiene que ser GKP, DEF, MID o FWD.")
            wanted = POSITION_NAMES.index(position_name) + 1
            only = find_clubs(club, bootstrap) if club else set()
            if club and not only:
                raise Rejected(f"{club}: no encontré a ese club.")
            pool = [p for p in market.buyable if position[p] == wanted and p not in squad
                    and (max_price is None or market.price[p] <= round(max_price * 10))
                    and (not only or market.club[p] in only)]
            pool.sort(key=lambda p: -advice.outlook[p])
            return [{"player": tell(p), "price_millions": market.price[p] / 10,
                     "projected_next_gameweek": round(week.points[p], 1),
                     "projected_all_gameweeks": round(advice.outlook[p], 1),
                     "gameweeks_counted": len(advice.weeks)} for p in pool[:8]]
        return answer(work)

    return [try_changes, player_details, find_replacements]


def reply(question, turns, advice, projections, bootstrap, message, budget):
    """`turns` are earlier (question, answer) pairs; `message` is the current advice, as sent."""
    history = [{"role": role, "content": text} for turn in turns
               for role, text in zip(("user", "assistant"), turn)]
    context = f"{SYSTEM}\n\nCurrent advice:\n{plain(message)}"
    return claude.converse(context, [*history, {"role": "user", "content": question}],
                           build_tools(advice, projections, bootstrap), budget)
