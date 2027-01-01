# GitHub Actions runs the code and git keeps the state

The project has one user and must cost nothing to host or maintain. So workflows run the scripts, and
each run commits its JSON files here, instead of using a server and a database.

**Consequences**
- Every answer of the bot takes about a minute, the time to start a machine.
- All workflows that write share one queue, or their commits would collide.
- State is as public as the repository, and history fills with automatic commits.
- GitHub skips scheduled runs, which led to [ADR 5](0005-thin-cloudflare-worker.md).

[architecture.md](../architecture.md#what-limits-growth) lists the signs that it is time to leave this.
