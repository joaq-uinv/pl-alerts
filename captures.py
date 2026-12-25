"""Lineups read from screenshots and confirmed by the user, for one deadline."""
import json
from pathlib import Path

from lineup import Lineup

FILE = Path(__file__).with_name("captures.json")


def load(deadline):
    """{"deadline": ..., "mine": {...}, "rival": {...}}; both lineups are optional."""
    saved = json.loads(FILE.read_text()) if FILE.exists() else {}
    return saved if saved.get("deadline") == deadline else {"deadline": deadline}


def save(deadline, owner, line, at):
    state = load(deadline)
    state[owner] = {"starters": line.starters, "bench": line.bench, "captain": line.captain,
                    "vice": line.vice, "chip": line.chip, "at": at.isoformat()}
    FILE.write_text(json.dumps(state) + "\n")


def forget(deadline, owner):
    state = load(deadline)
    if state.pop(owner, None):
        FILE.write_text(json.dumps(state) + "\n")


def lineup(entry):
    return Lineup(**{k: entry[k] for k in ("starters", "bench", "captain", "vice", "chip")})
