# Design: Premier League alerts

**Purpose:** get a Telegram summary at the end of each gameweek, without running a server.

**Message:** season-to-date top 5 for teams with most goals scored, teams with most goals
conceded, goals, assists and G+A. In parentheses, what was added in that gameweek.

**Rules**
- Notify when FPL marks the gameweek as `finished` and `data_checked`.
- `state.json` stores the last notified gameweek. If several were missed, only the latest is sent.
- Everything is computed from matches finished up to that gameweek, so a match from the
  next gameweek never leaks into the summary.
- A postponed match counts in the gameweek FPL reassigns it to.
- State is saved only if the message was sent successfully.

**Approaches considered**
- FPL + Telegram + GitHub Actions (chosen): free, no data API key.
- football-data.org: needs a key; may omit assisters with no goals.
- WhatsApp: requires a business account and approved templates.

**Out of scope:** other channels, other leagues, live alerts.

# Design: H2H advisor

**Purpose:** raise the user's chance of winning each H2H match and, over the season, the league.

**Decisions**
- Public data only: no FPL login or session is stored. Pending transfers are recorded by hand.
- Player points come from a transparent formula: expected minutes, xG, xA, clean sheets, bonus,
  saves and defensive points, adjusted by FDR, venue and availability.
- The formula is only used because it beat recent form in `backtest.py`.
- The lineup maximizes the odds of winning the match, not the points total.
- The rival is assumed to repeat their last lineup, minus unavailable players.
- Notices: about 48 h, 24 h and, only on important changes, 3 h before the deadline.

**Backtest, gameweeks 6-16 of 2026-27, 10 league managers**
- 56.2 points per lineup, against 53.1 using recent form and 54.6 for the managers' own picks.
- Choosing by win odds instead of points made almost no difference (53.5% against 53.2%).
- Limits: only 11 gameweeks, no past injury news, and FDR as rated today.

**Transfers and chips**
- Transfers maximize win odds over five gameweeks against the scheduled rivals, weighted
  1, 0.8, 0.65, 0.5 and 0.4. At most three per gameweek and one hit.
- A hit is only suggested if it raises this gameweek's win odds after the four points.
- Free transfers and selling prices are rebuilt from public history. The free transfer count
  reproduced all 141 hit costs checked in the league.
- Triple Captain goes to the gameweek where it adds the most win odds before it expires.
- The Wildcard notice sizes the gain of a rebuilt squad; it does not propose the squad.

**Transfer backtest, 67 squads starting in gameweeks 6-12, five gameweeks each**
- One advised transfer: +8.8 real points, against +3.2 when buying on recent form.
- Two: +15.4. Wildcard: +49.6.
- Limits: the comparison is with leaving the squad untouched, the cases overlap, past injury
  news is missing, and hits, win-odds weighting and chip timing were not tested.

**Pending transfers and review**
- `pending.json` holds what the user recorded for one deadline; impossible entries are rejected.
- The last advice before each deadline is kept in `advice_log.json`.
- The review separates the lineup choice from the full advice (transfers, hits, Triple Captain).
  The scoring reproduced 160 of 160 official gameweek scores.

**Venue splits**
- The projections already include a general home advantage. Adding each player's own split
  scored 55.6 to 56.0 points per lineup in gameweeks 6-16, against 56.2 without it.
- So it is only shown when a player is at least twice as dangerous (xG+xA per 90, with 360+
  minutes at each venue) at the other venue.
- The review measures the version with splits every gameweek, on the league's squads. Turn it on
  only if it proves better.

**Stages**
1. Lineup, captain, bench and rival (done).
2. Triple Captain timing, Wildcard notice, transfers and preferences (done).
3. Form for pending transfers, and a review of the advice after each gameweek (done).
4. Venue splits and a bot that reads screenshots and answers questions (done).

# Design: Telegram bot

**Purpose:** let the user show their real team and ask about it, without a server to maintain.

**Flow:** Telegram → Cloudflare worker → `bot.yml` → `bot.py` → Telegram.

**Decisions**
- The worker only checks who is writing and starts the workflow. It holds a GitHub token limited
  to Actions on this repository, and never sees the Telegram token.
- The worker also starts the hourly check, because GitHub skipped most scheduled runs. It needs no
  new service or secret, and a repeated run sends nothing twice.
- Only the configured chat gets answers, and requests need a secret renewed at each setup.
- Claude reads screenshots and writes answers. Projections, odds and prices come from the code,
  through tools, and nothing read from an image is saved until the user confirms it.
- A confirmed lineup of the user also replaces the transfers recorded by hand.
- A confirmed rival lineup replaces the estimate. The odds keep the spread for an unknown rival,
  because they can still change it until the deadline.
- All workflows share one queue, so messages are answered in order and none is dropped.
- State lives in `bot_state.json` and `captures.json`, committed like the rest.

- Lineups are drawn with Pillow on the runner, with the shirts FPL serves. If a picture cannot be
  drawn or sent, the text spells out the lineups instead, so the advice always arrives.
- `/hice` replaced the GitHub form for pending transfers: it is free and needs no other page.
- Injury news comes from FPL: it is free, needs no login, and links the club's article.
- Likely rotation comes from the Premier League's weekly predicted line-ups article, in Spanish. The
  bot finds it through the site's sitemap and quotes the sentences that name a player. If the site
  changes, the FPL news still goes out. It is an opinion, so the projections do not use it.
- `/probar` and the chat share `whatif.py`, so both give the same numbers.
- `/goles` and `/noticias` take a club. An unclear name is answered with the clubs it could be.
  Asking about a club does not count as having told its news, so the hourly check still sends it.
- `/jugador` takes a player, by FPL's name or by first and last name. It reads the player's own match
  history, so unlike `/goles` it also counts matches for an earlier Premier League club.

**Out of scope:** changing the team in FPL, voice messages, Bench Boost and Free Hit for the user.

# Design: club data

**Purpose:** every club's goals, news and players in three files that charts can read without waiting for a
workflow. `clubstats.py` writes them hourly, and only when something changed.

**`data/goals.json`**, up to the last confirmed gameweek
- `clubs`: `id`, `name`, `short`. `names`: player id to name. Everything else refers to those ids.
- `matches`: `gameweek`, `kickoff`, `home`, `away`, `score`, and `goals` for each side in order, with
  `player`, `kind` (`goal`, `penalty`, `own`), `minute` and `assist` (`null` if there was none). Time added to
  a half goes in `added`: 45+2 is `"minute": 45, "added": 2`.
  An own goal is listed under the side that benefits.
- `complete` is false when the detail could not be read. Then goals have no order, `minute` or `assist`.
- `fpl_assists`: who got an FPL assist, one entry each. They are more than the official ones.
- `xg`: expected goals by club and gameweek.
- `players`: goals, FPL assists and minutes at home and away for their current club.

**`data/players.json`**, up to the same gameweek. It is apart because only one view needs it.
- `season`, `gameweek` and `clubs`, as in `goals.json`.
- `players`: everyone who played, with `name`, current `club`, `verdict` (where the player does better,
  in the words of the chat) and `expected`, expected goals plus assists by gameweek, without the zeros.
- `matches` in each player: `[gameweek, rival, 1 at home or 0 away, goals, FPL assists, minutes]`. They include
  the ones for an earlier club, as in `/jugador`. FPL's match lists miss some short appearances. Those keep the
  side saved before, and the first time they use the player's current club.
- `left` is true for a player who is no longer at the club. The page lists him only when asked for him.

**`data/news.json`**, for the next gameweek
- `season`: until a new season's first gameweek ends, `goals.json` is still the previous one's.
- `clubs`: `involved`, the squad's goals and FPL assists, and `players` with news: `chance` of
  playing, `text` in Spanish, `booked` if the next yellow card means a ban, `involved` and the club's `link`.

**Decisions**
- FPL does not say which assist goes with which goal. The data behind the Premier League's site
  does, with the minute. It is undocumented, so a match that cannot be read, or whose goals do not
  add up to the score, falls back to FPL's scorers.
- In gameweeks 1-16 of 2026-27 the two agreed on all 160 scores and on all scorers but one. The site
  gives 308 assists and FPL 405.
- Only clubs' public data is written, nothing about the user's squad.

# Design: charts

**Purpose:** show a club's goals and news as charts, starting with its season on a 3D pitch.

**Flow:** the bot's button → `/estadisticas/` on the Cloudflare worker → `data/*.json` read
from this public repository. `?equipo=<club id>&ver=goles|noticias|jugador` says what to open, and
`&jugador=<player id>` which player.

**Files**, in `worker/public/estadisticas/`
- `model.js`: turns the data into what each chart shows. It has no page code, so Node tests it.
- `scene.js`: the pitch, with three.js. `charts.js`: the flat charts and their tables.
- `app.js`: loads the data, keeps the club, the view and the match, and talks to Telegram.

**Decisions**
- It opens inside Telegram instead of being a separate app: nothing to install, and the bot can open
  it at the right club. It is a plain page, so it works in any browser and could become a PWA.
- The commands still answer with the same text. The page adds to the chat; it does not replace it.
- The button next to the message box stays the list of commands. Telegram allows only one.
- Cloudflare serves the page on its own, so it does not use up the worker's requests. The webhook
  stays at `/`. The worker tells the bot its address, so there is nothing to configure.
- No build step: the browser runs the files as they are. three.js and the fonts are copied in, so
  the page does not depend on other sites, except Telegram's own script inside Telegram.
- Every chart has its numbers in a table. Without WebGL the matches are read one by one.
  Animations stop for people who ask their device for less motion.
- Anyone with the address can open it. It shows only public data about clubs.
