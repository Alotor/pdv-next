# New devenv, phase 4A: slots, agents' starts, the skill, `jobs` and `report`

Execution plan for items 4A.3 to 4A.6 of `new-devenv.md` (section 7,
phase 4A). Items 4A.1 and 4A.2, the `test` command, have their own:
`new-devenv-test.md`. The design is sections 5.7 and 5.8; the
decisions are D68 and D71 in `decisions.md`.

## Outcome

- `pdv agent claude --ws new` and `pdv ws start --ws new` take a slot
  that was never used, after the developer confirms what the start
  costs; `pdv agent` starts a workspace that is down the same way.
- Every start says, in one line, when it does not fit in the memory
  available, and starts anyway.
- An agent started by `pdv agent` knows pdv's commands from a skill
  that ships inside pdv; `pdv help agents` prints the same text.
- `pdv jobs` and `pdv report` replace `ref/pdv`'s `jobs` and
  `bug-report`.

## Tasks

| # | Task | Where | Done when |
|---|---|---|---|
| A1 | `--ws new`: the lowest slot never used (no folder, container or home volume), under `slots.lock`, its folder made before the lock is released with a marker until its copy is complete | `pdv/slots.py`, `ws_start.py` | unit tests: a stopped slot with work in it is not taken; two requests at once get two slots; a start killed halfway keeps its slot; every slot used lists them |
| A2 | The confirmation and `--yes`; the estimate; one memory line on every start (D30) | `pdv/confirm.py`, `ws_start.py` | unit tests: no terminal starts nothing; `N` starts nothing; `--yes` starts; a start that does not fit says so and starts |
| A3 | `pdv agent` starts a workspace that is down, with the `agent` profile and serena or `--profile`, and takes `--ws new` | `commands/agent.py` | unit tests for each; pdv's own options also after the client |
| A4 | The skill, `devenv/pdv/agents/skills/pdv/SKILL.md` in a Claude Code plugin; each client given it by its own option; `pdv help agents` | `pdv/agents/`, `pdv/skill.py`, `cli.py`, `commands/agent.py` | a unit test fails when the skill names a command or flag pdv's parser does not have; each client's command line is tested; nothing new in `git status` |
| A5 | `pdv jobs [COUNT] [--json]` through the container's `psql` | `commands/jobs.py` | unit tests; live on a workspace, from the host and in the container |
| A6 | `pdv report` | `commands/report.py` | unit tests; live with the workspace up and down |
| A7 | Docs: both READMEs, sections 5.7, 5.8 and 5.17, phase 4A's status; `scripts/devenv-system` checks the skill in its `agent` step and gains a `jobs` step | | the suite's steps pass on a free slot |

## Checks (section 7, phase 4A)

| What | How | State |
|---|---|---|
| Slots are safe | the four cases of A1 | unit tests |
| Nothing starts unconfirmed | `pdv agent claude --ws new` with no terminal starts nothing; `N` starts nothing; `--yes` starts it | unit tests |
| `jobs` and `report` follow the workspace | after a save in ws1, `jobs --ws 1` shows its webhook job; `report` with the workspace down prints the checklist with placeholders | live on 2026-12-21: `pdv jobs --ws 2` listed ws2's `process-webhook-event` rows from the host, and the same query ran inside ws2's container as `penpot`; `pdv report --ws 4`, down, printed placeholders |
| Agents find the guidance (D68) | in a session started by `pdv agent` with each client, the agent lists pdv's skill, and asked to restart the frontend it runs `pdv svc restart frontend`; `git status` shows nothing new | Claude, live on 2026-12-21: with the plugin folder, `claude -p` listed `pdv:pdv` and answered `pdv svc restart frontend`. opencode and Codex are not installed on the machine the work was done on: their command lines are unit-tested, the live check waits for a machine with them |
| Agents use it | given three test tasks in a fresh session, an agent runs them through `pdv test` and starts no JVM of its own | open: a live session with each client |

## Migration and rollback

Nothing changes for a start that does not use `--ws new`, apart from
the memory line when a start does not fit. `pdv agent` on a workspace
that is down used to stop with an error; it now asks, and with no
terminal still starts nothing. The skill lives in pdv's copy in the
checkout's `.devenv/pdv/` and in `.devenv/run/`, both ignored by git.
Going back is checking out the previous pdv; a slot `--ws new` took is
an ordinary slot, removed with `pdv ws drop --ws N` and its folder.

## Left for later

- `scripts/ci` calling `pdv test` (4A.1), and `ref/pdv`'s kaocha
  selection, exit statuses, restart check and idle exit in Penpot's
  `test-repl` (4A.2): pull requests to Penpot (D71).
- Penpot's `mem:devenv/core` and `agentic-devenv.md` pointing to the
  skill, with item 3.9 in phase 5 (D68).
