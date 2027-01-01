# Premier League Alerts

At the end of each gameweek, sends the season-to-date top 5 via Telegram: teams with most goals
scored and conceded, with their last match, their record home and away and their three main
players, and the top players by goals, assists and G+A.

Before each deadline, the H2H advisor sends the lineup, captain and bench order that give the
best odds against that gameweek's rival, transfers worth making over the next five gameweeks,
when to play Triple Captain and Wildcard, and the rival's last lineup with a guess at the next.
Messages are in Spanish, and the lineups come as pictures.

The Telegram bot also listens: it reads screenshots of your team or your rival's, and answers
questions such as "¿y si pongo a Rogers?" with the advisor's own numbers.

## Setup

1. In Telegram, message **@BotFather**, send `/newbot` and save the token.
2. Send any message to your new bot (otherwise it can't write to you).
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy the number in `"chat":{"id":...}`.
4. In this repo, go to **Settings → Secrets and variables → Actions** and create
   `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`. Never put the token in the code.
5. In **Actions → Premier League Alerts → Run workflow**, trigger the first run.

After that it runs on its own every 3 hours and notifies once per gameweek.

The **H2H Advisor** workflow is meant to run hourly, but GitHub skips most scheduled runs. The
bot's Cloudflare worker starts it every hour, so set up the bot to get notices on time. It sends
advice about 48 h and 24 h before the deadline, and again about 3 h before if the lineup,
captain or a player's availability changed. The same run writes when FPL changes the injury,
suspension or doubt of someone in your squad or your rival's, with the club's article if FPL
links one, and when the Premier League's predicted line-ups article names one of them. Set the
manager, league and time zone in `config.json`.

Transfers made for the next gameweek are not public. Tell the bot with
`/hice De Cuyper por Vuskovic` and it sends the updated advice. Accents do not matter; if two
players share a name, write `Silva (BOU)`. Records add up and expire at the deadline, and
`/deshacer` clears them.

Once a gameweek's data is confirmed, a review compares the advice with what really happened.

`preferences.json` limits the transfers it suggests. Write players as `"Name"` or
`"Name (CLUB)"`, as FPL shows them, and clubs by short or full name:

    {"never_sell": ["Haaland"], "never_buy": ["Silva (BOU)"], "avoid_clubs": ["TOT"]}

## Setting up the bot

Telegram sends each message to a small Cloudflare worker, which starts the **Telegram Bot**
workflow here. Claude reads the message; the projections and odds always come from this code.

1. **Claude**: create an API key in the [Claude Console](https://platform.claude.com/) and buy
   some credit, with auto-reload off so it can never spend more. Claude Opus 5.6 requires
   Anthropic to retain the data for 30 days.
2. **GitHub**: create a [fine-grained token](https://github.com/settings/personal-access-tokens/new)
   for this repository only, with **Actions: Read and write** and nothing else.
3. **Cloudflare**: create a free account and open **Workers & Pages** once, so that it gives you
   a `workers.dev` address. Copy the **Account ID** shown there. Then, in **Account API
   tokens**, create a token with the **Edit Cloudflare Workers** permissions.
4. In this repo's **Settings → Secrets and variables → Actions**, create `ANTHROPIC_API_KEY`,
   `BOT_GITHUB_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`.
5. Run **Actions → Set Up Telegram Bot**. The bot writes to you when it is ready.

This also publishes the charts of each club, a page the bot opens inside Telegram from `/goles`
and `/noticias`.

Run it again if you change anything in `worker/`, the Telegram token or the GitHub token, which expires.
The Cloudflare token is only used there, so you can delete it afterwards.

`monthly_budget_usd` in `config.json` is the bot's own estimated cap on Claude's cost. These
commands do not use Claude, so they work without credit:

- `/consejo`: the current advice, with a picture of each lineup.
- `/probar Silva por Calafiori, capitán Groß`: how your odds change. The player coming in goes
  first; if he is not in your squad, it counts as a transfer.
- `/goles`: the end-of-gameweek summary, at any time. `/goles Arsenal` shows one club's season.
- `/jugador Bruno Fernandes`: one player's goals and assists, at home and away, with a
  button to that player's charts.
- `/noticias`: who is injured, suspended, in doubt or may be rested now, in both squads.
  `/noticias Arsenal` covers one club's whole squad. Clubs go by name, short name or part of it.
- `/hice` and `/deshacer`: record what you already did in FPL, or forget it.

## Documentation

- [openspec/specs/](openspec/specs/): what each feature does, one file per capability.
- [docs/architecture.md](docs/architecture.md): how the parts fit, and what would limit growth.
- [docs/development.md](docs/development.md): how a change goes from an idea to being merged.
- [docs/adr/](docs/adr/): why the important decisions were made.
- [docs/model.md](docs/model.md): how the numbers are calculated, and the evidence for them.
- [docs/data-files.md](docs/data-files.md): the JSON files that hold state and data.
- [CONTEXT.md](CONTEXT.md): the words this project uses.

## Local usage

    pip install -r requirements.txt  # Pillow, to draw the lineups
    python3 alerts.py --preview   # print the message without sending it
    python3 alerts.py --force     # send it even if already notified
    python3 advisor.py --preview  # print the advice without sending it
    python3 news.py --preview     # print what changed in the squads without sending it
    python3 clubstats.py          # write every club's goals and news to data/
    python3 review.py --preview   # print the review without sending it
    python3 backtest.py DATA_DIR  # replay past gameweeks (see the file for the data it needs)
    python3 backtest_transfers.py DATA_DIR  # the same for transfers and Wildcard
    pip install -r requirements-bot.txt pytest
    python3 -m pytest             # run the tests
    node --test worker/*.test.mjs # run the tests of the worker and the charts

To see the charts with your own `data/`, run `python3 clubstats.py`, then
`ln -s ../../data worker/public/data` and `npx wrangler dev -c worker/wrangler.toml`, and open
`http://localhost:8787/estadisticas/?datos=/data/`.

## Good to know

- The advisor sees the squad from the last locked gameweek plus the transfers recorded by hand.
- Confirmed screenshots expire at the deadline, and your rival can still change their team.
- Each message to the bot uses about one minute of GitHub Actions.
- GitHub delays or skips scheduled runs. In the first 20 hours only 3 of the hourly ones ran,
  so the worker starts the hourly check and GitHub's own schedule is just a backup.
- Each hourly check uses about one minute of GitHub Actions, about 720 a month.
- The FPL API is undocumented, and some assists may differ from the official ones.
- In public repos, GitHub pauses scheduled workflows after 60 days without activity.
  At the start of a season, check in Actions that it is still enabled.
