"""Money and free transfers, rebuilt from public data because FPL only shows them logged in."""

from lineup import HIT_COST  # noqa: F401  (re-exported)

MAX_FREE_TRANSFERS = 5


def free_transfers(weeks, chips):
    """Free transfers available for the gameweek after the last one in `weeks`.

    `weeks` is the manager's history ({event, event_transfers}); `chips` maps gameweek to chip.
    """
    free = 1
    for week in sorted(weeks, key=lambda w: w["event"])[1:]:
        if chips.get(week["event"]) in ("wildcard", "freehit"):
            continue
        free = min(MAX_FREE_TRANSFERS, max(0, free - week["event_transfers"]) + 1)
    return free


def purchase_prices(squad, players, transfers, chips):
    """What the manager paid for each player, in tenths of a million."""
    paid = {}
    for t in sorted(transfers, key=lambda t: t["time"]):
        if chips.get(t["event"]) != "freehit":
            paid[t["element_in"]] = t["element_in_cost"]
    return {p: paid.get(p, players[p]["now_cost"] - players[p]["cost_change_start"])
            for p in squad}


def selling_price(paid, now):
    """FPL keeps half of any profit, rounded down in the game's favour."""
    return paid + (now - paid) // 2 if now > paid else now
