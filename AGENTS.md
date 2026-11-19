# pdv-next

The working repository for the new Penpot devenv, called **pdv**. It holds
the plans and the code while it is being written. It is temporary: the
result goes into Penpot as pull requests, and this repository is left
behind once they land.

The name tells it apart from the reference repository it builds on,
[alvorithm/pdv](https://github.com/alvorithm/pdv), a colleague's wrapper
around `manage.sh`, which lives in `ref/pdv`.

## Layout

| Path | What it is | Rules |
|---|---|---|
| `ref/pdv/` | Submodule: the colleague's pdv | Reference only. Read it, do not edit or commit in it. |
| `ref/penpot/` | Submodule: Penpot, on `develop` | Reference for the code the devenv changes (`manage.sh`, `docker/devenv/`, `scripts/`). Do not edit it here. |
| `plans/` | The research, design and execution plans | See below. |
| top level, or a subfolder | The new code | Where the work happens until it moves into Penpot. |

To read a different version of a submodule, update it on purpose and record
the new commit: `git -C ref/penpot pull`, then `git add ref/penpot` and
commit. Do not leave a submodule moved without committing it.

## Plans

Read `plans/new-devenv.md` first. It is the source of truth for the research
and the design; the other files are split out of it and refer to its
section numbers.

| File | What it holds |
|---|---|
| `new-devenv.md` | Measurements (3), problems (4), design (5), user journeys (6), roadmap of phases 0 to 4 (7), decisions and open questions (8), spikes (9) |
| `new-devenv-release-1.md` | Execution plan for phase 2, the first release: selective startup with `--services` |
| `new-devenv-gateway.md` | The MCP gateway, a separate proposal off the roadmap |
| `new-devenv-later.md` | Designs kept for later: remote control, status widget, scratch checkouts, branch-change automation, extras |

How the plans work:

- **Decisions live in section 8 of `new-devenv.md`**, in the *Decided* table
  or the *Open* list. Check it before proposing something that may already
  be settled, and record a new decision there when it is taken.
- **Each phase gets its own execution plan** when it is picked up, as
  `new-devenv-release-1.md` is for phase 2. The roadmap (section 7) says
  what each phase contains; the execution plan says the tasks, files and
  commands.
- **pdv's place in the design** is section 5.16: it is the starting point,
  its workarounds go into Penpot one pull request each, and it must keep
  working until each replacement ships.

Terms the plans use:

- **`svc`**: the service command, started in phase 3 (`svc ensure`,
  `svc stop`, `svc status`).
- **Workspace** (`ws0`, `ws1`, …): one devenv instance with its own
  checkout, container and ports.
- **Parity harness**: the check that `./manage.sh run-devenv` with no
  configuration behaves as before; every phase must pass it.
