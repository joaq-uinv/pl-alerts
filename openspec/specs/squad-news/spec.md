# Squad news

## Purpose
Tell the user when a player of their squad or of their rival's may not play, as soon as public data
says so.

## Requirements

### Requirement: News is told once
The system SHALL check both squads hourly and write only when a player's injury, suspension, doubt or
chance of playing changed since the last message. A recovery is also news.

#### Scenario: A player gets hurt
- **WHEN** FPL changes the state of a player in either squad
- **THEN** the user gets one message about it, with the reason in Spanish
- Test: `tests/test_news.py::test_tells_once_when_a_player_gets_hurt`

#### Scenario: A player recovers
- **WHEN** a player with news is available again
- **THEN** the user is told
- Test: `tests/test_news.py::test_tells_when_a_player_recovers`

#### Scenario: A player is new to the squad
- **WHEN** a player joins a squad, or the check runs for the first time
- **THEN** the system takes note of their injuries and doubts and sends nothing about them
- Test: `tests/test_news.py::test_a_player_just_bought_is_not_news`

#### Scenario: The new squads are not public yet
- **WHEN** a deadline just passed and FPL does not show the squads
- **THEN** nothing is sent and the next run tries again
- Test: `tests/test_news.py::test_waits_while_the_new_gameweek_has_no_picks`

### Requirement: Risks FPL does not show as an absence
The system SHALL also warn when the next yellow card means a ban, and when a player on loan cannot face
their own club.

#### Scenario: One booking from a ban
- **WHEN** a player becomes one yellow card away from a ban
- **THEN** it is news, but the risk going away is not
- Test: `tests/test_news.py::test_one_yellow_from_a_ban_is_news_but_serving_it_is_not`

#### Scenario: A loanee faces their club
- **WHEN** a player on loan cannot face the club that loaned them
- **THEN** the news shows them as out, although FPL says available
- Test: `tests/test_news.py::test_a_loanee_facing_their_club_cannot_play`

### Requirement: Forecast from the Premier League
The system SHALL quote, in Spanish, the sentences of the Premier League's predicted line-ups article
that name a player of either squad, once per player unless they change. This also applies to a player who
just joined a squad. It SHALL say that it is an opinion.
The projections and the advice SHALL NOT use it.

#### Scenario: The article names a player
- **WHEN** the gameweek's article talks about a player of either squad
- **THEN** the sentences are sent once, with a link to the article
- Test: `tests/test_news.py::test_tells_once_what_the_article_says`

#### Scenario: Someone else with the same name
- **WHEN** the article names a coach or a rival who shares a name with the player
- **THEN** that sentence is not quoted
- Test: `tests/test_predicted.py::test_does_not_confuse_people_who_share_a_name`

#### Scenario: The article cannot be read
- **WHEN** the site fails or changed its format
- **THEN** FPL's news goes out without the forecast
- Test: `tests/test_news.py::test_an_unreadable_article_does_not_stop_the_news`

#### Scenario: The translation is not ready
- **WHEN** the site still serves the article in English
- **THEN** the system waits for the Spanish text
- Test: `tests/test_predicted.py::test_waits_for_the_translation`

### Requirement: News on request
`/noticias` SHALL show the current state of both squads, and count as told. With a club, it SHALL show
the news of that club's whole squad, cut to fit in one message, and not count as told.

#### Scenario: The user asks before the hourly check
- **WHEN** `/noticias` shows a change that had not been told
- **THEN** the hourly check does not repeat it
- Test: `tests/test_bot.py::test_noticias_is_not_repeated_by_the_hourly_check`

#### Scenario: News of one club
- **WHEN** the user writes `/noticias` and a club
- **THEN** the answer lists the players with news at that club, the least available first, and how much of its attack they account for
- Test: `tests/test_news.py::test_one_club_lists_its_whole_squad`
