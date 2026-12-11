# The plan and pdv, side by side

Compares the plan (`new-devenv.md` and the documents split out of it)
with pdv at `e58008e` (`ref/pdv`, 2026-12-09) and Penpot's `develop`
at `45cdf36` (`ref/penpot`, 2026-12-11). The plan's own account of
pdv is section 5.16; the reasons behind each difference are in
`decisions.md` and in section 8 of `new-devenv.md`.

Update this file when `ref/pdv` or `ref/penpot` moves to a commit the
plan has read, or when the plan changes a row below.

**Status** in the tables:

- **Same**: both do it the same way.
- **Taken**: the plan adopts pdv's way, sometimes adapted.
- **Differs**: both do it, differently; the entry says which decision
  settles it.
- **Plan only** or **pdv only**: the other side does not do it.
- **Penpot only**: Penpot does it already, and the plan keeps it.
- **Taken from Penpot**: Penpot already has a way to do it, and the plan uses that instead of pdv's.
- **Done in Penpot**: something the plan proposed that has already landed in Penpot.

## What each one is

| | pdv | The plan |
|---|---|---|
| Purpose | One developer's daily tool, built around the gaps of Penpot's devenv | Changes to Penpot's devenv, for every contributor |
| Where it lives | Its own repository, outside Penpot | Penpot pull requests, one per change, in phases 0 to 4 |
| Shape | A command, `pdv`, that loads a checkout's `manage.sh` and calls its functions; unknown verbs go to `manage.sh` | `manage.sh` itself, a service command `svc`, and a CLI ported from `manage.sh` if it pays (section 5.2) |
| Where it runs | The host only; the container has no Docker CLI | The host and the container, with the same output (principle 3) |
| Language | bash; its seeding in Babashka and Clojure, run in the container | bash until phase 3; then Python or Babashka, open (section 5.2) |
| End state | Each workaround retired once Penpot ships its replacement | The replacements; pdv's future is its maintainer's call |

## Services and start-up

| Area | pdv | The plan | Status |
|---|---|---|---|
| Choosing services | `run --services LIST`; `--watchers` for the three watchers | `run-devenv --services LIST` in phase 2; `--with`, `--without` and profiles in 4B | Taken (item 1.8) |
| Default set | Today's windows | Today's windows (principle 1) | Same |
| Storybook | Its compile target follows the storybook window | The same, phase 2; started and stopped in the running server in phase 3 | Taken (item 1.4) |
| Start and stop in a running instance | `start` and `stop` with `--services` or `--watchers`, through tmux | `svc ensure`, `svc start`, `svc stop`, phase 3 | Taken, rewritten as `svc` |
| Who writes the start script | pdv generates one and copies it into the container | The branch's `start-workspace.sh`, run by a stub in the image | Differs: the plan removes the need |
| Modes | None: a service runs as a watcher or not at all | `frontend`: `watch`, `static`; `exporter`: `watch`, `run`; `backend`: `local`, `remote` | Plan only |
| Optional services | None | `wasm`, `plugins`, `media-processor`, `testjvm`, `browser`, off by default | Plan only |
| Service profiles | None | `full`, `frontend`, `backend`, `agent`, and the developer's own (phase 4B) | Plan only |
| Dependency installs | Runs `./scripts/setup` before a watcher whose `node_modules` is missing | Each module's setup once at start, for selected services, and again when a lockfile changed (section 5.4) | Differs: the plan moves installs out of the watchers |
| Process host | tmux | tmux, with a status window and a service menu | Same |
| Restarting the backend | `restart --services backend`: the process in its window, waiting for its nREPL | `svc restart backend`, a full process restart, never `(app.main/restart)` (problem 59) | Taken |
| Backend-only work | `stop --watchers` keeps the backend and says what bundle the UI serves; `build-frontend` makes a release bundle | `frontend:static` (phase 3), with the bundle verdict in `svc status` (problem 57) | Taken, rewritten as a mode |
| A release build and the tree | `build-frontend` restores `config.js` and write access after the build | The build leaves the directories and `config.js` in place (item 1.31) | Taken, at the source |

## Memory and compile

| Area | pdv | The plan | Status |
|---|---|---|---|
| Heap | One cap for every JVM, `-Xmx768m -Xms50m`, in `_JAVA_OPTIONS` | One limit per service in `JAVA_OPTS`; a limit the caller gives wins; values from spike 0.2 | Differs: the plan fixes the scripts that reset `JAVA_OPTS` (item 1.2) |
| Heap for large imports | `backend_heap` in a seed profile | `heap` of `[backend]` in the configuration | Differs (D11) |
| Backend collector | G1 in the backend's `_JAVA_OPTIONS`, over `_env`'s Shenandoah | `_env` on G1 after spike 0.31, before the backend's heap limit (item 1.30) | Taken, at the source (D17) |
| Compile caches | Kept by default; `--clean` clears | Cleared by default; `clean_cache = "auto"` or `"never"` as opt-in | Differs (section 8, "Cache clears on start") |
| Shared download cache | None | One `penpotdev_cache` volume for every workspace (item 1.6) | Plan only |

## State and failures

| Area | pdv | The plan | Status |
|---|---|---|---|
| Status | `status`: every instance with state, ports, tree, branch, windows and frontend bundle; warnings for a mount source renamed or repointed, a stale label, idle panes | `ps` for every workspace, `svc status` for one, computed when asked (section 5.5) | Taken, rewritten as `ps`, with the warnings |
| Stopped or broken | Exit 0 or 143 is stopped; any other exit is broken, with a log tail | The same | Taken (section 5.5) |
| Failed start | Waits for the container, a settle, the health endpoint and tmux; prints state and log tail | The same, through `ps` | Taken (problem 38) |
| Build status | None | The last shadow-cljs result and its error, per build | Plan only |
| Stale dependencies | None | `svc status` names services whose dependency files changed since they started | Plan only |
| Stop | Removes stopped containers first, then `stop-devenv` | `stop-devenv` selects from `docker ps -a` | Taken (item 1.28) |
| Shared infra | Never recreates a running Postgres from another checkout | The same, in `ensure-infra-up` (item 1.29); infra follows the workspaces with a local backend | Taken, and the plan adds the start and stop rule |

## Workspaces and setups

| Area | pdv | The plan | Status |
|---|---|---|---|
| Workspaces | `manage.sh`'s wsN slots; its author links slots to git worktrees | Full clones, each registered as a git remote; a slot linked to a worktree keeps working (section 5.11) | Differs: the plan keeps clones |
| Which workspace a command acts on | The running instance whose mount is the caller's worktree | The workspace of the current directory, found the same way for a linked worktree (section 5.4) | Taken |
| Rootless Docker | `acl` before every start | The same grant inside `run-devenv` (item 1.17) | Taken |
| Post-start repairs | `tune`: `config.js`, clojure-lsp setting, skills link, cargo home, image check, tmux mouse | Each fixed at its source in phase 0 and the image release (items 1.16 to 1.24) | Taken as fixes, not as a repair step |
| Network left behind | `--recreate`, and a recreate when the network is gone | The same (item 1.16) | Taken |
| Configuration | `PDV_*` variables, and a `~/.config/pdv/env` file | Layered TOML: shipped defaults, `devenv.local.toml`, per-workspace sections (phase 4B) | Differs: the plan has one configuration file |
| Penpot flags | `PDV_PENPOT_FLAGS` into a generated `config.js` | One `flags` list for backend and frontend; `config.js` written from it | Differs: the plan covers both sides |
| Admin console | Off in the backend through the window command | Off in `_env`, landed in Penpot as `f7e61b8053` (item 1.27) | Done in Penpot |
| Workdir mode | None | Penpot's `run-devenv --workdir DIR` for ws0, kept as it is; its main checkout cannot be a worktree, but `select-worktree NAME` makes nginx serve the frontend of another built checkout under the workdir, a worktree included (section 5.11) | Penpot only |
| Disk | None | `du` and `clean`; per-workspace sizes (phase 4D) | Plan only |
| Port binding | As today | `bind` setting for loopback | Plan only |
| A deployed backend | None | `backend:remote` against an address the developer sets (section 5.15) | Plan only |

## Data

| Area | pdv | The plan | Status |
|---|---|---|---|
| Default database | Its own per worktree | Shared, as today (principle 1) | Differs (D5) |
| A database of its own | `pdvwt_<slug>`, after the worktree directory | `own` is `penpot_wsN`, after the workspace | Differs (D5) |
| Choosing a database | `--db NAME`; `--db penpot` for the shared one | `--db shared`, `own` or a name | Taken (D5) |
| A copy of current data | None | `db clone --ws N --as NAME`, after 4C | Plan only |
| Lifetime | Dropped with its bucket when the worktree is gone | Never dropped unasked; unused ones listed; `db drop` removes one | Differs (D6) |
| Default seed | An owner with a team, an agent with a token, over nREPL | The same, from pdv's `seed.clj` (item 4C.2) | Taken (D8) |
| Agent credentials | `.pdv-agent.json` at the root of the tree | `.devenv/agent.json` | Taken, moved (D8) |
| Seed data from files | Profiles in a private fixture repository; bundles, generators, `bundle save` | Seed sets, kept for later (`new-devenv-later.md`, section 6) | pdv only for now (D10) |
| A changed seed | Rebuilds the database | Warns; `force_db_reset` in the set asks for the rebuild | Differs (D7) |
| Checking files | `seed verify` over the seeded files | `db verify` over every file (item 4C.5) | Taken, widened (D9) |
| Session per workspace | None | Distinct host names or a browser profile per workspace, decided in phase 3 | Plan only |

## Agents and tests

| Area | pdv | The plan | Status |
|---|---|---|---|
| Starting an agent | `run --agentic`, then `manage.sh start-coding-agent` | `start-coding-agent --ws N` starts the workspace; `--ws new` after the developer confirms (section 5.8) | Plan only |
| Agent guidance | `docs/setup-for-agents.md`, for an agent setting pdv up; `skills/pdv/SKILL.md`, for an agent working in an instance | A skill and memories for using `svc`, `test` and `exec`, modelled on pdv's skill; pdv's guide as the model for setup docs | Taken as models |
| Focused backend tests | `testjvm`: a persistent JVM with clj-reload and kaocha, its own exit statuses, a restart check, an idle exit; it also takes `test-repl`'s lock | The `testjvm` service on Penpot's `test-repl` (merged #12808), with pdv's improvements added to it (item 4A.2) | Differs: Penpot's script is the base (D14) |
| Cold and full backend runs | `testjvm cold`, under `scripts/run-isolated` when the tree has it | `test backend` under `run-isolated` (section 5.7) | Same (D15) |
| Tests of the other modules | None | `test` for `frontend`, `common` and `exporter`, reusing running compilers (item 4A.1) | Plan only |
| Evaluating Clojure | `eval`, in the test JVM or the running backend | Penpot's `test-repl eval` and `clj_eval`; the backend through its published nREPL (item 1.32) | Taken from Penpot |
| Editors | `repl`: cider-nrepl and a host bridge; `lsp`: clojure-lsp in the container with paths translated | The backend's nREPL on loopback with cider-nrepl (item 1.32); clojure-lsp in the image (item 1.33) | Taken, at the source (D18) |
| Job table and bug reports | `jobs`, `bug-report` | `jobs` and `report` (items 4A.5, 4A.6) | Taken (D16) |
| Entering the container | None | `exec` as `penpot`, with the image's environment (item 1.11) | Plan only |
| MCP tools | None | `clj_test` and `clj_eval`, in Penpot's MCP server since #12808 | Penpot only |
| MCP gateway | None | A separate proposal, off the roadmap | Plan only |

## Checking changes

| Area | pdv | The plan | Status |
|---|---|---|---|
| Parity harness | `test/parity.sh`: offline against the checkout's `start-tmux.sh`, and its tools against a stub `docker`; live against `run-devenv` | Moved into Penpot in phase 1, comparing with a recording, adapted from `0ca38d7` or later without pdv's database-naming checks | Taken, adapted |
| Rootful and rootless | Its author runs rootless | Every phase tested on both | Same goal |
