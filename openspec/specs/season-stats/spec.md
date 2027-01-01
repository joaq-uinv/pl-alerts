# Season stats

## Purpose
Show who scores and concedes in the Premier League, at home and away: a summary when each gameweek
ends, and answers about one club or player at any time.

## Requirements

### Requirement: Summary when a gameweek ends
The system SHALL send a summary once per gameweek, when FPL marks it as finished and its data as
confirmed. If several were missed, it SHALL send only the latest.

#### Scenario: Data is not confirmed yet
- **WHEN** the matches ended but FPL has not confirmed the data
- **THEN** the summary waits
- Test: `tests/test_alerts.py::test_latest_gameweek_requires_confirmed_data`

#### Scenario: The summary was already sent
- **WHEN** a later run finds the same gameweek
- **THEN** it sends nothing, unless it is forced
- Test: `tests/test_alerts.py::test_notifies_only_once_unless_forced`

#### Scenario: Telegram rejects the message
- **WHEN** the summary cannot be sent
- **THEN** it is not recorded as sent, and the next run sends all of it
- Test: `tests/test_alerts.py::test_failed_send_does_not_save_state`

### Requirement: What the summary shows
The summary SHALL show the five clubs that scored most and the five that conceded most, each with its
last match, its record at home and away and its three main players, and the top five players by goals,
assists and both. Totals cover the season up to that gameweek, with the gameweek's share in parentheses.

#### Scenario: A match of the next gameweek was already played
- **WHEN** there are results after the gameweek of the summary
- **THEN** they do not count
- Test: `tests/test_alerts.py::test_accumulates_up_to_gameweek_and_separates_its_own_share`

#### Scenario: A tie in the last place
- **WHEN** others have the same total as the last one listed
- **THEN** the summary says how many were left out
- Test: `tests/test_alerts.py::test_ranking_shares_positions_and_reports_ties_cut_off`

### Requirement: Where a club or a player does better
The system SHALL compare clubs by league points per match and players by goals plus assists per 90
minutes. It SHALL NOT name a better venue when the difference is small or a player has few minutes at
either one.

#### Scenario: Few minutes at one venue
- **WHEN** a player has too few minutes at home or away
- **THEN** the message says so instead of naming a better venue
- Test: `tests/test_clubs.py::test_a_player_needs_minutes_at_both_venues_and_a_clear_gap`

### Requirement: The summary on request
`/goles` SHALL send the latest summary, and with a club, that club's season.

#### Scenario: Without a club
- **WHEN** the user writes `/goles`
- **THEN** the answer equals the summary of the last confirmed gameweek
- Test: `tests/test_bot.py::test_goles_sends_the_same_summary_as_the_end_of_the_gameweek`

#### Scenario: One club
- **WHEN** the user writes `/goles` and a club
- **THEN** the answer has its totals and positions, last five matches, record by venue and main players
- Test: `tests/test_clubs.py::test_one_club_shows_its_own_season`

### Requirement: One player's season
`/jugador` SHALL show a player's goals and assists at home and away and their last five matches. It
counts every Premier League club of the season, while `/goles` counts only the current one.

#### Scenario: A player who played
- **WHEN** the user writes `/jugador` and a name
- **THEN** the answer splits goals and assists by venue, as FPL counts them
- Test: `tests/test_players.py::test_splits_goals_and_assists_by_venue`

#### Scenario: A player who changed clubs
- **WHEN** a player scored for an earlier club
- **THEN** `/goles` does not count those goals for the current club
- Test: `tests/test_clubs.py::test_player_goals_count_only_for_the_current_club`
