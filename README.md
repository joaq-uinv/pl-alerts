# Premier League Alerts

At the end of each gameweek, sends the season-to-date top 5 via Telegram:
teams with most goals scored, teams with most goals conceded, goals, assists and G+A.

## Setup

1. In Telegram, message **@BotFather**, send `/newbot` and save the token.
2. Send any message to your new bot (otherwise it can't write to you).
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy the number in `"chat":{"id":...}`.
4. In this repo, go to **Settings → Secrets and variables → Actions** and create
   `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`. Never put the token in the code.
5. In **Actions → Premier League Alerts → Run workflow**, trigger the first run.

After that it runs on its own every 3 hours and notifies once per gameweek.

## Local usage

    python3 alerts.py --preview   # print the message without sending it
    python3 alerts.py --force     # send it even if already notified
    python3 -m pytest             # run the tests

## Good to know

- The FPL API is undocumented, and some assists may differ from the official ones.
- In public repos, GitHub pauses scheduled workflows after 60 days without activity.
  At the start of a season, check in Actions that it is still enabled.
