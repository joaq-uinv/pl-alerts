# Specs live in the repository and grow with each change

Most of this code is written by agents that start without memory of earlier work. The reasons and the
expected behaviour have to be in the repository, and stay true as it changes. The system already
existed, so the method had to start from working code.

**Considered options**
- **Living specs in OpenSpec's layout, without installing it** (chosen). One spec per capability says
  what the system does today; a larger change is proposed in its own folder first. It is plain Markdown,
  works with any agent, and the tool can be adopted later without moving anything. The risk is that
  nobody updates them, so each scenario names its test and `tests/test_docs.py` checks that it exists.
- **GitHub's Spec Kit.** Its flow goes through a constitution, a specification, a plan and tasks for
  each feature, and needs its own command-line tool. That is more process than one person needs today.
- **Only a README and a design document**, as before. Nothing to learn, but behaviour, reasons and
  measurements were mixed, and nothing linked a promise to the test that keeps it.

**Consequences**
- A pull request that changes behaviour also changes its spec.
- Revisit if the folders in `openspec/changes/` are skipped in practice, or if several people work at once.
