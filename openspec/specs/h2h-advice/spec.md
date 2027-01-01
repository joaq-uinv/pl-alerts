# H2H advice

## Purpose
Before each deadline, tell the user which lineup, captain and bench order give the best odds against
that gameweek's rival, and why.

## Requirements

### Requirement: Notices before the deadline
The system SHALL send the advice once about 48 hours and once about 24 hours before the deadline, and
SHALL send a last one about 3 hours before only if something important changed. Important means the
starters, the captain, the suggested transfers or chips, or the availability of a player involved.

#### Scenario: A notice is due
- **WHEN** a run finds that the next notice has not been sent
- **THEN** it sends the advice, and later runs do not repeat that notice
- Test: `tests/test_advisor.py::test_due_slot`

#### Scenario: Nothing changed in the last hours
- **WHEN** the last notice is due and the advice is the same as the user last saw
- **THEN** nothing is sent
- Test: `tests/test_advisor.py::test_final_notice_only_when_something_changed`

#### Scenario: A late injury
- **WHEN** the last notice is due and a player involved got injured
- **THEN** the advice is sent with a warning of a last-minute change
- Test: `tests/test_advisor.py::test_final_notice_warns_about_new_injury`

#### Scenario: The user asked for the advice in between
- **WHEN** the user already saw the current advice through the bot
- **THEN** the last notice does not present it as a change
- Test: `tests/test_bot.py::test_advice_sent_by_the_bot_is_not_repeated_as_a_last_minute_change`

#### Scenario: Telegram rejects the message
- **WHEN** the advice cannot be sent
- **THEN** the notice is not recorded as sent, and the next run tries again
- Test: `tests/test_advisor.py::test_failed_send_is_retried`

### Requirement: Lineup with the best win odds
The system SHALL choose the valid lineup and captain with the best odds of winning the H2H match. In a
gameweek without a rival it SHALL choose the one with the most projected points.

#### Scenario: A gameweek without a rival
- **WHEN** the user has no H2H match
- **THEN** the lineup is valid and has the most projected points
- Test: `tests/test_lineup.py::test_best_lineup_is_valid_and_picks_top_scorers`

#### Scenario: Both managers have the same player
- **WHEN** a player is in both lineups with the same multiplier
- **THEN** that player does not change the odds
- Test: `tests/test_lineup.py::test_shared_players_cancel_out`

### Requirement: Estimated rival lineup
The system SHALL assume that the rival repeats their last lineup from a permanent squad, replacing
those who cannot play. A confirmed lineup of the rival SHALL replace the estimate until the deadline.

#### Scenario: A rival's starter is injured
- **WHEN** a starter or the captain of the rival's last lineup cannot play
- **THEN** the estimate uses their bench and another captain
- Test: `tests/test_lineup.py::test_rival_estimate_replaces_unavailable_starter_and_captain`

#### Scenario: The rival played a Free Hit
- **WHEN** the rival's last squad was a Free Hit
- **THEN** the estimate starts from the squad before it
- Test: `tests/test_lineup.py::test_free_hit_squad_is_skipped`

#### Scenario: The user confirmed the rival's lineup
- **WHEN** there is a confirmed lineup of the rival for this deadline
- **THEN** the odds use it, and it stops counting after the deadline
- Test: `tests/test_bot.py::test_rival_capture_changes_the_odds`

### Requirement: Projections from the past only
The system SHALL project a gameweek only from finished matches of earlier ones and from today's public
news and fixtures. It SHALL follow [the documented model](../../../docs/model.md).

#### Scenario: A match in progress
- **WHEN** a match has not finished or belongs to a later gameweek
- **THEN** it does not change the projections
- Test: `tests/test_projections.py::test_future_and_unfinished_matches_are_ignored`

#### Scenario: A club with no match or with two
- **WHEN** a club has no match in the gameweek, or has two
- **THEN** its players are expected to score nothing, or to play both
- Test: `tests/test_projections.py::test_blank_and_double_gameweeks`

#### Scenario: A player on loan faces their own club
- **WHEN** FPL marks a player as unable to face the club that loaned them
- **THEN** that match gives no expected points, although FPL shows the player as available
- Test: `tests/test_projections.py::test_a_loanee_scores_nothing_only_against_their_club`

### Requirement: The user's real squad
The system SHALL start from the squad of the last locked gameweek, or the one before if that was a Free
Hit, plus the transfers the user recorded.

#### Scenario: The user recorded a transfer
- **WHEN** there are transfers recorded for this deadline
- **THEN** the advice uses the resulting squad and lists those transfers
- Test: none

### Requirement: Pictures, with text as a fallback
The system SHALL send the lineups as pictures and the reasons as text. If the pictures cannot be drawn
or sent, the text SHALL include the lineups, so that the advice always arrives.

#### Scenario: Pictures fail
- **WHEN** the pictures cannot be sent
- **THEN** the text spells out the lineups
- Test: `tests/test_bot.py::test_consejo_sends_pictures_or_the_full_lists`

#### Scenario: Time of the deadline
- **WHEN** the advice shows the deadline
- **THEN** it uses the time zone set by the user
- Test: `tests/test_advisor.py::test_message_shows_rival_formation_and_local_time`

### Requirement: Home and away records are information
The advice SHALL mention a player's record by venue only when the difference is clear and the player is
about to play at the worse venue. The record SHALL NOT change the advice.

#### Scenario: A clear difference
- **WHEN** a player has enough minutes at both venues and is at least twice as dangerous at one of them
- **THEN** the difference counts as clear
- Test: `tests/test_venue.py::test_notable`
