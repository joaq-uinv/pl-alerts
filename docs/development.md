# How changes are made

Specs describe what the system does today. They are short, live next to the code, and change in the
same pull request as the behaviour. They grow with the project: a capability gets a spec, or more
detail, when a change touches it. [ADR 10](adr/0010-living-specs.md) explains this choice.

## Which changes need what

| Change | Spec | Change folder | ADR |
| --- | --- | --- | --- |
| Typo, refactor, faster code, same behaviour | no | no | no |
| Bug: the code does not do what the spec says | add the missing scenario, if any | no | no |
| Small new behaviour, clear from one sentence | edit it directly | no | no |
| New capability, several capabilities, a data file others read, or anything with doubts | through the folder | yes | if it qualifies |

An ADR is for a decision that is hard to reverse, surprising without context, and had real
alternatives. All three, or no ADR.

## A change, step by step

1. **Propose.** Create `openspec/changes/<verb-and-topic>/` with:
   - `proposal.md`: why, what is in and out of scope, and the options with their tradeoffs.
   - `specs/<capability>/spec.md`: only what changes, under `## ADDED Requirements`,
     `## MODIFIED Requirements` (the whole requirement, as it will be) or `## REMOVED Requirements`.
   - `tasks.md`: a checklist, each step small enough to test on its own.
   - `design.md`: only if how to build it is not obvious.

   Done when the owner approves the proposal. Nothing is implemented before that.
2. **Build.** For each scenario, write the test, see it fail, and make it pass. Done when every task
   is ticked and both test suites pass.
3. **Review.** A model other than the one that wrote the change tries to break it. The findings,
   fixed or not, go in the pull request under `## Adversarial review`. The
   [adversarial-review](https://github.com/joaq-uinv/agent-skills) skill has the procedure.
4. **Close.** In the same pull request, apply the delta to `openspec/specs/`, and move the folder to
   `openspec/changes/archive/<date>-<name>/`. Update `docs/` and `CONTEXT.md` where they changed.
5. **Prove.** Put a before/after recording of the same steps in the pull request. Media goes on the
   `pr-media` branch, which must not be deleted: past pull requests show their images from it.
6. **Merge and activate.** The owner merges. The pull request says what to do afterwards, such as
   running **Set Up Telegram Bot**.

## Writing a spec

    ### Requirement: News is told once
    The system SHALL write about a player only when something changed since the last message.

    #### Scenario: Nothing changed since the last run
    - **WHEN** the hourly check finds the same facts it already told
    - **THEN** it sends nothing
    - Test: `tests/test_news.py::test_tells_once_when_a_player_gets_hurt`

- Describe what can be seen from outside: messages, files, limits, failures. A function name or a
  library belongs in the code or in `docs/`.
- Every scenario ends with its test, or with `- Test: none` if nobody automated it. For a Node test:
  ``- Test: `worker/worker.test.mjs` "its title"``.
- A number appears in a spec only if the user would notice it changing.

`tests/test_docs.py` fails if a scenario names a test that does not exist, or a link between
documents is broken. It cannot tell whether the test proves the scenario; the reviewer does.

## Using OpenSpec

The folders follow the layout of [OpenSpec](https://github.com/Fission-AI/OpenSpec), but they are
plain Markdown and nothing needs to be installed. To check the format:

    OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.5.0 validate --all --strict

If changes become frequent, `openspec init` adds commands for the coding agent that create and close
these same folders.
