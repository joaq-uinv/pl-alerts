# Premier League Alerts

At the end of each gameweek, sends the season-to-date top 5 via Telegram:
teams with most goals scored, teams with most goals conceded, goals, assists and G+A.

Before each deadline, the H2H advisor sends the lineup, captain and bench order that give the
best odds against that gameweek's rival, transfers worth making over the next five gameweeks,
when to play Triple Captain and Wildcard, and the rival's last lineup with a guess at the next.
Messages are in Spanish.

## Setup

1. In Telegram, message **@BotFather**, send `/newbot` and save the token.
2. Send any message to your new bot (otherwise it can't write to you).
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy the number in `"chat":{"id":...}`.
4. In this repo, go to **Settings → Secrets and variables → Actions** and create
   `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`. Never put the token in the code.
5. In **Actions → Premier League Alerts → Run workflow**, trigger the first run.

After that it runs on its own every 3 hours and notifies once per gameweek.

The **H2H Advisor** workflow runs hourly. It sends advice about 48 h and 24 h before the
deadline, and again about 3 h before if the lineup, captain or a player's availability changed.
Set the manager, league and time zone in `config.json`.

Transfers made for the next gameweek are not public. Record them in **Actions → Pending
Transfers → Run workflow** and the updated advice arrives by Telegram. Accents do not matter;
if two players share a name, write `Silva (BOU)`. Records add up and expire at the deadline.

Once a gameweek's data is confirmed, a review compares the advice with what really happened.

`preferences.json` limits the transfers it suggests. Write players as `"Name"` or
`"Name (CLUB)"`, as FPL shows them, and clubs by short or full name:

    {"never_sell": ["Haaland"], "never_buy": ["Silva (BOU)"], "avoid_clubs": ["TOT"]}

## Local usage

    python3 alerts.py --preview   # print the message without sending it
    python3 alerts.py --force     # send it even if already notified
    python3 advisor.py --preview  # print the advice without sending it
    python3 review.py --preview   # print the review without sending it
    python3 backtest.py DATA_DIR  # replay past gameweeks (see the file for the data it needs)
    python3 backtest_transfers.py DATA_DIR  # the same for transfers and Wildcard
    python3 -m pytest             # run the tests

## Good to know

- The advisor sees the squad from the last locked gameweek plus the transfers recorded by hand.
- GitHub can delay scheduled runs, so notice times are approximate.
- The FPL API is undocumented, and some assists may differ from the official ones.
- In public repos, GitHub pauses scheduled workflows after 60 days without activity.
  At the start of a season, check in Actions that it is still enabled.
