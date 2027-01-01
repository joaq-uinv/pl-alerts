# The model and its evidence

How the advice gets its numbers, and what was measured before trusting it. The constants are in the
code; this page has what the code cannot say.

## Projections

`projections.py` turns public FPL data into expected points per player and gameweek: expected minutes,
xG, xA, clean sheets, bonus, saves, cards and defensive points, adjusted by FDR, venue and
availability. Recent gameweeks weigh more, and playing time forgets faster than quality. Everyone starts
near the average of their position, so a few good minutes do not make a star. Only gameweeks before the
projected one count.

## Odds and choices

- `lineup.py` treats the difference between both scores as a normal variable. Players on both sides
  with the same multiplier cancel out. Extra spread covers not knowing the rival's lineup, and it stays
  even with a confirmed one, because the rival can change it until the deadline.
- A draw counts as a third of a win.
- Transfers maximize win odds over five gameweeks against the scheduled rivals, weighted 1, 0.8, 0.65,
  0.5 and 0.4. Without a rival, one point counts as 2% of win odds.
- Free transfers and selling prices are rebuilt from public history, because FPL only shows them to
  the manager.

## Evidence

Measured on the 2026-27 season with squads of the league's 10 managers.

| Question | Result | Consequence |
| --- | --- | --- |
| Does the formula beat recent form? Gameweeks 6-16 | 56.2 points per lineup, against 53.1 with recent form and 54.6 for the managers' own picks | The formula is used |
| Is it better to choose by win odds than by points? | Almost no difference: 53.5% against 53.2% | Win odds are kept because winning is the goal |
| Do players' own home and away records help? | 55.6 to 56.0 points with them, 56.2 without | [ADR 7](adr/0007-venue-splits-inform-only.md): shown, not used |
| Do the suggested transfers pay? 67 squads starting in gameweeks 6-12, five gameweeks each | One: +8.8 real points, against +3.2 buying on recent form. Two: +15.4. Wildcard: +49.6 | Transfers are suggested |
| Are free transfers rebuilt well? | They reproduced all 141 hit costs checked | Trusted |
| Does `lineup.score` count like FPL? | 160 of 160 official gameweek scores | The review relies on it |
| Do FPL and the Premier League's site agree on goals? Gameweeks 1-16 | All 160 scores, and all scorers but one. 308 assists on the site, 405 in FPL | [ADR 8](adr/0008-goal-detail-from-the-premier-league-site.md) |

Limits: few gameweeks, no past injury news, and FDR as rated on the day of the test. The transfer test
compares with an untouched squad, and its cases overlap. Hits, the weights over gameweeks and the
timing of chips were not tested.

## Changing it

1. Download the data that `backtest.py` and `backtest_transfers.py` describe at the top.
2. Run the one that covers the change, before and after, on the same data.
3. Keep the change only if it scores better, and add the result to the table, also when it is worse.

`review.py` keeps measuring in production: every gameweek it compares the advice with what happened,
and the lineups with and without home and away records.
