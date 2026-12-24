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
