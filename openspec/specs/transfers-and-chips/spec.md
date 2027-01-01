# Transfers and chips

## Purpose
Suggest the transfers worth making over the next five gameweeks, and when to play Triple Captain and
Wildcard, within the user's money, free transfers and preferences.

## Requirements

### Requirement: Transfers that are worth it
The system SHALL suggest the transfers that most improve the win odds over five gameweeks, up to three
in a gameweek, and SHALL suggest none when the improvement is small.

#### Scenario: A clear upgrade and a trivial one
- **WHEN** a replacement improves the squad clearly, or barely
- **THEN** the first is suggested and the second is not
- Test: `tests/test_planner.py::test_recommends_a_clear_upgrade_and_ignores_a_trivial_one`

#### Scenario: Selling one player to afford another
- **WHEN** an upgrade is too expensive but a cheaper replacement elsewhere pays for it
- **THEN** both transfers can be suggested together
- Test: `tests/test_planner.py::test_downgrade_can_pay_for_an_upgrade`

### Requirement: Limits of the game and of the user
Suggestions SHALL respect the money available, three players per club, and the players and clubs the
user excluded in `preferences.json`.

#### Scenario: A player the user never sells
- **WHEN** the best plan would sell a player in `never_sell`, break the budget or the club limit
- **THEN** that plan is not suggested
- Test: `tests/test_planner.py::test_respects_budget_clubs_and_preferences`

#### Scenario: A preference with a typo
- **WHEN** a name in `preferences.json` matches nobody
- **THEN** the rest still apply, and that name is reported as unknown
- Test: `tests/test_advisor.py::test_preferences_match_names_and_report_typos`

### Requirement: Hits only when they pay now
The system SHALL suggest at most one hit per gameweek, and only if it raises this gameweek's win odds
after losing the four points. Hits the user already took count towards that limit.

#### Scenario: Two upgrades with one free transfer
- **WHEN** the second transfer costs a hit
- **THEN** it is suggested only if this gameweek's odds improve
- Test: `tests/test_planner.py::test_hit_only_when_it_raises_this_weeks_odds`

#### Scenario: The user already took a hit
- **WHEN** the recorded transfers already cost a hit
- **THEN** no other hit is suggested
- Test: `tests/test_planner.py::test_transfers_already_made_leave_no_room_for_another_hit`

### Requirement: Money and free transfers without a login
The system SHALL work out free transfers, purchase prices and selling prices from public history.

#### Scenario: Free transfers
- **WHEN** the history has gameweeks with transfers, chips or none
- **THEN** the free transfers left follow FPL's rules, up to five
- Test: `tests/test_planner.py::test_free_transfers`

#### Scenario: A player rose in price
- **WHEN** a player is worth more than the user paid
- **THEN** the selling price keeps half of the profit, rounded down
- Test: `tests/test_planner.py::test_selling_price_keeps_half_the_profit`

### Requirement: When to play a chip
The system SHALL suggest the gameweek for Triple Captain that adds the most win odds, and say when a
Wildcard is worth it, among the next five gameweeks and before each one expires. Without a deadline
near, it SHALL advise to keep a chip until the gain is large. Only one chip fits in a gameweek.

#### Scenario: Triple Captain is about to expire
- **WHEN** the chip expires within the gameweeks considered
- **THEN** the best gameweek before that is suggested, although the gain is small
- Test: `tests/test_planner.py::test_triple_captain_waits_for_best_week_before_expiry`

#### Scenario: Both chips are best in the same gameweek
- **WHEN** another chip already takes the gameweek
- **THEN** the Wildcard moves to the next one, or is not suggested if it expires before
- Test: `tests/test_planner.py::test_wildcard_never_shares_a_gameweek_with_another_chip`

### Requirement: Out of scope
The system SHALL NOT propose the squad for a Wildcard, and SHALL NOT advise on Bench Boost or Free Hit.

#### Scenario: A Wildcard is worth it
- **WHEN** the Wildcard is suggested
- **THEN** the message gives the points it would add, not a list of players
- Test: none
