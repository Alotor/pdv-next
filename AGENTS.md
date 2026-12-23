# pdv-next

The repository of the new Penpot devenv, a command called **pdv**,
written in Python. It holds the plans and pdv's code, which stays here
(D39), and so do the devenv's changes to Penpot's scripts: pdv runs
watch scripts of its own (D53). Penpot gets no devenv pull request; the
image is the one Penpot file the plan still changes (D48).

The name tells it apart from the reference repository it builds on,
[alvorithm/pdv](https://github.com/alvorithm/pdv), a colleague's wrapper
around `manage.sh`, which lives in `ref/pdv`. The plans call that tool
`ref/pdv`, and `pdv` is always the new command.

## Layout

| Path | What it is | Rules |
|---|---|---|
| `ref/pdv/` | Submodule: the colleague's tool, `ref/pdv` in the plans | Reference only. Read it, do not edit or commit in it. |
| `ref/penpot/` | Submodule: Penpot | Reference for the code the devenv starts (`manage.sh`, `docker/devenv/`, `scripts/`), on `develop`. Read it, do not edit or commit in it: the devenv's changes to Penpot's scripts live in pdv (D53). |
| `plans/` | The research, design and execution plans | See below. |
| top level, or a subfolder | The new code | pdv's code lives here, not in Penpot (D39). |
| `devenv/` | pdv's code, tests and launcher | See `devenv/README.md`. `python3 -m unittest discover -s devenv` passes before each commit. |
| `pdv` | Runs `devenv/`'s code without installing, against the checkout it finds (`./pdv --repo PATH …`) | The way in without installing; Penpot has no `./pdv` (D39). |
| `scripts/` | pdv's scripts: `devenv-baseline` (item 1.1), `devenv-parity` with its recordings in `devenv-parity.d/` (item 1.14), and `devenv-system`, the live suite that runs every command on one workspace slot | `scripts/devenv-parity check --cmd pdv --ws N` passes before a change to `ws start` is committed; `scripts/devenv-system --ws N --repo PATH` before a release (`--list` shows its steps). |
| `measurements/` | Baseline runs, one folder per date, each with a README | Raw data stays; the plans quote it. |

To read a different version of a submodule, update it on purpose and record
the new commit: `git -C ref/penpot pull`, then `git add ref/penpot` and
commit. Do not leave a submodule moved without committing it.
`ref/penpot` follows `develop` (`branch` in `.gitmodules`).

## Plans

Read `plans/new-devenv.md` first. It is the source of truth for the research
and the design; the other files are split out of it and refer to its
section numbers.

| File | What it holds |
|---|---|
| `new-devenv.md` | Measurements (3), problems (4), design (5), user journeys (6), roadmap of phases 0 to 4 (7), decisions and open questions (8), spikes (9) |
| `new-devenv-release-1.md` | Execution plan for phase 2, the first release: pdv's commands, with selective startup through `--services` |
| `new-devenv-test.md`, `new-devenv-agents.md` | Execution plans for phase 4A: the `test` command (4A.1, 4A.2); new slots, starts for an agent, the agents' skill, `jobs` and `report` (4A.3 to 4A.6) |
| `new-devenv-browser.md` | Execution plan for phase 4E's browse items: the relay published per workspace, browse for agents in the container, `pdv browser` (4E.1, 4E.5) |
| `new-devenv-browser-service.md` | Execution plan for the rest of phase 4E: the headless `browser` service, `pdv svc browser screenshot`, `pdv test e2e` with its report (4E.2 to 4E.4) |
| `new-devenv-config.md` | Execution plan for the rest of phase 4B: tables checked, settings re-read at a service start, configured flags after `_env`'s, mounts (4B.7) |
| `new-devenv-db.md` | Execution plan for phase 4C: `--db own` or a name, the seed and `agent.json`, the `db` commands, tools that follow the database |
| `new-devenv-disk.md` | Execution plan for phase 4D: a git remote per copy, `--branch`, the pnpm store linked on the host, `dedupe`, `du` and `clean` |
| `new-devenv-gateway.md` | The MCP gateway, a separate proposal off the roadmap |
| `new-devenv-later.md` | Designs kept for later: remote control, status widget, scratch checkouts, branch-change automation, extras, seed sets |
| `decisions.md` | The decision log: each decision with its reasons and the options left out |
| `plan-vs-pdv.md` | The plan and `ref/pdv` compared area by area, with the decision behind each difference |

How the plans work:

- **Decisions live in two places.** `decisions.md` logs each one with its
  reasons and the options left out; section 8 of `new-devenv.md` holds the
  current state of the design, in the *Decided* table and the *Open*
  list. Check both before proposing something that may already be
  settled. A new decision gets an entry in the log, and a design decision
  also updates section 8.
- **Changes in `ref/pdv` are proposals.** They enter the plan when they
  are a net improvement; a conflict with the plan is judged by the
  principles in section 5.1 (`decisions.md`, D4).
- **Each phase gets its own execution plan** when it is picked up, as
  `new-devenv-release-1.md` is for phase 2. The roadmap (section 7) says
  what each phase contains; the execution plan says the tasks, files and
  commands.
- **`ref/pdv`'s place in the design** is section 5.16: it is the
  starting point, its workarounds go into pdv, and it
  must keep working until each replacement ships.
- **`manage.sh` is frozen** (D22). New work goes into pdv; a change to a
  file both share must not break `./manage.sh run-devenv` while it
  exists.
- **pdv carries the devenv's script changes** (D53, superseding D43).
  pdv's watch scripts in `devenv/pdv/scripts/` copy develop's watch
  recipe (`devenv/pdv/recipes.py`) and read `PENPOT_DEVENV_*`
  variables whose default is develop's behaviour; pdv sets the values.
  When develop's recipe changes, update the copy with it: the recipe
  test against `ref/penpot` fails until then. A plain bug fix in
  Penpot's own code goes to Penpot as usual.

Terms the plans use:

- **pdv**: the new command, in Python (D19, D20). It replaces
  `manage.sh`'s devenv commands; the release builds stay in `manage.sh`.
- **`ref/pdv`**: the colleague's tool, read from `ref/pdv/`.
- **`pdv svc`**: pdv's service command, from phase 3 (`pdv svc ensure`,
  `pdv svc stop`, `pdv svc status`).
- **Workspace** (`ws0`, `ws1`, …): one devenv instance with its own
  checkout, container and ports.
- **Parity harness**: the check that `pdv ws start` and `./manage.sh
  run-devenv`, with no configuration, both give the recorded workspace;
  every phase must pass it.
