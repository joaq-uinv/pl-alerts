# Telegram bot

## Purpose
Let the user ask for anything from the chat, and tell the system what they already did in FPL.

## Requirements

### Requirement: Only the user's chat
The system SHALL answer only the configured chat, and only requests that carry Telegram's secret.

#### Scenario: A stranger writes
- **WHEN** a message comes from another chat, or a request has the wrong secret
- **THEN** nothing is started
- Test: `worker/worker.test.mjs` "ignores strangers and requests without the secret"

### Requirement: Every message gets one answer
The system SHALL answer each message once, in the order they arrive, also when something fails.

#### Scenario: Telegram delivers a message twice
- **WHEN** a message that was already answered arrives again
- **THEN** it is ignored
- Test: `tests/test_bot.py::test_repeated_delivery_is_ignored`

#### Scenario: An unexpected error
- **WHEN** the answer fails
- **THEN** the user is told, and the run fails so that it is seen on GitHub
- Test: `tests/test_bot.py::test_failures_reach_the_user_and_the_log`

#### Scenario: GitHub refuses to start
- **WHEN** the worker cannot start the workflow, for example because the token expired
- **THEN** the user gets the error code and the likely cause
- Test: `worker/worker.test.mjs` "tells the user when GitHub refuses or the message is not supported"

#### Scenario: Several messages in a row
- **WHEN** messages arrive faster than they are answered
- **THEN** they wait in one queue with the scheduled runs, and none is dropped
- Test: none

### Requirement: Commands work without Claude
`/consejo`, `/probar`, `/hice`, `/deshacer`, `/goles`, `/jugador`, `/noticias` and `/ayuda` SHALL NOT
call Claude. Any other command SHALL show the help.

#### Scenario: There is no credit
- **WHEN** the Claude account has no credit
- **THEN** every command works
- Test: none

### Requirement: Names as people write them
The system SHALL find players and clubs regardless of case and accents. In `/goles`, `/noticias` and
`/jugador` it SHALL also accept partial and full names. When a name is unclear, it SHALL list the
options instead of choosing.

#### Scenario: A club by its usual name
- **WHEN** the user writes "spurs", "man united" or part of a club's name
- **THEN** the club is found
- Test: `tests/test_names.py::test_finds_a_club_by_the_names_people_type`

#### Scenario: A name several players share
- **WHEN** the name could be more than one player
- **THEN** the answer lists them in a form that works if it is copied
- Test: `tests/test_names.py::test_says_which_players_it_could_be`

#### Scenario: The exact name belongs to someone who barely plays
- **WHEN** one word is the FPL name of a player, and part of the name of another with more minutes
- **THEN** the bot asks which one
- Test: `tests/test_names.py::test_a_short_name_does_not_hide_someone_who_plays_more`

### Requirement: Trying changes
`/probar` SHALL show how lineup swaps, transfers and a captain change the odds, and save nothing. The
player coming in goes first; one who is not in the squad counts as a transfer.

#### Scenario: A transfer
- **WHEN** the user tries a player from outside the squad
- **THEN** the answer has the odds before and after, the cost in points and the money left
- Test: `tests/test_bot.py::test_try_out_shows_odds_and_transfer_cost`

#### Scenario: A change that is not possible
- **WHEN** the lineup would be invalid or a name does not fit
- **THEN** the answer explains what is wrong
- Test: `tests/test_bot.py::test_try_out_explains_mistakes`

### Requirement: Recording what was done in FPL
`/hice` SHALL add transfers, Triple Captain or Wildcard already played, and answer with the new advice.
Records add up and expire at the deadline. `/deshacer` SHALL clear them, and the user's own confirmed
lineup, but not the rival's.

#### Scenario: Two records and a change of mind
- **WHEN** the user records transfers in two messages, and then writes `/deshacer`
- **THEN** both add up, and then the record is empty
- Test: `tests/test_bot.py::test_hice_adds_up_and_deshacer_clears`

#### Scenario: A chain of transfers
- **WHEN** the user buys a player and later replaces them
- **THEN** it counts as one transfer, or none if the first player is back
- Test: `tests/test_pending.py::test_merge_collapses_chains_and_reversals`

#### Scenario: An impossible record
- **WHEN** the positions differ, a name does not fit or a club would have four players
- **THEN** it is rejected with the reason
- Test: `tests/test_pending.py::test_rejects_with_a_clear_reason`

#### Scenario: The deadline passes
- **WHEN** a new gameweek starts
- **THEN** earlier records no longer count
- Test: `tests/test_pending.py::test_records_expire_with_the_deadline`

### Requirement: A button to the charts
Answers about goals, news and players SHALL have a button that opens the charts on what was asked, except for
a player who has not played.

#### Scenario: Goals of one club
- **WHEN** the user asks about a club
- **THEN** the button opens that club in the matching view
- Test: `tests/test_bot.py::test_goles_and_noticias_link_the_charts_of_that_club`
