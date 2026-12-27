# Premier League Alerts

Helps one FPL manager follow the Premier League and win their head-to-head league.

## Language

**Gameweek**:
A numbered round of the season, as FPL defines it. A postponed match belongs to the gameweek FPL reassigns it to.
_Avoid_: Round, matchday, fecha

**Deadline**:
The moment a gameweek's squads lock. Rival squads for that gameweek are unknown before it.
_Avoid_: Cutoff, closing time

**Manager**:
A person who owns an FPL squad. "The user" is the manager this project advises.
_Avoid_: Player, entry, team

**Player**:
A real Premier League footballer who can be picked in a squad.
_Avoid_: Element, asset

**Club**:
A real Premier League team.
_Avoid_: Team

**Squad**:
The 15 players a manager owns.
_Avoid_: Team, roster

**Lineup**:
The 11 starters, captain, vice-captain and bench order chosen from a squad for one gameweek.
_Avoid_: Formation, team

**H2H match**:
A gameweek contest between two managers in the league. The higher gameweek score, after hits, wins 3 league points.
_Avoid_: Fixture, game

**Fixture**:
A real match between two clubs.
_Avoid_: H2H match

**Rival**:
The manager the user faces in a given gameweek's H2H match.
_Avoid_: Opponent

**Estimated rival lineup**:
A guess at the rival's lineup made before the deadline, from their last known permanent squad.
_Avoid_: Rival lineup (that one is only known after the deadline)

**Confirmed lineup**:
A lineup read from a screenshot and approved by the user, valid until the deadline.
_Avoid_: Capture, screenshot (those are the image)

**Venue split**:
A player's record at home against their record away. Information only.
_Avoid_: Home form, home/away factor

**FDR**:
FPL's difficulty rating for a club in a fixture. A player has none of their own; they take their club's.
_Avoid_: Player difficulty

**Hit**:
Points deducted for making more transfers than the free ones available.
_Avoid_: Penalty

**Charts**:
The page with a club's goals and news that the bot opens inside Telegram.
_Avoid_: Dashboard, mini app, PWA

**Win probability**:
The estimated chance that the user's score beats the rival's in an H2H match. Recommendations aim to raise this, not the points total.
_Avoid_: Expected points
