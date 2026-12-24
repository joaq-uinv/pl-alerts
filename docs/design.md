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

**Stages**
1. Lineup, captain, bench and rival (done).
2. Triple Captain timing, Wildcard notice, transfers and preferences (done).
3. Form for pending transfers, and a review of the advice after each gameweek (done).
