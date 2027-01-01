# Data files

Workflows write and commit these files. Identifiers are FPL's, and FPL gives clubs and players new ones
each season.

## State, in the root

| File | Holds | Written by | Valid |
| --- | --- | --- | --- |
| `state.json` | Last gameweek whose summary was sent | `alerts.py` | The season |
| `advisor_state.json` | Last notice sent, and what it said, to detect important changes | `advisor.py`, `/consejo`, `/hice` | Until the deadline |
| `news_state.json` | What was last told about each player, and the forecast quoted | `news.py`, `/noticias` | Players who left the squad and forecasts, until the deadline |
| `pending.json` | Transfers and chip the user says they already played | `/hice`, `/deshacer`, a confirmed screenshot of the user's team | Until the deadline |
| `captures.json` | Confirmed lineups, `mine` and `rival`. It appears with the first one | A confirmed screenshot, `/deshacer` | Until the deadline |
| `bot_state.json` | Last message answered, Claude's cost this month, the screenshot waiting for an answer and the recent conversation | `bot.py` | Each part has its own limit |
| `advice_log.json` | The last advice before each deadline, and later its outcome | `advisor.py`, `/consejo`, `/hice`, `review.py` | The season |

Once its deadline or season is over, that content counts as empty; nothing needs to clean it. What
`news_state.json` says about current players goes on to the next gameweek.
`config.json` and `preferences.json` are settings, written by people.

## Club data, in `data/`

`clubstats.py` writes them hourly, only when something changed, with the time in `changed`. The charts
read them from the `main` branch, so a change of shape must keep the published page working until the
worker is deployed again. They hold only public data about clubs, nothing about the user.

**`data/goals.json`**, up to the last confirmed gameweek
- `clubs`: `id`, `name`, `short`. `names`: player id to name. Everything else refers to those ids.
- `matches`: `gameweek`, `kickoff`, `home`, `away`, `score`, and `goals` for each side in order, with
  `player`, `kind` (`goal`, `penalty`, `own`), `minute` and `assist` (`null` if there was none). Time
  added to a half goes in `added`: 45+2 is `"minute": 45, "added": 2`.
  An own goal is listed under the side that benefits.
- `complete` is false when the detail could not be read. Then goals have no order, `minute` or `assist`.
- `fpl_assists`: who got an FPL assist, one entry each. They are more than the official ones.
- `xg`: expected goals by club and gameweek.
- `players`: goals, FPL assists and minutes at home and away for their current club.

**`data/players.json`**, up to the same gameweek. It is apart because only one view needs it.
- `season`, `gameweek` and `clubs`, as in `goals.json`.
- `players`: everyone who played, with `name`, current `club`, `verdict` (where the player does better,
  in the words of the chat) and `expected`, expected goals plus assists by gameweek, without the zeros.
- `matches` in each player: `[gameweek, rival, 1 at home or 0 away, goals, FPL assists, minutes]`. They
  include the ones for an earlier club, as in `/jugador`. FPL's match lists miss some short appearances.
  Those keep the side saved before, and the first time they use the player's current club.
- `left` is true for a player who is no longer at the club. The page lists them only when asked for them.

**`data/news.json`**, for the next gameweek
- `season`, `gameweek` and `deadline`. Until a new season's first gameweek ends, `goals.json` is still the previous one's.
- `clubs`: `involved`, the squad's goals and FPL assists, and `players` with news: `name`, FPL's
  `status` (such as `i` injured, `s` suspended, `d` in doubt or `a` available), `chance` of playing, `text` in Spanish, `booked` if the next yellow card means a ban, `involved` and the club's `link`.
