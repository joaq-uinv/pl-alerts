# Club data

## Purpose
Keep every club's goals, news and players in files that the charts can read at once, without waiting
for a workflow. [data-files.md](../../../docs/data-files.md) describes their shape.

## Requirements

### Requirement: Files follow FPL
The system SHALL update the files hourly and rewrite one only when its content changed. Goals and
players go up to the last confirmed gameweek, and news is about the next one.

#### Scenario: Nothing changed
- **WHEN** a run finds the same data
- **THEN** the file stays as it was, with its time
- Test: `tests/test_clubstats.py::test_files_change_only_with_their_content`

#### Scenario: FPL corrects a match
- **WHEN** FPL changes the scorers or assists of an old match
- **THEN** that match is read again
- Test: `tests/test_clubstats.py::test_a_match_fpl_corrected_is_read_again`

#### Scenario: Before the first gameweek ends
- **WHEN** no gameweek of the season has confirmed data
- **THEN** only the news is written
- Test: `tests/test_clubstats.py::test_before_the_first_gameweek_only_the_news`

### Requirement: Each goal with its detail, or none
The system SHALL give the minute, kind and assist of each goal from the Premier League's data. If a
match cannot be read there, or its goals do not add up to the score, it SHALL use FPL's scorers, mark
the match as incomplete and try again in later runs.

#### Scenario: The detail adds up
- **WHEN** the match can be read
- **THEN** its goals are in order with minute and assist
- Test: `tests/test_clubstats.py::test_goals_come_in_order_with_assist_and_minute`

#### Scenario: The detail does not add up
- **WHEN** the goals read do not match the score
- **THEN** the match has FPL's scorers and is marked as incomplete
- Test: `tests/test_clubstats.py::test_without_a_detail_that_adds_up_it_uses_fpls_scorers`

#### Scenario: A second reading fails
- **WHEN** a match that had its detail cannot be read again
- **THEN** the detail is kept
- Test: `tests/test_clubstats.py::test_a_failed_second_reading_keeps_the_detail`

#### Scenario: The site is slow
- **WHEN** reading the matches takes too long
- **THEN** the rest wait for the next run
- Test: `tests/test_clubstats.py::test_reading_matches_has_a_time_limit`

### Requirement: Past matches survive a transfer
A player's past matches SHALL keep the side they were played on when the player changes clubs.

#### Scenario: A player changes clubs
- **WHEN** a player with saved matches moves to another club
- **THEN** those matches stay as they were
- Test: `tests/test_clubstats.py::test_a_transfer_does_not_change_past_matches`

### Requirement: Only public data about clubs
The files SHALL NOT contain anything about the user, their squad or their rival.

#### Scenario: The files are published
- **WHEN** anyone reads them
- **THEN** they find only data of clubs and their players
- Test: none
