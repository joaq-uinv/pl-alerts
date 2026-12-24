"""What was advised before each deadline, and how it turned out."""
import json
from pathlib import Path

FILE = Path(__file__).with_name("advice_log.json")


def load(season):
    saved = json.loads(FILE.read_text()) if FILE.exists() else {}
    return saved if saved.get("season") == season else {"season": season, "gameweeks": {}}


def save(log):
    FILE.write_text(json.dumps(log, indent=1) + "\n")


def _line(line):
    return {"starters": line.starters, "bench": line.bench,
            "captain": line.captain, "vice": line.vice}


def record(season, advice):
    """Keep the latest advice for the gameweek; the last one before the deadline stays."""
    log = load(season)
    plan = advice.plan
    log["gameweeks"][str(advice.gameweek)] = {
        "lineup": _line(advice.mine),
        "win": round(advice.odds.win, 3) if advice.odds else None,
        "full": _line(advice.plan_lineup or advice.mine),
        "moves": [list(m) for m in plan.moves] if plan else [],
        "hits": plan.hits if plan else 0,
        "chip": next((c.chip for c in advice.chips if c.play_in == advice.gameweek), None),
        "active_chip": advice.active_chip,
    }
    save(log)
