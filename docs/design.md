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
- Public data only: no FPL login or session is stored. Pending transfers are therefore unseen.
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

**Stages**
1. Lineup, captain, bench and rival (done).
2. Triple Captain timing, Wildcard notice, and transfers over 5 gameweeks with at most one hit
   and an editable preferences file.
3. Form for pending transfers, and a review of the advice after each gameweek.
