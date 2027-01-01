# Claude assistant

## Purpose
Read screenshots of a team and answer free questions about the gameweek. It needs Claude credit, and
everything else works without it.

## Requirements

### Requirement: Nothing is saved without confirmation
The system SHALL show what it read in a screenshot and save it only after the user confirms it.

#### Scenario: The user confirms
- **WHEN** the user presses the button that accepts the reading
- **THEN** the lineup is saved for this deadline, and the answer says how it compares
- Test: `tests/test_bot.py::test_nothing_is_saved_until_confirmed`

#### Scenario: The user corrects it
- **WHEN** the user presses the button to correct, or a screenshot of the right screen could not be read well, and then
  writes what is wrong
- **THEN** the same image is read again with the correction, which wins over the image
- Test: `tests/test_bot.py::test_correction_is_read_with_the_same_image`

#### Scenario: The user writes without pressing a button
- **WHEN** a reading is waiting for its answer and the user writes a text
- **THEN** the text is taken as a question, and the reading stays as it was
- Test: none

#### Scenario: The screenshot was of another screen
- **WHEN** the image was not the screen to pick the team and the user then writes a text
- **THEN** the text is taken as a question, because no correction can fix that image
- Test: `tests/test_bot.py::test_text_is_a_question_when_no_correction_is_expected`

#### Scenario: The user writes much later
- **WHEN** more than half an hour passed since the correction was asked for
- **THEN** the text is taken as a question
- Test: `tests/test_bot.py::test_a_late_text_is_not_a_correction`

### Requirement: Only teams that make sense
The system SHALL reject, with the reason, a reading that is not a complete and valid team for a coming
gameweek.

#### Scenario: A screen of points or an incomplete team
- **WHEN** the image shows a past gameweek, misses players or has an invalid formation
- **THEN** nothing is saved and the user is told what to send
- Test: `tests/test_bot.py::test_rejects_what_cannot_be_right`

### Requirement: Whose team it is
The system SHALL follow the user's words about whose team it is and, without them, choose the manager
whose last squad matches best.

#### Scenario: The user says it is the rival's
- **WHEN** the user sends a screenshot with the word "rival"
- **THEN** it is read as the rival's lineup, with its chip
- Test: `tests/test_bot.py::test_the_users_words_decide_whose_team_it_is`

#### Scenario: The user's own team has new players
- **WHEN** the confirmed team differs from the last locked squad
- **THEN** the differences replace the transfers recorded by hand
- Test: `tests/test_bot.py::test_transfers_in_a_capture_replace_the_recorded_ones`

### Requirement: Numbers come from the code
Answers SHALL take every projection, probability, price and statistic from the advice or from a tool,
never from Claude's own estimate. The chat and `/probar` SHALL give the same numbers.

#### Scenario: What if I start another player
- **WHEN** the user asks about a change
- **THEN** the odds come from the same sums as `/probar`
- Test: `tests/test_bot.py::test_try_changes_compares_and_checks`

### Requirement: Monthly cap
The system SHALL add up the estimated cost of its calls and stop calling Claude for the rest of the
month when it reaches `monthly_budget_usd`. A call that started below the cap can end above it.

#### Scenario: The cap is reached
- **WHEN** the month's cost reaches the cap
- **THEN** the bot says so, and commands keep working
- Test: `tests/test_bot.py::test_monthly_budget`

### Requirement: Short memory
The system SHALL remember the last questions and answers for a few hours, so that the user can follow
up, and then start again.

#### Scenario: A follow-up question
- **WHEN** the user asks again within three hours
- **THEN** Claude sees up to six earlier exchanges
- Test: none
