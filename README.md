# pdv-next

The working repository for the new Penpot devenv, a command called
**pdv**, written in Python. It holds the plans, and the code while it
is being written. The result goes into Penpot as pull requests; this
repository is left behind once they land.

## Why

Today Penpot has one devenv for everyone: every service, started every
time, whatever the task. One workspace takes about 11 GiB of memory,
three minutes of compiling at each start and 23 GB of disk. The plan lets
each developer run only what they need, start the rest on demand, and see
what is going on. pdv replaces the devenv commands of `manage.sh`
with a shorter set of its own, and runs from any directory. A start
with no configuration gives the same workspace as today.

The first release (phase 2) is pdv's commands, with selective startup:

```
pdv ws start --services frontend,backend
```

starts the frontend and the backend, and the services left out use no
memory and no CPU.

## Layout

| Path | What it is |
|---|---|
| `plans/` | The research, design and execution plans |
| `ref/pdv/` | Submodule: [alvorithm/pdv](https://github.com/alvorithm/pdv), a colleague's wrapper around `manage.sh`, the starting point of the design; the plans call it `ref/pdv`. Reference only. |
| `ref/penpot/` | Submodule: Penpot on `develop`, for the code the devenv changes (`manage.sh`, `docker/devenv/`, `scripts/`). Reference only. |
| `devenv/` | pdv's code, tests and launcher ([`devenv/README.md`](devenv/README.md)) |
| `pdv` | Runs `devenv/`'s code without installing: `./pdv --repo ~/src/penpot help` |
| `scripts/` | Scripts bound for Penpot's `scripts/`, such as the baseline script |
| `measurements/` | Baseline measurements, one folder per date |

New code goes at the top level or in a subfolder until it moves into
Penpot. `devenv/` and `scripts/` keep the paths they will have there.

## The plans

Start with `plans/new-devenv.md`. It is the source of truth; the other
files are split out of it and refer to its section numbers.

| File | What it holds |
|---|---|
| [`new-devenv.md`](plans/new-devenv.md) | Measurements, problems, design, user journeys, roadmap of phases 0 to 4, decisions and open questions, spikes |
| [`new-devenv-release-1.md`](plans/new-devenv-release-1.md) | Execution plan for phase 2, the first release |
| [`new-devenv-gateway.md`](plans/new-devenv-gateway.md) | The MCP gateway, a separate proposal off the roadmap |
| [`new-devenv-later.md`](plans/new-devenv-later.md) | Designs kept for later |
| [`decisions.md`](plans/decisions.md) | The decision log, with the reasons and the options left out |
| [`plan-vs-pdv.md`](plans/plan-vs-pdv.md) | The plan and `ref/pdv` compared area by area |

## Getting started

```
git clone --recurse-submodules <this repository>
```

or, in an existing clone:

```
git submodule update --init
```

To read a newer version of a submodule, update it on purpose and commit
the new commit: `git -C ref/penpot pull`, then `git add ref/penpot` and
commit.

## Contributing

`AGENTS.md` has the working rules for people and agents: how decisions
are recorded, how changes in `ref/pdv` enter the plan, and the terms the
plans use.
