# Working on this repository

An FPL advisor for one manager: scheduled Python scripts and a Telegram bot on GitHub Actions, and a
Cloudflare worker that starts them and serves the charts. Everything it knows is committed here as JSON.

## Before changing something

- What a feature must do: `openspec/specs/<capability>/spec.md`. Read it before touching that feature.
- How to propose, build and close a change, and which changes need a spec: `docs/development.md`.
- Where code and state live, what calls what, and what breaks at a larger scale: `docs/architecture.md`.
- Why something is the way it is: `docs/adr/`. Read the matching one before undoing a decision.
- The projection formula and the evidence for it: `docs/model.md`. Read it before changing any number.
- What each JSON file holds, who writes it and for how long it counts: `docs/data-files.md`. It also
  has the shape of the files in `data/`, which the charts read.
- The words to use for everything, in code and docs: `CONTEXT.md`.

## Checks

    pip install -r requirements-bot.txt pytest
    python3 -m pytest
    node --test worker/*.test.mjs

No workflow runs them, so run both before every push. Without `anthropic` installed, pytest silently
skips `tests/test_bot.py`.

## Rules

- Code, docs, commits and pull requests are in English. Everything the user reads in Telegram or in
  the charts is in Rioplatense Spanish.
- Every projection, probability and price comes from the code. Claude only reads and explains.
- Record something as sent only after Telegram accepted it, so that a failure is retried.
- Keep each scheduled run safe to repeat: two triggers start the same check.
- `alerts.py` and `review.py` run on the bare Python of the runner. Import third-party packages inside
  the function that needs them, as `advisor.pictures` does.
- The JSON files in the root and in `data/` are written by the workflows, every hour or less. Leave
  them out of your commits. The exceptions, edited by people, are `config.json` and `preferences.json`.
- This repository is public, and so is everything the bot saves in it.
- After merging a change in `worker/`, run **Actions → Set Up Telegram Bot**: merging does not deploy it.
- A new bot command goes in `COMMANDS`, `HELP` and `handle` in `bot.py`, and the user sends `/ayuda`
  once to refresh Telegram's menu.
