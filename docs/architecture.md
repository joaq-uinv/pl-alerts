# Architecture

One manager, one Telegram chat, no server. Out of scope: other channels and leagues, live alerts,
voice messages, and changing the team in FPL. GitHub Actions runs the code, git keeps the state, and a
Cloudflare worker connects Telegram to both.

```mermaid
flowchart LR
  TG[Telegram chat] -- message --> W[Cloudflare worker]
  W -- starts bot.yml --> A[GitHub Actions]
  W -- every hour, starts advisor.yml --> A
  A -- reads --> FPL[FPL API]
  A -- reads --> PL[Premier League site]
  A -- "screenshots and questions" --> C[Claude API]
  A -- messages --> TG
  A -- commits JSON --> R[(This repository)]
  TG -- opens --> P[Charts page, served by Cloudflare]
  P -- reads data/*.json --> R
```

## What runs, and when

| Workflow | Started by | Runs |
| --- | --- | --- |
| `advisor.yml`, H2H Advisor | The worker at minute 11 of every hour; GitHub's schedule at minute 41 as a backup | `advisor.py`, `news.py`, `clubstats.py` |
| `alerts.yml`, Premier League Alerts | GitHub's schedule, every 3 hours | `alerts.py`, `review.py` |
| `bot.yml`, Telegram Bot | The worker, once per message or button | `bot.py` |
| `setup-bot.yml`, Set Up Telegram Bot | By hand | Deploys `worker/` and points Telegram at it |

The first three share one queue (`concurrency: alerts`, `queue: max`), so only one writes state at a
time and no message is dropped. Each ends by committing the files it changed with
`.github/scripts/save.sh`. In `advisor.yml` the club data comes after that commit: a slow outside
service must not stop the notices from being recorded, or they would be sent again.

## Modules

Each module imports only from its own row or from the ones above.

| Layer | Modules | Role |
| --- | --- | --- |
| Names | `names` | Finds players and clubs by what people type, and rejects what makes no sense |
| Outside services | `clients`, `claude`, `predicted` | FPL and Telegram; Claude with its monthly cap; the Premier League's line-ups article |
| Rules and sums, no network | `lineup`, `market`, `projections`, `venue`, `planner`, `chips`, `clubs`, `players` | Everything that decides a number |
| State of one deadline | `pending`, `captures`, `journal` | Recorded transfers, confirmed lineups, advice given |
| Helpers of a message | `whatif`, `pitch`, `screenshot`, `chat` | Trying changes, pictures, reading a screenshot, answering a question |
| Programs | `alerts`, `advisor`, `news`, `review`, `clubstats`, `bot` | One per job; they fetch, call the rest, send and save |
| Research | `backtest`, `backtest_transfers` | Run by hand on downloaded data; see [model.md](model.md) |

Programs also import each other: `advisor` holds what the next gameweek needs (`next_event`,
`find_rival`, `advise`), and `bot` calls the other programs so that a command and its scheduled
message say the same.

The worker has two separate parts. `worker/worker.mjs` handles Telegram and the hourly start.
`worker/public/estadisticas/` is the charts page, a static site that never reaches that code:
`model.js` prepares the data and has no page code, `scene.js` draws the 3D pitch, `charts.js` the flat
charts, and `app.js` joins them. Telegram's webhook is at `/` and the page at `/estadisticas/`. The worker
sends that address to the bot with each message, so it is not configured anywhere.

## Outside services

| Service | Needs | If it fails |
| --- | --- | --- |
| FPL API, undocumented | nothing | A 503 means FPL is updating: scheduled runs stop quietly and the bot says to retry. Squads not public yet, a 404, make the news wait. Any other error fails the run |
| Premier League's article and sitemap | nothing | News goes out without the forecast |
| Premier League's match events, undocumented | nothing | The match keeps FPL's scorers, without minutes, and is retried every hour |
| Telegram | `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` | A scheduled run fails, records nothing as sent, and the next one retries. If only the pictures fail, the text spells out the lineups |
| Claude | `ANTHROPIC_API_KEY`, credit | Only screenshots and free questions stop. The bot says so |
| GitHub API, from the worker | `BOT_GITHUB_TOKEN`, which expires | For a message, the worker answers in the chat with the error code. The hourly start fails only in Cloudflare's log, and notices fall back to GitHub's schedule without warning |
| Cloudflare | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, only for the setup | Bot, charts and hourly start stop; GitHub's own schedule stays |

## What limits growth

The design fits one user. These are the limits, in the order they would hurt, and the sign that it is
time to act. None needs work before its sign appears.

| Limit | Why | Sign | Likely next step |
| --- | --- | --- | --- |
| No tests run on pull requests | There is no workflow for it | A second person or several agents contribute | A workflow with both test suites |
| State is public | The repository is, and the charts read `data/` from it. The suggested lineup and transfers are committed before the deadline, and the bot's questions and answers would be too | The rival could look, or a second user joins | Move the private state out of this repository. Making it all private breaks the charts |
| One manager, league and chat | `config.json`, `TELEGRAM_CHAT_ID` and every state file hold exactly one | A second user | State per user in a database, such as one on Cloudflare; the sums already take the manager as data |
| About a minute per answer, one at a time | Each message starts a machine and waits in the queue | Waiting bothers, or there are several users | Answer from a process that is always on |
| A commit for every change of state | Git is the database | Slow checkouts, or failed pushes | The same database |
| Charts download the whole league | The page loads whole-season files | The page opens slowly on a phone | Split the files by club |
| Only this season | `data/` is overwritten when a new season's first gameweek ends | Comparing seasons is wanted | Keep a folder per season |

Known edges: the advisor stops with an error before gameweek 1, because no squad is public yet. In a
public repository GitHub pauses schedules after 60 days without activity; check them each season.
