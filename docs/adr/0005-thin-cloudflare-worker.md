# A thin Cloudflare worker starts everything

Telegram needs an address that is always on, and GitHub ran only 3 of the hourly checks in the first
20 hours. A free Cloudflare worker receives the messages and also starts the hourly check. GitHub's own
schedule stays as a backup.

The worker only checks who is writing and starts a workflow. It holds a GitHub token limited to Actions
on this repository, and never sees Telegram's token. The secret that Telegram must present is renewed
at each setup.

**Consequences**
- Both triggers can start the same check, so a repeated run must send nothing twice.
- Merging does not update the worker. **Set Up Telegram Bot** does.
