# Charts

## Purpose
Show a club's goals and news, and a player's season, as charts that open inside Telegram.

## Requirements

### Requirement: Opens on what was asked
The page SHALL open on the club, view and player of its address, and let the user change them there.
Without a club in the address, it SHALL use the last one chosen on that device.

#### Scenario: From the bot's button
- **WHEN** the address has `equipo`, `ver` and `jugador`
- **THEN** the page opens there, also if the player now belongs to another club
- Test: none

### Requirement: Three views
The page SHALL have a view of a club's goals, match by match on a 3D pitch, one of its news, and one of
a player's season.

#### Scenario: A match on the pitch
- **WHEN** the user picks a match
- **THEN** each goal shows who scored and who assisted, or that nobody did; if the assist is not known, it says nothing
- Test: `worker/model.test.mjs` "each goal says who assisted, or why nobody did, or nothing if it is not known"

#### Scenario: News of a club
- **WHEN** the user opens the news
- **THEN** players are grouped as out, in doubt and one booking from a ban, and clubs are ranked by absences
- Test: `worker/model.test.mjs` "absences are out, in doubt or one booking from a ban, and rank the clubs"

#### Scenario: A player's season
- **WHEN** the user opens a player
- **THEN** goals and assists are split by venue and compared with what was expected
- Test: `worker/model.test.mjs` "a player's season splits by venue and adds up against what was expected"

### Requirement: Official and FPL assists are not mixed
The page SHALL say which count of assists it shows. On the pitch they are the official ones, with those
that only FPL counts listed apart.

#### Scenario: FPL counts an assist the site does not
- **WHEN** FPL gives an assist for winning a penalty
- **THEN** it is listed apart from the goals
- Test: `worker/model.test.mjs` "assists that only FPL counts are listed apart, and only when the official ones are known"

### Requirement: Readable for everyone
Every chart SHALL have its numbers in text or in a table. Without 3D support the matches SHALL be read
one by one, and animations SHALL stop for people who ask their device for less motion.

#### Scenario: A device without WebGL
- **WHEN** the pitch cannot be drawn
- **THEN** the page says so and the matches can be read with the arrows
- Test: none

### Requirement: Seasons are not mixed
The page SHALL NOT show last season's goals next to this season's news.

#### Scenario: Before the first gameweek ends
- **WHEN** the goals file is still last season's
- **THEN** its goals are not shown
- Test: `worker/model.test.mjs` "last season's goals do not go with this season's news"
