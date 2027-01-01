# Advice review

## Purpose
After each gameweek, compare the advice with what really happened, so that trust in it rests on
results.

## Requirements

### Requirement: One review per gameweek
The system SHALL send one review of each gameweek with advice, once FPL confirms its data. It compares
the user's real score and result with those of the last advice recorded before the deadline.

#### Scenario: The advice would have changed the result
- **WHEN** the advised lineup would have won a match the user lost
- **THEN** the review says so, and a second run sends nothing
- Test: `tests/test_review.py::test_review_is_sent_once_and_shows_a_changed_result`

#### Scenario: Advice is given
- **WHEN** a scheduled notice is sent
- **THEN** its lineup is recorded for the review
- Test: `tests/test_advisor.py::test_advice_is_logged_for_the_review`

#### Scenario: The user asks for newer advice
- **WHEN** the bot sends advice after an earlier one for the same gameweek
- **THEN** the newer one replaces it
- Test: none

### Requirement: Lineup and full advice apart
The review SHALL show separately what the choice of lineup and captain would have scored, and what the
whole advice would have, with its transfers, hits and Triple Captain. Scores SHALL follow FPL's rules
for substitutions, the vice-captain and chips. A Wildcard is left out, because no squad was proposed.

#### Scenario: A starter did not play
- **WHEN** an advised starter or the captain did not play
- **THEN** the bench and the vice-captain count as in FPL
- Test: `tests/test_review.py::test_score_substitutes_and_falls_back_to_vice`

### Requirement: Home and away records keep being measured
Each review SHALL measure, on the league's squads, the lineups with and without players' records by
venue, and show the average difference. This SHALL NOT change the advice.

#### Scenario: A review is sent
- **WHEN** there is at least one measure
- **THEN** the message shows the average difference per gameweek and that it does not change the advice
- Test: `tests/test_review.py::test_review_is_sent_once_and_shows_a_changed_result`
