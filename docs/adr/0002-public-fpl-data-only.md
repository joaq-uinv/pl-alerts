# Only public FPL data, without a login

FPL has no official way to grant access, so reading the user's private team would mean storing their
password or session. The project uses only what anyone can read.

football-data.org was the alternative for the stats: it needs a key and may leave out who assisted
without scoring.

**Consequences**
- Transfers made for the next gameweek are invisible. The user records them with `/hice` or a screenshot.
- Free transfers and selling prices are rebuilt from public history.
- The bot can never change the team in FPL.
