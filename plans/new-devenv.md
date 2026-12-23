# New devenv: research and design

Date: 2026-11-11, revised 2026-11-12 after reading `ref/pdv` (section 5.16),
and 2026-11-19 after two reviews and after reading `ref/pdv` again at
`0ca38d7`; 2026-12-11 after a meeting with Andrey Antukh, which made
the CLI a new command, `pdv`, in Python (decisions D19 to D26).
Scope: `manage.sh` and the `pdv` command that replaces its devenv
commands, `docker/devenv/`, the tmux startup
chain, JVM settings, the frontend watch/compile pipeline, workspace disk
usage and data, and how agents work with all of it.

**What this document is.** The research (measurements, problems), the
design, and a roadmap of phases (section 7). It is not the execution
plan. Each phase gets a plan of its own, written when the phase is
picked up, with the files, acceptance criteria and commands of each
task. The first is `new-devenv-release-1.md`. Two designs live in
documents of their own: the MCP gateway (`new-devenv-gateway.md`) and
the designs kept for later, such as remote control, the status widget
and scratch checkouts (`new-devenv-later.md`).

## 1. Summary

**The devenv should fit the work you are doing, not the other way round.**
Today there is one devenv for everyone: every service, started every time,
whatever the task. This plan lets each developer run only what they need,
start the rest on demand, and see what is going on, with little to
relearn: a shorter set of command names.

**What it costs today** (measured in section 3, listed in section 4)

- **11 GiB of memory for one workspace**, 13 GiB at the peak of its
  start, whether you edit SCSS, an RPC handler or Rust. No JVM has a
  heap limit, so each sizes itself to a quarter of the host's memory.
  A second workspace for a review or an agent costs the same again.
- **About three minutes of compiling at every start**, because the
  caches are deleted on purpose each time.
- **Services you are not using keep running.** Storybook's build
  compiles all day even with its window closed.
- **About 23 GB of disk per workspace.** The git clone is 3% of it; the
  rest is build output, and download caches that every workspace
  fetches again.
- **You find out late.** A broken build, a dead service or a stale
  compile after a branch switch shows up only when you look at the right
  tmux window.
- **Agents get in the way, and improvise.** Each one needs a full
  workspace started by hand first. Inside it they launch their own test
  JVMs and leave their own checkouts, which in ws1 stopped Serena's
  language servers from starting.

Most of this comes from a handful of specific defaults, not from the
bash script. Fixing them does not wait for the new command: the fixes
live in the scripts the container runs, which both commands use.

**The first release** (phase 2): `pdv`, a new command in Python that
replaces `manage.sh`'s devenv commands. With it a developer can start
just the frontend and the backend, open a file in the editor, and the
services left out use no memory and no CPU. A default start gives the
same workspace as today, and `manage.sh` keeps working unchanged until
its devenv commands are removed.

**A day with the new devenv**

| Moment | Today | With this plan |
|---|---|---|
| Starting the day | everything starts: 11 GiB, three minutes of compiling | only the services you list start. The cold compile stays by default; with the warm-cache setting the second start of the day is warm (target: under a minute) |
| Frontend work | a local backend, database and exporter you may not need | the frontend alone against a deployed backend: about 5.4 GiB |
| Backend work | the full frontend toolchain compiling beside you | the frontend compiled once and served as files: 2–3.5 GiB |
| Storybook, the exporter, the wasm or plugins watcher | always on, or a command typed by hand in a spare window | `pdv svc ensure storybook` when you need it, `pdv svc stop storybook` after; also from a tmux menu |
| Switching branch | restart everything to be safe | `pdv svc status` names the service whose dependencies changed since it started |
| Trying a Penpot flag | edit `config.js` by hand for the frontend and `_env` for the backend | add it to one `flags` list in your file; backend and frontend follow |
| Something breaks | look through the tmux windows | `pdv svc status` shows the failed service or build, and its log is a plain file |
| Running tests | a new JVM for every run, or Penpot's `test-repl` and `run-isolated` typed by hand in the container | one command: a warm test JVM for focused runs, a disposable database for full ones |
| Reviewing a pull request | stop your work, or start a second 11 GiB workspace | a second workspace with a compiled-once frontend, about 2 GiB, optionally with an empty database of its own |
| A branch with a migration | it changes the database every workspace shares | it runs against a database of its own |
| Giving an agent a task | start a workspace, then the agent, then watch the memory | `pdv agent claude --ws new`: you confirm the cost in your terminal, a lean workspace starts and the agent is launched in it; 6.5 GiB with a live frontend, 2 GiB without |
| Several agents at once | four full workspaces need 44 GiB | you and three agents with live frontends: about 27 GiB at today's sizes, an estimated 19–23 GiB with the heap limits, less when a task needs no frontend; `pdv ws list` lists every workspace with branch, memory and state |
| A 16 GB laptop | barely holds one workspace | one working workspace and a small second one, with a memory ceiling that keeps the laptop usable |

**How**

- **Start from `ref/pdv`**, a colleague's wrapper over `manage.sh` that
  already selects services, limits the heap, keeps the caches and
  handles rootless Docker. Each of its workarounds becomes part of
  `pdv` or a small pull request to Penpot's scripts, and its parity
  harness becomes the regression check of every phase (section 5.16).
- **A new command, `pdv`, in Python** (section 5.2). It replaces the
  devenv commands of `manage.sh` with a shorter set of its own, runs
  from any directory, and is tested. `manage.sh` is frozen meanwhile,
  keeps its release builds, and loses its devenv commands once `pdv`
  covers them.
- **A service command, `pdv svc`**, to start and stop services on
  demand. tmux stays as the UI. The same command works on the host,
  inside the container, and for agents (`--json`). Status is computed
  when asked; no background process watches the services.
- **Per-developer configuration** in one file: which services start,
  memory limits, profiles, Penpot flags, per-workspace overrides.
- **A database setting per workspace**: shared as today, an empty one
  of its own seeded with a user and an agent token, or one named by
  the developer (section 5.14). A copy of the current data comes later.
- **A deployed backend for work that needs no local one**: a frontend
  workspace can point at an environment such as `hourly.penpot.dev` and
  run no backend or database (section 5.15).
- **Agents in a workspace of their own**, started with
  `pdv agent --ws new` after the developer confirms (section 5.8), and
  a `test` command so they stop starting their own JVMs.
- **Several checkouts in one container** for those who work that way:
  `pdv serve` picks the checkout whose frontend nginx serves, with one
  backend for all (section 5.11).
- **Agents that test in the developer's own browser**, through browse,
  so a pull request gets a user-level test run before review (section
  5.13).

**What stays the same**

- *Which services run* does not change unless asked: `pdv ws start` with
  no parameters starts the same services in the same tmux session as
  `./manage.sh run-devenv`, which keeps working until its removal is
  announced. Moving to `pdv` is learning a shorter set of command
  names (section 5.17), not a new way of working.
- *What each service costs* improves for everyone: the heap limits and
  the shared download caches apply to whoever configures nothing.
- The one exception is the cache clear at every start, which stays on by
  decision (section 8): the three-minute start goes away only for a
  developer who opts in to warm caches.
- Everything else is opt-in.

**What it asks for**

- Python 3.11 or newer on the host, from phase 2, for `pdv`. Linux
  distributions in use ship it; macOS needs an install, as it already
  does for agentic mode (problem 29).
- The work comes in phases that each ship alone. The first release
  already lowers memory and lets developers drop services at start.
- Phase 2 does not start from zero. `ref/pdv` already does most of it
  outside the repository; the phase writes it again in `pdv`, inside
  Penpot, with tests.

**Order** (section 7): phase 0, independent fixes, any time → phase 1,
the baseline → phase 2, selective startup (the first release) → phase
3, services on demand → phase 4, chosen by need: browser tests by
agents first, then agent tooling, configuration and profiles,
databases of their own, disk and git, deeper frontend work. One image
release carries every image change of phases 0 to 2.

This is research and design: nothing in it is in the repository yet,
and only the `ref/pdv` part runs anywhere. The sizes above are sums of what
each service measures today (section 3.1), so they should only go down
with the heap limits. The targets, and everything the plan has read but
not run, are checked by spikes, each group just before the phase that
depends on it (section 9). Section 6 shows the result in use, by kind
of developer.

## 2. How it works today

```
./manage.sh run-devenv [--ws N] [--agentic]
  ├─ infra compose project  penpotdev-infra   postgres, valkey, rustfs, mailpit, ldap
  ├─ instance compose       penpotdev-wsN     one "main" container (nginx + caddy)
  └─ docker exec start-tmux.sh                creates every window up front
       0 frontend watch   pnpm watch:app  → wasm build, sass/assets watcher,
                                            shadow-cljs (main, worker, storybook), esbuild
       1 storybook        storybook dev (vite) + second sass/assets watcher
       2 exporter         shadow-cljs watch (second JVM) + node target/app.js
       3 backend          clojure -M -m app.main (third JVM)
       4 mcp              only with --agentic
       5 serena           only with --agentic
```

- **ws0** is the live repository, mounted into its container.
- **ws1+** are full copies under `~/.penpot/penpot_workspaces/wsN`: the
  `.git` directory is rsynced, then the working files. Each has its own
  container, its own home volume, and host ports offset by `10000·N`
  (maximum N is 5).
- All workspaces share one Postgres database, one object store and one
  Valkey server (a database number each).

Relevant files: `manage.sh` (1667 lines), `docker/devenv/files/start-tmux.sh`,
`docker/devenv/defaults.env`, `docker/devenv/docker-compose.{infra,main}.yml`,
`backend/scripts/_env`, `frontend/package.json` (`watch:*` scripts),
`frontend/scripts/{watch,watch-storybook,_helpers,_worker}.js`.

## 3. Measurements

Taken on this machine (12 cores, 31 GiB RAM, disk 92% full) in two
sessions: first with ws0 and ws1 as they happened to be running, then with
ws1 started fresh with every service (`run-devenv --ws 1 --agentic`) and
sampled every 10 s for 11 minutes.

### 3.1 Memory

**A full workspace** (ws1, `--agentic`, every service, cold start)

| Service | Processes | Steady | Peak at start |
|---|---|---|---|
| frontend | shadow-cljs JVM (main, worker, storybook) | 4.1 GiB | 4.4 GiB |
| frontend | esbuild, `build-libs.js`, `watch.js` | 0.75 GiB | 1.3 GiB |
| exporter | shadow-cljs JVM | 2.2 GiB | 2.5 GiB |
| exporter | `node target/app.js` | 1.0 GiB | 1.25 GiB |
| backend | `app.main` JVM | 0.85–1.3 GiB | **3.2 GiB** |
| storybook | Vite dev server, `watch-storybook.js` | 0.9 GiB | 1.3 GiB |
| mcp | `vite build --watch`, `node dist/index.js` | 0.13 GiB | 0.17 GiB |
| serena | Python server, rust-analyzer, TypeScript servers | 1.0 GiB | |
| serena | clojure-lsp — **abnormal in this run, see below** | | 8.5 GiB, then killed |
| wasm build | rustc, clang (transient) | — | 2.4 GiB |
| other | pnpm wrappers, nginx, caddy, tmux | 0.5 GiB | 1.1 GiB |
| **Whole container** | | **11.1 GiB** without language servers | **13.2 GiB** without Serena; 19.6 GiB with the failing clojure-lsp |

- The steady column is the average between minutes 4.5 and 8.5, when the
  language servers were down.
- **clojure-lsp failed to start, twice.** Serena waits 235 s for it and
  then kills it. Both times it had passed 8.4 GiB and was still working.
  The cause is in Serena's own log: the source paths it gave clojure-lsp
  included `tmp/wt-d/…`, `tmp/wt-c/…` and `tmp/wt-old/…`, the three
  worktrees an agent left in this workspace (section 3.4). ws1 has 7587
  Clojure source files against 1576 in ws0. `tmp/` is gitignored, but the
  scan for project files does not honour that. After the second failure
  Serena ran with no language servers at all.
- So the 8.5 GiB is not the normal cost. The normal one is ws0's: 1.5 GiB
  for clojure-lsp after 45 minutes, which with the other language
  servers makes 2–2.5 GiB for Serena as a whole. How high a normal
  indexing run peaks was not measured.
- The backend's start is a spike: 3.2 GiB in the first 90 seconds, then
  it releases memory.
- No export ran, so the exporter's Chromium pool (up to 5 browsers) is not
  in these numbers.
- With this one workspace up, the host had 26 GiB used and 14 GiB in
  swap.
- A colleague's figure for their machine is 15.6 GiB with every watcher
  running and 4.7 GiB with the frontend watchers off (section 5.16).

**ws0** (`--agentic`, 45 min uptime, storybook and exporter windows
closed by hand) — 7.4 GiB

| Service | Process | RSS |
|---|---|---|
| frontend | shadow-cljs JVM (`watch main worker storybook`) | 3365 MB (+862 MB swapped) |
| frontend | esbuild (libs watcher) | 336 MB |
| frontend | `watch.js`, `build-libs.js`, `concurrently`, pnpm wrappers | ~250 MB |
| backend | `app.main` JVM | 1205 MB (+184 MB swapped) |
| serena | clojure-lsp | 1515 MB |
| serena | rust-analyzer, 3 × TypeScript server, Python server | ~510 MB |
| mcp | `vite build --watch` + `node dist/index.js` | ~300 MB |
| base | nginx, caddy, tmux | ~80 MB |

**ws1 before the restart** (6 days uptime, frontend watcher stopped) —
2.4 GiB

| Process | RSS | Note |
|---|---|---|
| backend JVM | 615 MB (+598 MB swapped) | |
| kaocha test JVM #1 | 1561 MB | started with `-Xmx1536m` |
| kaocha test JVM #2 | 694 MB → 2010 MB in seconds | no limit, max heap 7.76 GiB, 387% CPU |
| serena | 96 MB | language servers not started yet |

Two test runs were going at once, launched through `docker exec`.

**JVM heap** (from `jcmd VM.flags` / `GC.heap_info`)

| JVM | Max heap | Committed | Used | GC |
|---|---|---|---|---|
| backend | 7.76 GiB (default) | 0.4–0.6 GiB | 0.2 GiB | Shenandoah generational |
| frontend shadow-cljs | 7.76 GiB (default) | 3.4–3.5 GiB | 1.3–2.4 GiB | G1 |
| exporter shadow-cljs | 7.76 GiB (default) | 2.1 GiB | 1.4 GiB | G1 |

- About half of the backend's memory is non-heap (classes, code cache,
  ~90 threads, buffers).
- Both shadow-cljs JVMs keep the heap they grew to during the cold
  compile, about twice what they use afterwards.
- clojure-lsp is a native binary, not one of these JVMs, and runs with no
  memory limit set.

**Shared infra**: rustfs 745 MB, postgres 142 MB, mailpit 28 MB, valkey
12 MB, ldap 5 MB.

### 3.2 Startup time (ws0 frontend window)

| Step | Time |
|---|---|
| `cargo clean` + full render-wasm build | 1 min 05 s |
| of which: emscripten system libraries regenerated (`/tmp/emsdk_cache`) | ~30 s |
| shadow-cljs `:main` (1273 files, 1253 compiled) | 102.96 s |
| shadow-cljs `:worker` (992 files, 990 compiled) | 104.14 s |
| shadow-cljs `:storybook` (546 files, 493 compiled) | 102.25 s |

The three builds run at the same time, so the frontend is usable about
3 min after the window starts, with all 12 cores busy.

The fresh ws1 start gave similar figures while everything else started
too: the three frontend builds took 90–92 s each (1281, 992 and 547
files), the exporter's wasm build 28 s and its shadow-cljs build 29 s
(366 files).

### 3.3 Disk (ws1)

17 GB in the workspace directory plus about 6 GB in its home volume.

| What | Size | Kind |
|---|---|---|
| `render-wasm/target` | 5.2 GB | build output; ~3 GB is in directories that look like leftovers of older build layouts (`target/debug`, `target/x86_64-…`, `target/wasm32-…`) |
| `tmp/` | 4.0 GB | agent scratch, including three git worktrees (below) |
| `backend/assets`, `backend/logs` | 2.1 GB | runtime data |
| `node_modules` (frontend, plugins, mcp, …) | 1.3 GB | dependencies |
| `.pnpm-store` | 1.0 GB | dependencies |
| `frontend/.shadow-cljs`, `resources/public`, common caches | 1.2 GB | build output |
| `.lsp`, `.clj-kondo` | 0.5 GB | tool caches |
| `.git` | 0.55 GB | the clone |
| tracked source | 0.3 GB | 6567 files |
| home volume: cargo registry 2.2, Playwright browsers 1.3, pnpm cache 0.8, node cache 0.5, Maven 0.4, clojure-lsp 0.2 | ~6 GB | download caches |

### 3.4 What agents do today

ws1 holds three git worktrees that an agent created under `tmp/` to test
other commits:

```
ws1/tmp/wt-old   1.8 GB   detached at 46b89c8abf   created 5 Nov
ws1/tmp/wt-c     443 MB   detached at 05dc241fd3   created 7 Nov
ws1/tmp/wt-d     303 MB   detached at 65efe6cbc2   created 6 Nov
```

Each has its own `node_modules` (frontend 671 MB, plugins 529 MB in the
largest). They share the workspace's test database. Nothing removed them,
and they are what stopped Serena from starting in this workspace
(section 3.1).

## 4. Problems found

### Memory

1. **No heap limit on any JVM.** `backend/scripts/_env` sets `JAVA_OPTS`
   without `-Xmx`; `frontend/deps.edn` and `exporter/deps.edn` set none.
   The containers have no memory limit either, so each JVM sizes itself
   from host RAM. Three places assign `JAVA_OPTS` outright: the image's
   `entrypoint.sh` (line 40, for every process the container starts),
   its `bashrc` (line 5, for every shell) and `_env` (line 86). So a
   limit passed in from outside is lost before the JVM starts.
2. **The shadow-cljs JVMs never give memory back** after the cold
   compile: each keeps about twice the heap it then uses.
3. **`:storybook` is compiled by the app watcher.** `watch:app:main` is
   `shadow-cljs watch main worker storybook`. Closing the storybook window
   only stops Vite; the 546-file build still recompiles on every change.
4. **Serena costs 2–2.5 GiB at rest**, mostly clojure-lsp, which runs
   with no memory limit and indexes during the cold start. `--agentic`
   turns on MCP and Serena together.
5. **Test runs spawn unlimited JVMs.** `scripts/ci` runs
   `clojure -M:dev:test` and `clojure -M:dev:shadow-cljs compile test` with
   default heap, and nothing stops two runs at once.
6. **The sass worker pool is sized to the core count**
   (`_helpers.js: maxWorkers: getCoreCount()`) while the work is limited
   to 4 at a time (`pLimit(4)`). The storybook watcher starts a second
   pool of the same size.
7. **No container limits.** A runaway compile in one workspace pushes the
   whole host into swap.

### Startup and compile time

8. **`watch:app` clears the shadow-cljs cache on every start**
   (`clear:shadow-cache`, commit `bebc189061`, Jan 2025): ~2700 file
   compiles each time.
9. **`watch:app` runs `cargo clean` on every start** (`clear:wasm`, commit
   `23b268b414`, Feb 2026). Cargo is incremental; an unchanged tree would
   build in seconds.
10. **The emscripten cache lives in `/tmp/emsdk_cache`**, lost when the
    container is removed. `stop-devenv` runs `compose down`, so every
    stop/start regenerates it. The same start re-downloads a rustup
    component.
11. **`:main` and `:worker` are separate builds with separate caches**, so
    most of `common/` and `app/` compiles twice (three times with
    storybook).
12. **The exporter also wipes its cache and `target/` on every start**, and
    runs a full watch JVM (2.2 GiB) even when nobody edits the exporter.
13. **The app watcher and the storybook watcher duplicate work**: both
    copy assets, build SVG sprites and compile templates into the same
    `resources/public`.

### Disk

14. **Every workspace downloads its own caches** (~6 GB): Maven, cargo
    registry, Playwright browsers, pnpm, node.
15. **Every workspace builds its own render-wasm** (5 GB, 65 s), even when
    it never touches that code.
16. **Each workspace is a full copy of `.git`**, and commits made in it
    must be fetched back by hand.
17. **Nothing shows or reclaims space**: stale build directories and agent
    scratch stay until someone looks.

### Agents

18. **No supported way to ask for a service.** The windows are created
    once, with the tmux session, and running `start-tmux.sh` again adds
    nothing. An agent can still do it by hand: `docker exec` into the
    container as `penpot` and open a tmux window with the service's
    command, or kill a window to stop one. But it has to know each
    service's directory and command, nothing tells it when the service is
    ready or that it failed, nothing records what was started, and a
    `docker exec` without the right user starts the service as root
    (problem 24).
19. **No sanctioned way to run tests**, so agents start their own JVMs
    (problem 5), sometimes two at once against one test database.
    Penpot has since added the pieces: `backend/scripts/test-repl` and
    the `clj_test` tool (2026-11-26), and `scripts/run-isolated`
    (2026-12-06). They run inside the container and cover the backend
    only; one command over every module, from the host, is still
    missing (section 5.7).
20. **No disposable checkout**, so agents build their own inside the
    workspace (section 3.4). Tools that scan the project then pick those
    copies up: in ws1 the Clojure language server got 4.6 times the
    source, passed 8.5 GiB and timed out twice, so the workspace has no
    language servers (section 3.1).
21. **The target workspace is easy to get wrong.** An agent working in ws1
    that forgets `--ws 1` acts on ws0.
22. **Logs live only in tmux scrollback.** Reading the compile output
    means capturing a pane.
23. **One browser for all workspaces.** The generated Playwright MCP
    config points every workspace at port 9222, and the developer starts
    that Chrome by hand. An agent inside the container cannot reach that
    browser at all: the container is on a bridge network, so
    `127.0.0.1:9222` there is the container's own loopback. (Read in the
    compose file, not run.)
24. **`docker exec` enters the container as root.** The container's
    default user is root (the entrypoint needs it), so an agent that runs
    `docker exec <container> <command>` without `-u penpot` compiles or
    tests as root and leaves root-owned build output in the mounted
    workspace. Later, processes running as `penpot` cannot overwrite or
    delete those files: this is why `rm -rf .shadow-cljs` failed with
    "Permission denied" under `builds/test` in ws0. No root-owned files
    were present in ws0, ws1 or ws2 when checked, so the damage is
    occasional, but each time it breaks the next cache clear or build.

### Maintainability and configuration

25. **`manage.sh` mixes two jobs**: devenv orchestration (~1100 lines) and
    the release build pipeline (~270 lines), plus ~220 lines of usage text
    and dispatch. Argument parsing is hand-written per command (`--ws` is
    parsed in five places). 27 commits since January.
26. **Per-instance values are computed by string functions and passed
    through `env -i`.** It works, but it is hard to test.
27. **No per-developer configuration.** The only knobs are flags and
    environment variables. `backend/scripts/_env.local` is gitignored, so
    `--sync` never copies it to ws1+.
28. **Docs, comments and code have drifted.**
    - `_env`, `docs/technical-guide/developer/devenv.md`, `mem:devenv/core`
      and `mem:prod-infra/core` say backend workers run only on ws0. The
      code runs them on every workspace, and that is correct (appendix A).
    - `mem:devenv/core` describes commands that do not exist
      (`run-devenv-shell`, `start-devenv`) and a per-instance `redis`
      service that is now the shared `valkey`.

    Fixed in Penpot by `3733e5c4a2` (2026-11-23): `_env`, the developer
    guide and `mem:devenv/core` now say workers run in every workspace,
    scoped by tenant (item 1.10, done).
29. **Agentic mode already needs Python 3.11 on the host.**
    `.devenv/scripts/merge-mcp-config.py` imports `tomllib` at module
    level, so `run-devenv --agentic` fails on older Pythons.
30. **Nothing notices a branch change.** After a switch that changes
    dependencies or backend code, the developer must know what to restart.

### Network

31. **Every published port listens on all interfaces**: the app, the MCP
    server, the MCP REPL (4403) and Serena. The opencode ports are the
    exception since `3568edacd4` (2026-12-06): the standalone server
    (14280) and the shared service (14180) are published on `127.0.0.1`
    only.

### Setups

32. **Rootless Docker is not handled.** The container user has no rights
    on the mounted repository there, and watchers fail with `EACCES`
    unless ACLs are granted first. `ref/pdv` does that today; `manage.sh` does
    not (section 5.16).

### Data

33. **Every workspace shares one database and one bucket, with no
    alternative.** A branch that adds a schema migration or bumps the file
    data version changes the data every other workspace uses, and an
    agent's destructive test acts on everyone's files (section 5.14).

### Missing services

34. **Two watchers exist only as commands typed by hand**: the plugins
    runtime (`build:watch`) and the renderer (`render-wasm/watch`).
    Without them, a change to either reaches the application only after
    a manual rebuild. `PENPOT_PLUGIN_DEV` is passed to the tmux start
    script and read by nothing.
35. **A frontend workspace always brings its own backend and infra**,
    even for work that could run against a deployed one.

### Agent start order

36. **The workspace must exist before the agent starts.** MCP addresses
    are per-workspace ports, written into the agent's configuration at
    launch. An agent cannot decide it needs a workspace, start one and
    then reach its tools: the client does not pick up servers that
    appear later. The roadmap keeps this order and makes it cheaper
    (section 5.8); reversing it needs the MCP gateway, a separate
    proposal (`new-devenv-gateway.md`).

### Start-up, image and untracked files

These nine come from `ref/pdv`, which works around each one (section 5.16).
Those marked "seen here" were checked in this repository; the others
are its author's report.

37. **A container left on a removed Docker network is started again as
    it is.** Compose reuses a container by name. When the network it was
    attached to is gone (after `drop-devenv`, or a restart of the Docker
    daemon), nginx fails its first name lookup and the container exits,
    and every later start repeats it.
38. **A start that fails says nothing.** `run-devenv` waits for the tmux
    session only with `--attach`, and checks neither that the container
    stays up nor that nginx answers. No command lists the instances with
    their state. (Seen here.)
39. **Every `manage.sh` call adds a `safe.directory` line to the global
    git configuration**, so the file grows by one line per call. (Seen
    here. Fixed in Penpot by pull request #12667, merged 2026-11-27;
    item 1.18 is done.)
40. **The cargo home depends on how a command enters the container.**
    The image's environment names `/opt/cargo`, which belongs to root.
    The entrypoint copies it to `~/.cargo` and `bashrc` points shells
    there, but a command run through `docker exec` does not read
    `bashrc` and keeps `/opt/cargo`. `ref/pdv`'s author reports render-wasm
    builds that fail with "Permission denied" when they need a crate
    missing from the vendored set. (The files were read here; the
    failure was not reproduced.)
41. **Nothing says the image is old.** A container keeps the image it
    was created with, and the local image can be behind the registry.
    It shows up later as a toolchain error.
42. **`config.js` is made by hand and easy to lose.** The frontend turns
    MCP on only through `frontend/resources/public/js/config.js`. The
    file is gitignored, `run-devenv --agentic` stops when it is missing,
    a wsN gets it only in its first sync, and `frontend/scripts/build`
    removes the directory it lives in. The backend takes its flags from
    another place, `backend/scripts/_env`, so a flag set for one side
    does not reach the other. (Seen here.)
43. **clojure-lsp reports every RPC handler as an unused public var.**
    The `sv/defmethod` hook rewrote the call as a gensym `declare`, so
    `:exclude-when-defined-by` for the macro could not match (spike
    0.27). Fixed by expanding like the real macro (`def sm$name`) and
    excluding `sm$` under `:clojure-lsp/unused-public-var` in
    `.clj-kondo/config.edn` (item 1.22).
44. **The skills link exists only in copied workspaces.** Claude Code
    reads skills from `.claude/skills`; the repository keeps them in
    `.agents/skills` and ignores `/.claude`. `manage.sh` creates the
    link when it copies a wsN, so ws0 and a git worktree have none.
    Accepted as local setup: each developer keeps their own Claude
    layout; the repository does not commit the link (D33; item 1.23
    dropped). (Seen here.)
45. **tmux settings do not survive a start.** The entrypoint copies the
    image's `tmux.conf` over `~/.tmux.conf` every time, with the mouse
    off. (Seen here.)

### Found when checking the plan against the repository

46. **Dependencies are installed twice at start, and again at every
    restart.** `start-tmux.sh` runs `frontend/scripts/setup` and
    `exporter/scripts/setup` (`pnpm install`) before the windows open,
    then `frontend/scripts/watch` runs `pnpm install` again in the
    frontend window and in storybook's, and at every restart of either.
    The exporter and frontend setup run even when nobody will use those
    windows. (Seen here.)
47. **The media processor has no place in the devenv.** `media-processor/`
    is an HTTP service the backend can call
    (`PENPOT_MEDIA_PROCESSING_SERVICE_URI=http://localhost:6065` in
    `_env`), but no window starts it, and `_env` turns remote processing
    off. Trying it means a spare window and a flag change by hand.
    (Seen here.)
48. **Workspaces share one browser session.** Every workspace serves
    `https://localhost` on its own port, and browsers scope cookies by
    host and path, not port. The backend's session cookie is
    `auth-token` on path `/` (`backend/src/app/config.clj`,
    `backend/src/app/http/session.clj`). Logging in to one workspace
    replaces the session of another, and logging out of one clears it
    for all. With the shared database that goes unnoticed, since the
    users are the same; with a database of its own, or a deployed
    backend, it does not (sections 5.14 and 5.15). (Read in the code,
    not run.)
49. **The image and the branch start a workspace together.**
    `start-tmux.sh` is baked into the image
    (`docker/devenv/Dockerfile:595`), while the scripts it calls come
    from the branch mounted in the container. An older image with a
    newer branch, or the reverse, can start a workspace that neither
    side expected (section 5.4, "Who owns startup").

### Found in `ref/pdv` after the first reading

`ref/pdv`'s changes up to `0ca38d7` (2026-11-18) work around three more. They
were read in `ref/pdv` and in this repository, not run.

50. **The backend calls an admin console that no devenv runs.** The
    `admin-console` flag is on by default (`common/src/app/common/flags.cljc`),
    and the backend calls `PENPOT_ADMIN_CONSOLE_URI`, which `_env` points
    at a service nothing starts. `ref/pdv`'s author reports that every profile
    read then fails with "nitrate is unreachable". The frontend already
    turns the flag off when `PENPOT_DEVENV=true`
    (`frontend/src/app/config.cljs`); the backend has no such default.
    (The code was read here; the failure was not reproduced.) Fixed in
    Penpot by `f7e61b8053` (2026-11-19): `_env` lists
    `disable-admin-console` among its own flags (item 1.27, done).
51. **`stop-devenv` leaves stopped containers behind.** It picks its
    targets from `list-running-instances`, which reads `docker ps`. A
    container stopped by a Docker daemon restart or a host shutdown is
    never removed, and its next start meets the old container.
52. **A start from another checkout recreates the shared Postgres.**
    `docker-compose.infra.yml` mounts `postgresql.conf` and the init
    script by a path relative to the checkout. `ensure-infra-up` from
    another checkout (any wsN copy, or a worktree) sees a changed
    configuration and recreates Postgres, which drops the connections of
    every running backend. When the checkout that started it is removed,
    the container cannot start again. (The compose file was read here.)

### Found in `ref/pdv` and Penpot at `e58008e` and `9333065`

`ref/pdv` up to `e58008e` (2026-12-09) adds development tools that work
around six more; Penpot's own test notes, up to `9333065`
(2026-12-10), record problem 58 as well. Read, not run.

53. **Shenandoah can break keyword identity in the backend.** `_env`
    selects Shenandoah in its generational mode. `ref/pdv`'s author reports
    that under heap pressure a keyword compiled into the backend stops
    being the interned instance, so lookups such as `(:family-id row)`
    read nil until the JVM restarts. The errors look like data errors
    ("uuid or number allowed", a `NullPointerException`). G1, which the
    release image runs, does not show it. Spike 0.31 did not reproduce
    it on Zulu 27.28; `_env` keeps Shenandoah and item 1.30 is dropped
    (D34).
54. **An editor on the host cannot reach the backend's nREPL.** The
    compose file publishes no nREPL port, and the server on 6064 has
    the default handler only, so CIDER cannot find definitions, show
    docs or debug.
55. **The image ships no clojure-lsp.** An editor that wants the
    container's classpath has only the binary Serena downloads into
    the home volume, which only an agentic start provides.
56. **A frontend release build breaks the tree for the host.**
    `frontend/scripts/build` deletes `resources/public` and makes it
    again as the container user. `config.js` is gone, and under
    rootless Docker the host can no longer write the directory.
57. **Nothing says what bundle the UI serves without a watcher.** With
    the frontend watcher stopped, nginx serves whatever is under
    `resources/public/js`: nothing (a blank page), the watcher's dev
    build, whose devtools client shows a red "Reconnecting..." overlay
    once the watcher is gone, or a release bundle older than the source.
    Since `ef5e7e7083` (2026-12-04) a release build writes its bundle
    under `js/<version>/`, and the watcher keeps `js/main.js`.
    `select-worktree` (section 5.11) checks for `js/main.js` only, so it
    refuses a checkout built by `frontend/scripts/build` alone, and
    accepts a dev build whatever its age.
58. **Backend tests on a shared cluster fail without a defect.** The
    audit consumers read only below the oldest transaction still open
    in the whole Postgres cluster, and transaction ids are cluster-wide.
    A transaction open in any database, another workspace's test run
    included, holds them back, and the audit-consumer, GC and
    `rpc-audit` tests fail. A lock per test database does not prevent
    it. Penpot's `mem:backend/testing` and `ref/pdv`'s manual both record it.
59. **An in-JVM restart can leave the backend half dead.**
    `(app.main/restart)` reloads the vendored promesa under live
    channels and can park the message bus loop; graph sync, websocket
    notifications and realtime collaboration then stay dead until the
    process restarts. (`ref/pdv`'s author's report.)

### Found in Penpot at `45cdf36`

Penpot up to `45cdf36` (2026-12-11) adds no problem to this list; `ref/pdv`
has no commit after `e58008e`. Three changes move parts of the design.
Read, not run.

- `select-worktree` (`6510146edf`, pull request #13704) points the
  devenv's nginx at another built checkout, through an included file.
  It changes workdir mode (section 5.11), the nginx step of the
  deployed backend (section 5.15) and what `pdv svc status` reports
  (section 5.5).
- The exporter's `build:test` builds the renderer first
  (`85742c04b9`), which `test exporter` must also do (section 5.7).
- Release builds put their bundle under `js/<version>/`
  (`ef5e7e7083`; problem 57).

## 5. Design

### 5.1 Concepts and principles

| Term | Meaning |
|---|---|
| **Workspace** (`wsN`) | A checkout plus its container. ws0 is the live repository. |
| **Service** | Something the devenv runs inside a workspace that keeps running until stopped: a watcher or a server. `frontend`, `storybook`, `exporter`, `backend`, `mcp`, `serena`, `media-processor`, `wasm`, `plugins`, `frontend-tests`, `testjvm`, `browser`. Builds, installs and test runs are not services: they are the repository's own scripts, called directly. |
| **Mode** | How a service in the list runs. `frontend`: `watch`, `static`. `exporter`: `watch`, `run`. `backend`: `local`, `remote`. A service outside the list does not run. |
| **Profile** | A named set of services and settings (for example `agent`). |
| **`pdv`** | The new command this plan builds (section 5.2). The colleague's tool it starts from is `ref/pdv`. |
| **Status** | What `pdv svc status` and `pdv ws list` compute when asked, from tmux, ports, log files and the container's cgroup. Nothing runs in the background to keep it. |

Principles:

1. **Same services by default.** No parameters, no local config: `pdv
   run` starts what `./manage.sh run-devenv` starts today, on every
   workspace. A different default is one line in the developer's own
   file (section 5.3).
2. **Cheaper for everyone by default.** Memory limits and compile fixes
   are not behind a flag in pdv: pdv sets them on every start (D42,
   D43).
3. **One CLI, both sides.** Every command works on the host and inside the
   container with the same output, because agents run in both places.
4. **The CLI is the API.** The tmux menu, scripts and agents all go
   through it; there is no second implementation to keep in step.
5. **Nothing new on the host unless it pays for itself.** Python 3.11
   is the one addition, because `pdv` is written in it. No package
   manager, no lockfile and no other tool until a feature needs one.
6. **Never remove data without being asked.**
7. **The developer decides what is expensive.** A workspace for an
   agent starts only after the developer confirms it.
8. **Write each feature once.** Nothing is built in bash to be ported
   and then replaced.
9. **Penpot's scripts change behind a variable** (D43). A change to a
   script in Penpot is selected by a variable whose default is today's
   behaviour; pdv sets the variable. `manage.sh` and a start by hand
   keep today's devenv until they set it.

### 5.2 The CLI: `pdv`

**A new command, in Python** (D19, D20). `pdv` replaces the devenv
commands of `manage.sh` with a set of its own (section 5.17). It is
not a drop-in replacement: it keeps what the devenv does, and drops
what is there for compatibility only. Python 3.11 or newer, the
standard library only: no package manager, no lockfile. The
configuration file is TOML, read with `tomllib`. nREPL calls (the
shadow-cljs servers, the test JVM) go through a small bencode client
of its own.

**It ships first** (D21). Phase 2 is `pdv`'s first release: the
commands that replace `manage.sh`'s devenv commands, with `--services`
among them. The scripts the container runs stay bash: the branch's
`start-workspace.sh`, the watch scripts, `_env`, `start-dev`. They read
`PENPOT_DEVENV_*` variables and do not care which command started them.
`pdv svc` (phase 3) is part of `pdv`: on the host, `pdv svc` runs the same
code inside the container through `docker exec -u penpot`.

**Where it lives, and how it is found** (D23, D39). The code is in a
repository of its own, in its `devenv/` folder; Penpot gets only the
changes to its own files (the image, the start path, the watch scripts).
One `pdv` serves every checkout and every branch, so it checks for what
it needs from the checkout and the image, and names what is missing.
In Penpot, `docker/devenv/` builds the image and holds the files it
copies, and `.devenv/` holds agentic mode's files and, ignored by git, a
workspace's runtime state (logs, locks, `config.env`). The command on
the `PATH` is a small launcher, installed once by a script in `pdv`'s
repository. The launcher finds the checkout, as `ref/pdv` does, in this
order:

1. `--repo PATH`,
2. `PENPOT_REPO`,
3. the Penpot checkout of the current directory (its git top level,
   when it has `docker/devenv/`), a workspace copy or a linked
   worktree included,
4. the `repo` key of the developer's file (section 5.3).

It then runs `pdv`'s own code against that checkout. `./pdv` at the
root of `pdv`'s repository runs it uninstalled. A checkout that is a
workspace copy (under `PENPOT_WORKSPACES_DIR/wsN`), or the checkout a
`wsN` slot links to, makes `wsN` the default workspace however it was
found, so an agent in its slot cannot act on ws0 by leaving out `--ws`.
`pdv ws start --ws 0` from a copy is refused, since ws0 mounts the
checkout `pdv` acts on; ws0 is started from the main checkout, or
with `--repo`, `PENPOT_REPO` or the `repo` key naming it (D32). So `pdv` works from any directory: from a folder that holds Penpot, a fork and other projects,
as Andrey works, the configured `repo` answers. A checkout older than
what a command needs gets today's start, or a message that names what
to update. With a Python older than 3.11, the launcher says how to
install one and stops. How `pdv` runs inside the container, so the same
commands work there (principle 3), is open (section 8).

**`manage.sh` is frozen** (D22). It gets no new work. Its release
builds (`build-*-bundle`, `build-*-docker-image`, `version`) stay,
because CI calls them and they are not the devenv. Its devenv commands
keep working until `pdv` covers every one; then they print where they
went for one release, and are removed (item 3.9). Until then, a change
to a shared file (the image, the compose files, the branch's scripts)
keeps `./manage.sh run-devenv` working, and the parity harness checks
both commands.

```
devenv/
  launcher                 the command on the PATH: finds the checkout, runs pdv on it
  config                   config layers → one resolved configuration → config.env
  instance                 Instance(n): ports, names, paths, db numbers (pure)
  compose                  docker compose calls for infra and instances
  workspace                workspace creation, sync, slot allocation
  services                 service registry and svc
  agents                   pdv agent, client settings
  tests/                   unit tests
```

`instance` replaces `manage.sh`'s `instance-port`,
`instance-env-overrides`, `instance-test-db-name` and friends with one
value. It is the part most worth testing: port arithmetic, the 16-bit
overflow rule, names.

Tests: unit tests for the pure parts, and a check that the compose
command lines `pdv` builds match those of `manage.sh` for ws0, ws1 and
ws5, as long as `manage.sh` has them. The parity harness that comes
from `ref/pdv` (section 5.16) checks the result and not the command:
it starts a workspace and compares container state, published ports,
mounts and tmux windows with a recorded reference. It does not depend
on the language of what it tests. Anything that touches files shared
between host and container is tried on both rootful and rootless
Docker (section 5.16).

**Files shared between host and container.** `config.env`, the logs and
the lock files live in the workspace mount, written from one side and
read from the other.

- Every file the CLI writes is written to a temporary name in the same
  directory and renamed over the old one, so a reader never sees half a
  file. Mode `0664`, so the other side can replace it on rootless Docker
  (section 5.16).
- Every lock is `flock` on a dedicated lock file. The kernel releases it
  when the holder dies, so a killed process leaves no stale lock. Locks
  for one workspace live in `<workspace>/.devenv/locks/`; locks for the
  machine, such as slot reservation, in `~/.penpot/locks/`.
- `config.env` carries a first line with its format version; a reader
  that does not know the version stops with a message.

### 5.3 Configuration

**Before the configuration file** (phases 2 and 3), settings are
`PENPOT_DEVENV_*` environment variables with defaults in the scripts
that read them, plus flags of `pdv ws start`. The file of this section
comes in phase 4B and writes the same variables.

**Layers**, later wins:

1. `docker/devenv/defaults.env` — as today, still read by compose.
2. `docker/devenv/devenv.toml` — committed defaults.
3. `~/.config/pdv/config.toml` — the developer's own file, written by
   hand; no program writes it. It lives outside every checkout, so it
   serves all of them, every workspace and `pdv` run from any directory
   (D23).
4. Environment variables and command-line flags.

The format is TOML (section 5.2). Each file is checked when it is
read, so a misspelt key or a wrong value is an error that names the
file and the key, not a silent default.

**How settings reach the container.** A workspace's container cannot see
the developer's file, and the scripts inside it are bash. So the host
resolves the layers and writes the result to
`<workspace>/.devenv/config.env`, a plain `KEY=VALUE` file inside the
repository mount, written atomically (section 5.2). The scripts in the
container (`_env`, `scripts/watch`, `pdv svc`) read that file when a service
starts. Consequences:

- The contract between configuration and scripts is a set of
  `PENPOT_DEVENV_*` variables. Each has a default in the script that uses
  it, so everything works with no file at all.
- A changed setting takes effect at the next start of that service; the
  container is not recreated. Settings that belong to the container itself
  (`memory`, `bind`, `database`) need a stop and start.
- `pdv config --ws N` prints the resolved values and where each came
  from.

**Keys**

| Section | Key | Values | Default |
|---|---|---|---|
| `[defaults]` | `profile` | a profile name | `full` |
| `[defaults]` | `services` | list, each service with its mode when not the first (`frontend:static`); not with `profile` | from the profile: `frontend, storybook, exporter, backend` |
| `[defaults]` | `backend_uri` | address of a deployed backend, for `backend:remote` in the list; also in a profile and `[ws.N]` | none |
| `[defaults]` | `database` | `shared`, `own`, or a database name (section 5.14) | `shared` |
| `[defaults]` | `flags` | list of Penpot flags, `enable-…` or `disable-…`; joined across layers, not replaced | none |
| `[backend]` | `heap` | size | to be measured (~1g) |
| `[backend]` | `db_pool` | number | 20, as today |
| `[frontend]` | `shadow_heap` | size | to be measured (2–3g) |
| `[frontend]` | `clean_cache` | `always`, `auto`, `never` | `auto` (D47) |
| `[exporter]` | `shadow_heap` | size | to be measured (1.5–2g) |
| `[serena]` | `languages` | list | `clojure, typescript, rust` |
| `[serena]` | `lsp_heap` | size | to be measured |
| `[tests]` | `heap` | size | `1536m` |
| `[tests]` | `max_parallel` | number | 1 |
| `[agents]` | `default_profile` | a profile name | `agent` |
| `[container]` | `memory` | size | none |
| `[container]` | `bind` | address | `0.0.0.0` |
| `[container]` | `workdir` | a host directory, mounted at `/home/penpot/workdir`; its `penpot` is ws0's checkout (workdir mode, section 5.11) | none |
| `[container]` | `opencode_config` | a host directory, mounted as the container's `~/.config/opencode` | none |
| `[container]` | `mounts` | a list of `HOST[:CONTAINER][:ro]`, each a host directory mounted in the container, by default at `/home/penpot/mnt/<name>` (item 4B.7) | none |
| `[pdv]` | `repo` | the main checkout, used when `pdv` runs outside any checkout (section 5.2); developer's file only | none |
| `[ws.N]` | any key, as `section.key`; the keys of `[defaults]` are written bare | | overrides for one workspace |
| `[profile.NAME]` | any key, written the same way | | a named set. In the developer's file, a table with a shipped profile's name adds to it key by key |

**Example** of a developer's file:

```toml
# ~/.config/pdv/config.toml

[pdv]
repo = "~/code/penpot"

[defaults]
services = ["frontend", "backend"]

[frontend]
clean_cache = "auto"

[container]
memory = "8g"
opencode_config = "~/code/penpot-opencode"   # mounted at every start

[ws.1]
services = ["frontend", "backend", "mcp"]
frontend.mode = "static"
flags = ["disable-rpc-rlimit"]

# A profile of the developer's own, next to the shipped ones.
[profile.light]
services = ["frontend", "backend", "mcp"]
frontend.mode = "static"
flags = ["disable-onboarding"]

# Flags added to the shipped `full` profile.
[profile.full]
flags = ["enable-subscriptions"]
```

**Flags of `pdv ws start`**

```
pdv ws start --services frontend,backend          # exactly these (phase 2)
pdv ws start --services frontend:static,backend   # with a mode (phase 3)
pdv ws start --clean                              # clear caches for this start
pdv ws start --ws 1 --profile agent               # phase 4B
pdv ws start --with storybook                     # phase 4B
pdv ws start --without storybook,exporter         # phase 4B
```

`--services` gives the whole list, like the `services` key, and is the
flag `ref/pdv`'s users already type. It is the one way to choose services in
the first release, so the combinations people use can be seen before
any profile is named. A name may carry its mode after a colon. `--with`
and `--without` add to or drop from the list a profile gives, and come
with the profiles. `--agentic` keeps doing what it does today and adds
`mcp` and `serena` to the list.

**Services and modes.** The `services` list says whether a service is
part of the workspace; its mode says how it runs. `frontend`,
`exporter` and `backend` have two modes each, and the first is the
default: `watch` or `static`, `watch` or `run`, `local` or `remote`.
The mode is written with the service in the list, `frontend:static`;
there is no mode key (D60, D76). A service outside the list does not
run, so there is no `off` mode: to drop a service, leave it out of the
list. The `backend` profile is `services = ["frontend:static",
"backend"]`: a backend, plus a frontend compiled once and served as
files.

**Profiles.** The committed file ships four: `full`, `frontend`,
`backend` and `agent` (section 6). Everything else is a service list,
a mode or a flag of `pdv ws start`. A combination that keeps coming up
becomes a profile later. Profiles are for every kind of contributor: a
named set is easier than a service list for someone who does not know
the services, and it is the one way agents ask for a set (D26).

A profile with no services is a shell in the container with nothing
started, which is how some developers work: they start what they need
by hand, or run their agent there. One line makes it their default:

```toml
[profile.shell]
services = []

[defaults]
profile = "shell"
```

**A profile never names something the code does not have.** A service or
a key that does not exist is an error, in a profile as anywhere else; it
is not skipped. A test loads every committed profile, so the file cannot
get ahead of the code.

**Penpot flags.** Today the backend and the frontend take their flags
from two places. The backend reads `PENPOT_FLAGS`, which
`backend/scripts/_env` builds: 35 words written in the script. The
frontend reads `penpotFlags` from `config.js`, a file made by hand
(problem 42). A flag set for one side does not reach the other. Here
one list feeds both, as in the production compose file, where one
`PENPOT_FLAGS` goes to the frontend, the backend and the exporter.

- **A `flags` key**: a list of `enable-…` and `disable-…` words, valid
  in `[defaults]`, in a profile and in `[ws.N]`, edited by hand. A
  developer's flags live in their own file, and a profile carries the
  flags its work needs. Unlike other keys, the layers are joined in
  order and not replaced. Penpot reads flags from left to right and the
  last word wins, so a workspace can `disable-` what a profile
  `enable-`s. `--agentic` adds `enable-mcp`, as today.
- **The `mcp` service brings its flag.** The frontend connects to the
  MCP server only with `enable-mcp`, so the two go together. A service
  list with `mcp` puts `enable-mcp` in the resolved flags. `pdv svc ensure
  mcp` in a running workspace adds it and rewrites `config.js`; the
  page needs a reload. The other direction stays as today: a session
  `PENPOT_FLAGS` with `enable-mcp` adds the `mcp` service.
- **Backend flags are in the same list**: there is no key per side. The
  words in `_env` stay where they are, as the devenv's base, and reach
  the backend only. So a workspace with no configuration behaves as
  today. The configured list goes after them, and a profile can turn
  any of them off: `disable-backend-asserts`, `disable-rpc-rlimit`.
- **The order** that decides a flag: Penpot's defaults in `flags.cljc`,
  the devenv's base (backend only), `[defaults]`, the profile, `[ws.N]`,
  and last a `PENPOT_FLAGS` set for the session.
- **How the list arrives.** The resolved list goes into `config.env` as
  `PENPOT_FLAGS`. `_env` puts it after its own words; today the incoming
  value comes first, so the words `_env` lists override it. The
  `penpotFlags` line of `config.js` is written from the same value when
  the frontend service starts. The file's other lines are kept, as the
  production image's entrypoint does. A `penpotFlags` line written by
  hand is left alone until the configuration says something about
  flags: with no `flags` key in any layer, the devenv does not take it
  over. A service that brings a flag, the mcp service's `enable-mcp`,
  adds its word to the hand-written line and keeps the others (D58).
  The first time the configuration takes the line
  over, it keeps the old file as `config.js.bak` and prints the words
  the configuration does not carry, to add to the `flags` key. The line
  it writes ends with a comment that marks it as managed, which is how
  it tells its own line from a hand-written one. The frontend reads the
  line when the page loads, so a reload is enough; the backend needs a
  restart.
- **Names are not checked against `flags.cljc`.** That file is not the
  whole list: `backend-asserts` is read only by
  `backend/src/app/config.clj`, and `export-file-v3`,
  `fdata-objects-map`, `feature-render-wasm` and
  `feature-fdata-pointer-map` are in use but missing from its
  `all-flags`. A word is passed through as written, and Penpot ignores
  one it does not know.

`pdv`'s first release ships one step alone (item 1.21): `config.js`
written from the `PENPOT_FLAGS` variable when it is missing. The `flags` key comes with
the configuration file in phase 4B.

**What changes for someone who configures nothing**

| | Default |
|---|---|
| Services started | same as today |
| Tools needed on the host | Python 3.11 for `pdv`; `manage.sh` needs nothing new |
| Rootless Docker | works with no manual step: write access is granted at start |
| A container left on a removed network | recreated at start, volumes kept |
| `config.js` for agentic mode | written from `PENPOT_FLAGS` when missing |
| Heap limits on backend, shadow-cljs and test JVMs | on |
| shadow-cljs JVM returns memory after the compile peak | on |
| `:storybook` build runs only while the storybook service runs | on |
| Sass worker pool limited to 4 | on |
| Download caches shared between workspaces | on |
| Serena analyses only the real source paths; clojure-lsp has a memory limit | on |
| Service logs written to `.devenv/logs/` | on, from phase 3 |
| `pdv svc status` warns when a service's dependencies changed since it started | on, from phase 3 |
| Cache clear on every start | **off**: the caches are kept unless the dependencies changed (`clean_cache = "auto"`, D47); `manage.sh` still clears |
| Ports bound to all interfaces | **unchanged** |
| One database shared by all workspaces | **unchanged** (`database = "shared"`) |
| How an agent is launched | **unchanged**: `pdv agent <client> --ws N` does what `start-coding-agent` does; `--ws new` is added |

### 5.4 Services

**Registry.** Each service is described once, in the CLI's code
(`devenv/services`). Developers choose services in the config
file; they do not define new ones, so plain data in code needs no parser
and is checked by the tests. Every entry is a daemon: something that
keeps running until stopped. Builds, installs and test runs are not in
the registry; the repository's scripts already do them, and the CLI
calls those scripts. Abridged, in Python syntax:

```python
SERVICES = [
    Service(
        name="frontend",
        cwd="frontend",
        command="./scripts/watch app",
        ready_port=3448,
        shadow_builds=("main", "worker"),
        modes=("watch", "static"),
    ),
    Service(
        name="storybook",
        cwd="frontend",
        command="./scripts/watch storybook",
        needs=("frontend:watch",),
        shadow_builds=("storybook",),
        ready_port=3451,
        url="http://localhost:{storybook_port}",
    ),
    Service(
        name="backend",
        cwd="backend",
        command="./scripts/start-dev",
        ready_port=6060,
    ),
    Service(
        name="media-processor",
        cwd="media-processor",
        command="pnpm run start:dev",
        ready_port=6065,
    ),
    # Recompiles the renderer on every Rust change.
    Service(
        name="wasm",
        cwd="render-wasm",
        command="./watch frontend",
        ready_log="DONE",
    ),
    # Recompiles and reruns the frontend unit tests on every change.
    Service(
        name="frontend-tests",
        cwd="frontend",
        command="nodemon -C -d 2 -w target/tests --exec 'node target/tests/test.js'",
        needs=("frontend:watch",),
        shadow_builds=("test",),
        ready_log=r"Ran \d+ tests",
    ),
]
```

- **`wasm`** runs the script that is already in the repository
  (`render-wasm/watch`). It has no port, so it is ready when its log
  prints the line the script ends each build with.
- **`frontend-tests`** replaces `pnpm run watch:test`, which starts a
  second shadow-cljs JVM. It keeps the `:test` build in the frontend's
  shadow-cljs server while it runs, the mechanism `storybook` uses, and
  the only new process is the small one that reruns the tests.
- **`media-processor`** is the HTTP service in `media-processor/`.
  `backend/scripts/_env` already points the backend at it
  (`PENPOT_MEDIA_PROCESSING_SERVICE_URI=http://localhost:6065`, with the
  shared key), and turns remote processing off with
  `disable-remote-media-processing`, so the backend processes media
  itself unless a developer enables it. The service lets them do that
  without a spare window; enabling it also needs
  `enable-remote-media-processing` in the flags.
- All three are off by default: `pdv svc ensure wasm`, or a line in the
  service list.

The fields used here are the whole vocabulary: a command and where to
run it; what it needs; which builds it wants from the shadow-cljs
server; how to tell it is ready (a port, a log line, and the first
compile of its builds).

**Command**

```
pdv svc status [--json]         name, state, mode, pid, memory, uptime, url, build
pdv svc start <name>...         start, return immediately
pdv svc ensure <name>...        start if needed, wait until ready, print url
pdv svc stop <name>...
pdv svc restart <name> [--clean]
pdv svc logs <name> [--since 5m] [--follow]
pdv svc fix-permissions         make build files writable by penpot again
pdv svc browser screenshot      PNG of the headless browser (section 5.13)
```

On the host, `pdv svc … [--ws N]` runs the same code inside the
container through `docker exec -u penpot`. Inside the container there is
one workspace, so there is no `--ws`. On the host the default workspace is
inferred from the current directory: run from
`~/.penpot/penpot_workspaces/ws1`, the target is ws1. A slot linked to
a worktree is found the way `ref/pdv`'s tools find it: the git top level of
the current directory is matched against the tree each running
container's `/home/penpot/penpot` mount resolves to.

A service's `state` is one of (D29):

| State | Meaning |
|---|---|
| `stopped` | not selected, or stopped by `pdv svc stop`; it has no window |
| `installing` | its module's install is running, before the watcher starts |
| `starting` | its process runs, but its port, log line or first compile is not there yet; the build column says which |
| `ready` | its port or log line is there and its builds have compiled once |
| `failed` | it did not start, or its process died; the last log lines are kept |

A build that fails after the first compile leaves the service `ready`,
with the failure in its `build` field, because the watcher keeps
running and compiles again at the next save. The `mode` is reported
separately.

`pdv svc stop NAME` also stops the services that need NAME (storybook
and `frontend-tests` need `frontend:watch`), and says which it stopped.
Each stopped service's window is closed; its log stays in
`.devenv/logs/`.

`pdv svc restart` stops the service's process and starts it again in its
window. For the backend it never calls `(app.main/restart)`, which can
leave the message bus dead (problem 59).

**`pdv svc ensure`: the contract.** It is the one call an agent needs, so
every outcome has its exit status and its JSON:

| Outcome | Exit | `--json` |
|---|---|---|
| Ready | 0 | `{"name", "state": "ready", "url", "build": {"status": "ok"}}` |
| Running, but a build failed | 3 | `"state": "ready"`, `"build": {"status": "failed", "error": "<file:line message>"}`; the watcher stays alive and compiles again at the next save |
| Did not start, or died while starting | 4 | `"state": "failed"`, the last log lines |
| Not ready within its timeout | 5 | `"state": "starting"`, what it was waiting for; the service keeps starting |
| Unknown service, or not allowed in this mode | 2 | the reason |

- **Idempotent.** A second `ensure` on a ready service starts nothing and
  answers at once with the same JSON.
- **Concurrent calls start one service.** `ensure` and `start` take a
  per-service lock (`.devenv/locks/svc-<name>.lock`, section 5.2) before
  they look at the state, so two callers at once get one window; the
  second waits for the first's answer.
- **A fixed build turns ready.** After exit 3, the next `ensure` after a
  successful compile answers 0. `ensure` does not restart a watcher
  whose build failed.

**Process host: tmux.** Each running service is one tmux window, created
by `pdv svc start` and removed by `pdv svc stop`. `pdv ws attach` keeps working.

- `tmux pipe-pane` writes each window to
  `<workspace>/.devenv/logs/<service>.log`. The directory is inside the
  repository mount, so the same relative path works on the host and in the
  container: an agent on either side reads a log as a plain file.
- **The log is written as the pane prints it**, colours and redrawn
  progress lines included. The pipe prefixes each line with a host
  timestamp (`[YYYY-mm-ddTHH:MM:SS±zzzz]`) so `pdv svc logs --since`
  can filter; a line-buffered stamp is the only process between the
  pane and the file. `pdv svc logs`, `pdv svc status` and the readiness
  check strip escape sequences (and, for probes, the timestamp prefix)
  when they read the file. An agent that reads the file directly sees
  the stamped raw output.
- **Logs do not grow without end.** A log starts again when the service
  starts, with the previous one kept beside it as `<service>.log.1`.
  `clean logs` removes them.
- **What `.devenv/` holds is not tracked.** `.gitignore` gains
  `.devenv/logs/`, `.devenv/locks/`, `.devenv/run/`, `.devenv/config.env`
  and `.devenv/screenshots/`; only `/.devenv/mcp/` is ignored today.
  None of it is source, and the source paths given to the language
  servers (section 5.9) leave the directory out.
- **Two processes, one service.** The exporter in `watch` mode is a
  compiler and the Node process that runs its output. They stay two
  panes of one window, as today, and the service is `failed` when
  either ends.
- **Ready means usable.** An open port is not enough for the frontend:
  3448 is the shadow-cljs server, which answers as soon as the JVM is
  up, well before the first compile ends. A service with
  `shadow_builds` is ready when its port answers and each of those
  builds has finished a compile since the service started, read from
  the `Build completed` and `Build failure` lines of the log.
- State comes from tmux plus the readiness check. `pdv svc` starts a service
  as the window's own command and keeps the window when it ends
  (`remain-on-exit`), so tmux reports the exit and its status
  (`pane_dead`, `pane_dead_status`). `start-tmux.sh` types the command
  into a shell instead, and the shell outlives it: tmux then shows an
  idle shell and a running watcher alike, because the watch scripts are
  bash themselves. `ref/pdv` keeps the typed form, reads the pane's process
  tree to tell the two apart, and waits for the shell to finish loading
  the image's `bashrc` before it types. That check is the alternative
  if the team wants a shell left in every window.
- A service started as a window's command does not pass through an
  interactive shell, so `pdv svc` loads the environment of the image's
  `bashrc` itself (the emscripten setup, the cargo home, the paths). The
  same holds for anything run through `docker exec` (problem 40).
- **Arguments to the backend.** `backend/scripts/start-dev` runs
  `shift 1` before it passes `"$@"` to `app.main`, so the first argument
  it is given is dropped. `pdv svc` calls it with none; a change that passes
  arguments fixes the `shift` first.
- **A status window** shows `pdv svc status` for every service, running or
  stopped, refreshed every few seconds while the window is open. Today
  a stopped service is invisible.
- **A service menu** on a key binding (`display-menu`, available in the
  image's tmux 3.5a): pick a service to start, stop or restart.
- **Personal tmux settings** go in `~/.tmux.conf.local`, in the home
  volume. The image's `tmux.conf` loads that file last, as `bashrc`
  already does with `~/.bashrc.local`, so the mouse or a key binding
  survives a start (problem 45).

**Who owns startup.** `start-tmux.sh` is baked into the image
(`docker/devenv/Dockerfile:595`), while the watch scripts, `_env` and
`pdv` come from the branch mounted in the container. The two are
updated apart: a developer can run a new image on an old review branch,
or an old image on a new branch. So:

- **The branch owns startup.** The image's `start-tmux.sh` becomes a
  stub: when the mounted branch has
  `docker/devenv/files/start-workspace.sh` with a supported version line
  (`# devenv-start-version: 1`), it runs that file; otherwise it runs the
  legacy start, which opens today's windows. The branch's script needs a
  name of its own: `start-tmux.sh` is the file the image is built from,
  so it is the stub. The stub ships in the
  image release (section 7) before anything depends on it.
- **`pdv` checks before launching.** A service selection
  (`--services`, a profile) needs both the stub in the image and the
  branch-side script. `pdv` reads the image's devenv version label
  (the Dockerfile has only a `maintainer` label today; the image release
  adds this one) and the branch's script; when either is missing, it stops with a
  message that names what to update (`pdv image pull`, or the branch)
  before it creates the container. A start with no selection always
  works, on the legacy path if needed. `./manage.sh run-devenv` never
  makes a selection, so it always works.
- Both mixed combinations are tested: new image with an old branch
  (legacy windows, a selection refused), old image with a new branch (a
  selection refused before launch, a plain start as today).
- Once `pdv svc` exists, the branch's `start-workspace.sh` shrinks to
  "create the session, then `pdv svc start` the configured list".

**Service modes**

- `frontend.mode = "static"`: run once what `watch:app` does before it
  starts watching: the renderer (`build:wasm`), the assets
  (`build:app:assets`), the libraries (`build:app:libs`) and
  `shadow-cljs compile main worker`, by calling those scripts in the
  frontend's window. The window ends when the build does, and nginx
  serves `frontend/resources/public` as it already does. The build's
  result shows in `pdv svc status` as the frontend's build status. A
  backend-only workspace then runs no frontend process. `pdv svc ensure
  frontend` switches to `watch`. Shipped as `frontend:static`, written
  with the service in every list, `--services`, `pdv svc`, profiles and
  `config.toml`, in place of a `frontend.mode` key (D60).
- `exporter:run`: compile once, run `node target/app.js`, no watch
  JVM.
- `storybook`: its ClojureScript build starts inside the running
  shadow-cljs server (`shadow.cljs.devtools.api/watch`) when the service
  starts and stops with it (`stop-worker`). No second JVM. It needs the
  frontend in `watch` mode.
- `serena` is separate from `mcp`, and its language list is configurable,
  so rust-analyzer runs only when working on `render-wasm`.
- `wasm` is optional and runs `render-wasm/watch`, which rebuilds the
  renderer on every Rust change. Today a developer starts it by hand.
- `plugins` is optional and runs the plugins runtime's watcher
  (`pnpm --filter @penpot/plugins-runtime run build:watch` in
  `plugins/`). The frontend links that package and builds it once, in
  its `postinstall`; after that, a change to the runtime reaches the
  application only if someone starts this watcher by hand. The
  frontend's `watch:app:libs` picks the new `dist/` up into `libs.js`,
  and the application has it at the next page reload (spike 0.16); a
  `static` frontend has no such watcher.
  `manage.sh` passes a `PENPOT_PLUGIN_DEV` variable to the tmux start
  script, but nothing reads it.
- `backend.mode = "remote"` uses a deployed backend (section 5.15).

**Dependencies are installed once, before the watchers.** The start
script already runs `frontend/scripts/setup` and
`exporter/scripts/setup` (`pnpm install`, Playwright's Chromium) before
any window opens, and `frontend/scripts/watch` runs `pnpm install` again
in each window that uses it, the frontend's and storybook's. The install
leaves the watch script: the start runs each module's setup once, only
for the modules whose services are selected, and again only when `pdv
svc status` reports a changed lockfile (section 5.6). `pdv svc start
frontend` then starts the watcher alone. An install belongs to its
module, not to the service that asked for it: stopping one of two
services waiting on the frontend's install leaves it running, and it is
cancelled only when no selected service needs the module (D29).

**Shared infra follows the workspaces that need it.** Today
`stop-devenv` stops the shared infra only when it stops ws0, so stopping
the last of ws1–ws5 leaves it running, and starting ws1 alone starts
it. With `backend.mode = "remote"`, a workspace needs no infra at all.
The rule:

- `pdv ws start` starts the infra when the workspace has a local backend
  (or `testjvm`), and only then.
- Every `pdv ws stop` counts the running workspaces that still have a
  local backend, and stops the infra when the count is zero.
- `pdv svc ensure backend` in a workspace started without infra starts it
  first.
- A start never recreates infra that is running (problem 52): it starts
  only the infra services that are missing, with `--no-recreate`, so
  the backends already connected keep their connections. It recreates
  Postgres only when a mount source of the running container is gone,
  since that container could not start again. A change to the infra
  configuration takes effect once the infra has come down.
- `pdv ws stop` selects its targets from `docker ps -a`, so a container
  that stopped outside the devenv is removed too, with its volumes kept
  (problem 51).

Infra can follow the same idea through compose profiles: `ldap` is rarely
needed and could start on demand.

**Alternatives considered**

| Option | For | Against |
|---|---|---|
| tmux + registry (chosen) | smallest change; keeps attach, one terminal per service | status and readiness are our own code (~200 lines) |
| process-compose | built in: processes started on demand, readiness probes, dependencies, per-process logs, REST API, a TUI, an MCP server for agents | new binary in the image; its TUI replaces one terminal per service; its config must be generated from ours |
| one container per service | native start/stop, per-service memory limits | agents inside the container cannot control sibling containers; localhost wiring needs a shared network namespace |
| overmind | Procfile + tmux | cannot start a process that was left out at launch |
| zellij in place of tmux | layouts are declarative files, where `start-tmux.sh` is a list of commands; the mouse works by default | not in the image; the status window, the service menu and the pane checks are tmux calls to write again; offered as an option beside tmux, it means two versions of the status code |

The modes and the in-JVM storybook build need our own `pdv svc` layer
whichever process host sits below. With that layer, process-compose would
only replace the status and readiness code, at the price of a changed
daily workflow. The team is used to tmux and it causes no trouble.
process-compose stays the alternative to revisit if the tmux status code
proves unreliable; the registry and the `pdv svc` interface do not depend on
tmux. Zellij was proposed together with `ref/pdv`. It is not taken now, for
the reasons in the table; the registry would let it come later as a
second process host.

### 5.5 Status

**Computed when asked.** No process runs in the background to watch
the services. `pdv svc status` reads, at the moment it is called:

- each service's window from tmux (`list-panes`: `pane_dead`,
  `pane_dead_status`, the pid),
- its readiness port,
- the last `Build completed` or `Build failure` line of each shadow-cljs
  build in its log, with the error that follows a failure,
- the memory of each service's process tree and of the container
  (`/sys/fs/cgroup/memory.current`),
- the dependency stamps of section 5.6,
- whether the container's image is older than the local one (problem 41),
- the checkout nginx serves, from `/etc/nginx/penpot-checkout.conf`.
  When `select-worktree` has chosen another one (section 5.11), the
  frontend's build status describes a tree the browser does not load,
  so `pdv svc status` names the served checkout beside it.

```json
{
  "workspace": "ws1",
  "branch": "ws1/fix-text-editor",
  "memory_mb": 2410,
  "memory_limit_mb": 8192,
  "services": [
    {"name": "backend", "state": "ready", "rss_mb": 640,
     "stale": ["backend/deps.edn"]},
    {"name": "frontend", "state": "ready", "mode": "watch", "rss_mb": 1480,
     "build": {"status": "failed",
               "error": "app/main/ui/workspace.cljs:120 Unable to resolve symbol"}},
    {"name": "storybook", "state": "stopped"}
  ],
  "urls": {"app": "https://localhost:13449"}
}
```

Without `--json`, a person sees the same facts as a table (D29):

```
ws0 · develop · ~/code/penpot · up 1m24s
Image current · nginx serves ~/penpot (this checkout)
Memory 2.9 GiB (no container limit)

SERVICE     STATE       BUILD                                        MEMORY
frontend    starting    compiling :main, 1m20s (last cold: 3m05s)    1.7 GiB
            └─ wasm renderer: built (cached)
storybook   stopped     —                                            —
exporter    stopped     —                                            —
backend     ready       port 6060                                    1.2 GiB
            └─ migrations: 0 pending

  App   https://localhost:3449   not ready (frontend compiling)
  API   http://localhost:6060    ready
```

- **The header** names the workspace, branch, checkout and uptime, the
  image check, the served checkout, and the container's memory.
- **One row per service** of the selected list, stopped ones included,
  with sub-lines for what belongs to it (the renderer, migrations,
  stale dependencies).
- **Compile progress.** shadow-cljs prints none, so the build column
  shows how long the current compile has run beside the duration of
  the last compile of the same kind, cold or warm. `pdv svc` records
  each compile's duration in `.devenv/run/builds.json` when it reads the
  log; no process runs to watch it.
- **The URLs** come last, each with whether it answers and why not.
- **Exit status.** 0 when no service has failed, whether or not every
  one is ready yet; 1 when a service has failed or exited, or when the
  workspace is down, which it says with the command that starts it.
  Waiting is `pdv svc ensure`'s job.

`pdv ws list [--json]` runs `pdv svc status` in every running workspace
and adds the ones that are down. It costs one `docker exec` per running
workspace. `ref/pdv`'s `status` (problem 38) becomes this command:
for a workspace that is down or broken it shows the container's state
and its last log lines. A container that exited with 0, or with 143
(the SIGTERM of `docker stop`, a daemon restart or a host shutdown), is
reported as stopped, with no log tail; any other exit code is a
failure.

Build status is the most useful field day to day: "is my compile done,
and did it break", without opening tmux.

**Language servers.** `pdv svc status` reports Serena without one of its
language servers as degraded, read from Serena's log (section 5.9).

**Permissions.** `pdv svc status` does not scan build directories for files
the `penpot` user cannot write; that scan is slow on a large tree. The
cache clear fails loudly instead (section 5.7), and names `pdv svc
fix-permissions`.

A desktop widget over `pdv ws list --json` is kept for later
(`new-devenv-later.md`).

### 5.6 Changed dependencies

**A stamp per service, checked on demand.** When `pdv svc` starts a service,
it records a hash of the files that service depends on in
`.devenv/run/<service>.stamp`. `pdv svc status` hashes them again and lists
the files that differ under the service's `stale` field, with "restart
needed". No git command runs, so a workspace slot linked to a git
worktree, whose `.git` the container cannot read (section 5.11), works
the same.

| Service | Files in its stamp |
|---|---|
| `frontend`, `storybook`, `frontend-tests` | `frontend/deps.edn`, `common/deps.edn`, `frontend/shadow-cljs.edn`, `frontend/package.json`, `pnpm-lock.yaml` |
| `backend`, `testjvm` | `backend/deps.edn`, `common/deps.edn`, `backend/scripts/_env` |
| `exporter` | `exporter/deps.edn`, `exporter/shadow-cljs.edn`, `exporter/package.json`, `pnpm-lock.yaml` |
| `wasm`, and the renderer the frontend built at start | `render-wasm/Cargo.lock`, `render-wasm/_build_env` |
| `plugins` | `plugins/package.json`, `pnpm-lock.yaml` |
| `media-processor` | `media-processor/package.json`, `media-processor/pnpm-lock.yaml`, `backend/scripts/_env` |

Only dependency and environment files, never source trees: the watchers
pick up source changes, and the backend's source is reloaded through
the REPL. A stamp on `backend/**` would ask for a restart after every
save.

- A changed lockfile also says "install needed"; `pdv svc restart` runs the
  install before the watcher (section 5.4).
- `pdv svc restart <name>` takes a new stamp.
- **Migrations.** When the backend runs on the shared database and the
  migration files under `backend/src/app/migrations/` differ from those
  at its start, `pdv svc status` says so and points at `--db own` (section
  5.14): a migration applies to the database every workspace uses, and
  switching back does not undo it.

Automatic restarts on a branch change, through a background loop, were
designed and are kept for later (`new-devenv-later.md`), in case the
warning is not enough.

### 5.7 Agent tooling

Agents run on the host (Claude Code, Codex) and inside the container
(opencode). The CLI with `--json` serves both, called over the shell.

**Services.** `pdv svc ensure <name>` is the one call an agent needs: it is
idempotent, waits for readiness and returns the URL, with the exit
statuses of section 5.4. `pdv svc logs` and the log files replace pane
capture.

**Tests.** `pdv test <module> [--focus NS]` is the one way to
run the tests of the four Clojure and ClojureScript modules.
`scripts/ci` runs nine modules (`frontend`, `backend`, `common`,
`render-wasm`, `exporter`, `mcp`, `plugins`, `library`,
`media-processor`). `test` covers four, and `scripts/ci` calls it for
those and keeps its own commands for the other five, which already run
without a JVM.

- **Each module has its own compiler.** `frontend`, `common` and
  `exporter` each have a `:test` build of their own, with its own
  runner and its own `target/tests`. Port 3447 is the frontend's server
  and compiles the frontend's build only. So `test` dispatches by
  module:

  | Module | Compiles with | Runs |
  |---|---|---|
  | `frontend` | its running shadow-cljs server when the watcher is up (`shadow/compile :test` over nREPL on 3447): no new JVM, warm compiler. Otherwise a JVM of its own | `node target/tests/test.js` in `frontend/` |
  | `exporter` | its own running server when the exporter is in `watch` mode, over the nREPL port it writes to `exporter/.shadow-cljs/nrepl.port` (`exporter/shadow-cljs.edn` sets no fixed port, unlike the frontend's); otherwise a JVM of its own. The renderer is built first (`build:wasm`), as the exporter's `build:test` does since `85742c04b9`: the tests load its generated `shared.js`, which a clean checkout lacks | `node target/tests/test.js` in `exporter/` |
  | `common` | always a JVM of its own: no service keeps a compiler for it | the Clojure tests (`clojure -M:dev:test`), then the ClojureScript ones; both, as `scripts/ci` does today |
  | `backend` | the warm test JVM, the `testjvm` service, built on Penpot's `backend/scripts/test-repl` (pull request #12808, section 5.16): no start-up cost per run | in that JVM |

  A server is reused only for the module it belongs to, and a JVM that
  `test` starts carries the `[tests]` heap limit. Before a run, `test`
  removes that module's old `target/tests/test.js`, so a compile that
  did not happen cannot pass as stale output.
- **Assertions on, as in CI.** `scripts/ci` appends
  `enable-backend-asserts` to `PENPOT_FLAGS`, because `clojure.core/assert`
  is compiled out otherwise. `test backend` and the `testjvm` service do
  the same.
- **Full-suite and cold backend runs are isolated.** They start their
  own JVM with the `[tests]` heap limit, under Penpot's
  `scripts/run-isolated`: a private PostgreSQL and Valkey, its own
  temporary directory and tenant, removed after the run. This is what
  `scripts/ci --test --isolated backend` does and what Penpot's
  `mem:backend/testing` tells agents to use. It is the only way to
  avoid problem 58, and it needs no lock on the workspace's test
  database. `--postgres-version 16` or `18` passes through; 18 is the
  default.
- **Focused backend runs share the workspace's test database**, in the
  `testjvm` service. They take `test-repl`'s lock
  (`/tmp/penpot-test-repl-<port>.lock`), so `test`, `clj_test` and a
  hand-run `test-repl` wait for each other.
- **One run at a time per checkout, and at most `max_parallel` test
  JVMs per container.** Each is a `flock`: the run holds
  `.devenv/locks/test.lock`, and each test JVM, an isolated one
  included, holds one of `max_parallel` slot files under
  `/tmp/penpot-devenv/test-slots/` in the container. A second caller
  gets a clear "busy" answer with the holder's pid, not a second 8 GiB
  JVM. A killed run frees both.
- `test e2e` is covered in section 5.13.

**Another commit, without disturbing the working tree.** No command for
it. The ws1 incident (section 3.4) came from worktrees an agent left
inside the workspace, which Serena's scan picked up; item 1.12 makes
Serena analyse only the real source paths, and the guidance tells
agents to make such a checkout outside the repository, on the side
(host or container) where they will use it, and to remove it after.
A managed command for it, scratch checkouts, is kept for later
(`new-devenv-later.md`).

**Running a command in the container.** A bare `docker exec` enters as
root and leaves root-owned build output in the workspace (problem 24).
Two layers keep that from happening:

- **A sanctioned entry:** `pdv ws exec [--ws N] -- <command>` runs
  the command in the workspace's container as `penpot`, in the matching
  directory. `pdv svc` and `test` do the same. Agents get one rule: never
  call `docker exec` directly.
- **No silent failure:** the cache clear stops with a clear message when
  it cannot delete a file, and names `pdv svc fix-permissions`; until `pdv svc`
  exists (phase 3) it prints the command to run. Today the `rm` fails
  and the start carries on with a half-cleared cache.

Making `penpot` the container's default user would remove the cause for
any tool, but the entrypoint needs root to remap the user id and fix
ownership at start, and a user cannot remap itself. Spike 0.28 tries
it; the two layers above do not depend on it.

**Guidance.** A skill of pdv's own, which `pdv agent` hands to the
agent, and `pdv help agents` for any other agent, tell agents to use
`pdv svc ensure`, `test` and `pdv ws exec` (item 4A.4, D68; `ref/pdv`'s
`skills/pdv/SKILL.md` is a model for its recipes),
and not to start their own JVMs or worktrees inside the workspace, or
call `docker exec`. An agent that needs the API reads its account from
`.devenv/agent.json`, written when the workspace has a database of its
own (section 5.14).

### 5.8 Agents and workspaces

**Today** the workspace comes first: `run-devenv --agentic --ws N`, then
`start-coding-agent <client> --ws N`, which writes an MCP configuration
with that workspace's ports. That order stays, and becomes cheaper:

- `pdv agent <client> --ws N` starts the workspace when it is
  down, with the `agent` profile unless the developer gives another,
  then launches the client in it.
- `pdv agent <client> --ws new`, and `pdv ws start --ws new`,
  take a new slot.

**The developer confirms.** Before a workspace is started for an agent,
the command prints what it will start and what it costs, in the
developer's terminal, and asks:

```
Start ws3 for claude: profile agent (frontend, backend, mcp), about 6.5 GiB.
Free memory: 9.1 GiB. Continue? [y/N]
```

With no terminal, it starts nothing and says so; `--yes` answers for a
script. The question is in the command the developer runs, so it needs
no request files and no approval command. It is not a security
boundary: an agent that can run shell commands can run `pdv ws start`
itself, and the client's permission prompt for shell commands is the
guard there.

**Every start checks memory** (D30). `pdv ws start` adds the profile's
estimate to what the running workspaces use and compares it with the
memory available. When it does not fit, it prints one line naming the
shortfall and a smaller profile, and starts anyway: the developer may
know better, and a refusal would block scripts.

**Which slot `--ws new` takes.** A stopped slot can hold uncommitted
work, local commits and, later, a database of its own. So:

- `--ws new` takes only a slot that was never used: no directory under
  `~/.penpot/penpot_workspaces/`, no container and no home volume.
  Slots are still limited to ws0–ws5 by the port scheme.
- Reopening a workspace that exists, running or stopped, needs its
  number.
- The choice is made under `~/.penpot/locks/slots.lock` (section 5.2),
  and the slot's directory is created before the lock is released, so
  two requests at once get two slots.
- A start interrupted after the directory exists leaves a used slot; it
  is reopened by number or removed with `pdv ws drop --ws N`.
- With every slot used, `--ws new` stops with a message that lists the
  slots and their state.

Tested: a stopped slot with uncommitted changes is not taken; two
requests at the same moment get two slots; a start killed halfway does
not hand its slot to the next request; all slots used gives the
message.

**Starting the agent first**, and letting it choose or ask for a
workspace through an MCP gateway, is a separate proposal
(`new-devenv-gateway.md`). It is picked up only if this order proves
not to be enough.

### 5.9 Memory

**Backend.** `_env` overwrites `JAVA_OPTS`, so the limit goes there:

```bash
# Default heap limit; an -Xmx already in JAVA_OPTS comes later and wins.
JAVA_OPTS="-Xmx${PENPOT_DEVENV_BACKEND_HEAP:-1g} $JAVA_OPTS"
```

**One precedence rule.** When `-Xmx` appears more than once, the JVM
takes the last one. So the default goes first and whatever the caller
passed goes after it: a limit set from outside always wins over the
devenv's default. Every script that adds a limit follows this order, and
the effective value is checked with `jcmd <pid> VM.flags`
(`MaxHeapSize`), not read from the command line.

`_env` is not the only assignment: the image's `entrypoint.sh` (line
40) and `bashrc` (line 5) set `JAVA_OPTS` too, and the entrypoint's
value is what every process of the container inherits. All three change
to add to the value they find, so a limit set from outside also
arrives. `ref/pdv` gets past the assignments today with one cap for every JVM
in `_JAVA_OPTIONS`, which the JVM reads by itself. That variable also
overrides a limit given on a command line and prints a notice at every
JVM start, so it stays a workaround.

**What counts as a pass.** Before the trial (spike 0.2), the team agrees
on how much slower a cold start may get with the limits, and on the
memory a limit must save to be worth that. The trial measures peak
memory, time until the editor opens a file, and a real export: the
baseline in section 3.1 had no export running, so the exporter's
Chromium pool is not in it. A limit becomes a default only if it meets
the agreed numbers, which are in section 9 with spike 0.2 (D37).

`ref/pdv`'s cap is `-Xmx768m`, in daily use by its author and far below the
sizes proposed here. Whether a cold compile of all three builds passes
at that size is not known; spike 0.2 starts from it. The backend's need
also depends on the data: `ref/pdv`'s author raises it to 2 GiB to import
large files from the Penpot hub, which fail at 768 MiB. The `heap` key
of `[backend]` covers that case from the configuration file, and spike
0.2 includes such an import.

Spike 0.2's answer (D41, D42): pdv gives the frontend's and the
exporter's shadow-cljs JVMs 1152m, and Penpot's scripts apply a limit
only when its variable is set, so `manage.sh` starts unlimited as
before. The backend has no default, since a 214 MB
import failed at every limit up to 1536m and no limit saved enough at
rest.

| Setting | Today | To test |
|---|---|---|
| `-Xmx` | 7.76 GiB (default) | 1g |
| `PENPOT_DATABASE_MAX_POOL_SIZE` | 20 | 5 |
| `PENPOT_HTTP_SERVER_IO_THREADS`, `PENPOT_NETTY_IO_THREADS`, `PENPOT_DEFAULT_EXECUTOR_PARALLELISM` | by core count | 2–4 |
| `-XX:TieredStopAtLevel=1` | off | faster start, smaller code cache, slower peak |

Expectation: at rest the backend sits near 1 GiB, so the limit changes
little there. Its effect is at start, where the backend takes 3.2 GiB
for about 90 seconds, exactly when the frontend and exporter compiles
are also at their peak. With a limit it should collect instead of grow;
check that the start does not get slower. The thread and pool settings
may trim the non-heap half. Backend workers are not a memory lever
(appendix A).

The backend keeps Shenandoah. Spike 0.31 did not reproduce the keyword
identity loss `ref/pdv`'s author reported under heap pressure (problem
53), so item 1.30 is dropped and the heap limit does not wait on a
collector change (D34). `ref/pdv` may keep its G1 override.

The lean baseline (`measurements/2026-12-14/lean/`) ran the backend on
G1, through `ref/pdv`'s override, and shows what G1 does with no limit:
over three runs the backend kept 1.6, 3.0 and 4.1 GiB of heap committed
for 0.7, 0.4 and 1.2 GiB used, and sat at 2.2, 3.7 and 3.1 GiB against
2.3 GiB on Shenandoah. The
devenv's backend stays on Shenandoah (D34), so this concerns `ref/pdv`'s
override: G1 there needs the backend's limit, or
`-XX:G1PeriodicGCInterval`, to give the heap back.

**shadow-cljs JVMs** (frontend and exporter). 6.3 GiB between them at
rest, with about half of each heap unused.

- Frontend limit: after the cold compile of all three builds it uses
  1.3–2.4 GiB, so 2.5–3g with storybook and about 2g without. To confirm.
- Exporter limit: it uses 1.4 GiB after its compile; 1.5–2g. And
  `exporter.mode = "run"` removes this JVM entirely for anyone not editing
  the exporter: 2.2 GiB.
- Return memory after the compile peak: `-XX:G1PeriodicGCInterval` with
  G1, or ZGC/Shenandoah, which release idle heap by default. Pick by test.
- Set through `JAVA_OPTS` in the two watch scripts, not in the
  `:shadow-cljs` alias: release builds use that alias and need more heap.
- A heap limit is not the size of the process. The frontend JVM holds
  4.1 GiB with 3.4–3.5 GiB of heap committed, so about 0.6 GiB sits
  outside the heap (classes, compiled code, threads). With a limit of
  2.5g the process can still reach about 3.1 GiB, and it settles lower
  only if the idle heap is given back (spike 0.3). The expected sizes
  in section 5.10 count both parts.

**Test JVMs.** `-Xmx1536m` (the value one of the running test processes
already used).

**Sass pool.** `maxWorkers: Math.min(4, getCoreCount())`, matching
`pLimit(4)`.

**Container limit.** Optional `[container] memory`. A safety net: the
workspace hits its own limit and the host stays usable.

**Serena.** 2–2.5 GiB at rest, 1.5 GiB of it clojure-lsp, with no
hard heap ceiling on the native binary (spike 0.7). With stray
checkouts in the workspace it reached 8.5 GiB and never started
(section 3.1).

- **Restrict what it analyses.** Serena builds clojure-lsp's source paths
  by scanning the project for build files, and that scan ignores
  `.gitignore` and does not apply `ignored_paths` when walking for
  `deps.edn`. Item 1.12 sets `ls_specific_settings.clojure.source_paths`
  in `.serena/project.yml` to the real monorepo roots (and
  `ignored_paths` for `tmp/**` and `external/**` for Serena's own
  index). An explicit `source_paths` list skips the walk (spike 0.6).
- **Keep disposable checkouts out of the workspace** (section 5.7), so
  the problem cannot come back through a new directory name.
- **Limit it.** The GraalVM-native clojure-lsp has no documented maximum
  heap flag Serena can pass (spike 0.7). Path restriction is the
  control; a container memory limit remains the hard ceiling.
- **Start it after the cold compile**, not during it: its first failure
  came while three compiles and the backend start were competing with it.
  That start-order change stays with phase 2's `start-workspace.sh`.
- Off unless asked (as today, via `--agentic`), and separable from MCP,
  so an agent that only needs the Penpot MCP does not pay for it.
- A failed language server shows in `pdv svc status` (section 5.5). Today
  the workspace silently runs without it.

**Infra.** rustfs holds 745 MB; `PENPOT_OBJECTS_STORAGE_BACKEND=fs` is an
option for developers who do not work on storage.

**What each choice saves**, from the measurements in section 3.1:

| Choice | Saves at rest |
|---|---|
| Frontend in `static` mode | 4.9 GiB |
| Exporter off | 3.2 GiB |
| Exporter in `run` mode | 2.2 GiB |
| Serena off | 2–2.5 GiB |
| Storybook off | 0.9 GiB, plus a smaller frontend JVM (not measured) |

A workspace with only the backend and MCP comes to roughly 1.5–2 GiB,
against 11 GiB for everything.

**Rollout risk.** Heap limits become defaults for the whole team. A value
set too low is an `OutOfMemoryError` for everyone. Take the values from
measured peaks (a cold compile with all three builds, a full test run),
leave headroom, and make the error message name the config key to raise.

### 5.10 Frontend compile and startup

1. **Cache clear as a setting**, `clean_cache`:

   | Value | Behaviour |
   |---|---|
   | `always` | Clear on every start, as today; what Penpot's scripts do when the variable is unset. |
   | `auto` (pdv's default, D47) | Clear only when the dependencies changed since the last start. |
   | `never` | Keep the cache; clear with `--clean`. |

   `auto` compares a stamp file with the current state: a hash of
   `frontend/deps.edn`, `common/deps.edn`, `shadow-cljs.edn` and
   `pnpm-lock.yaml`. Same dependencies: warm start. Different: cold
   start, exactly as with `always`. The check runs at start only.

   The branch is not in the stamp. shadow-cljs decides file by file
   what to recompile, from the sources and not from git, so a pull, a
   rebase and a branch switch are the same case to it: its cache can
   be trusted for all three or for none. Spike 0.5 tests exactly that,
   with switches between distant branches. If it finds stale output,
   the answer is a wider stamp or `always`, not the branch name.

   The key also covers render-wasm's `cargo clean` (stamp: `_build_env`,
   `Cargo.lock`, Rust version, build mode) and the exporter's cache. Cargo
   tracks source changes by itself; what it cannot see is a change in the
   emscripten flags or the Skia binaries URL, which are environment
   variables.

   pdv sets `auto` (D47), after spike 0.5 found the kept cache safe;
   Penpot's scripts clear unless the variable is set (D43).

   `ref/pdv` has run for months with the caches kept: its default is this
   key's `never`, with `--clean` to clear, and its author proposes that
   as Penpot's default. That use was the first evidence for spike 0.5,
   which found the kept cache safe (D46): no stale output after a
   restart, a large pull or a branch switch, and the editor open in
   74 s instead of about 165 s after a restart with nothing changed. `ref/pdv` builds the wasm only when the
   output file is missing, so a branch switch that changes Rust leaves
   an old renderer in place until `--clean`. Here cargo runs at every
   start and sees the changed sources, so `auto` covers that case.
2. **Take `:storybook` out of `watch:app:main`**; the storybook service
   starts and stops it (section 5.4). Saves ~500 file compiles at start
   and on every shared change when storybook is not running. Phase 2
   ships the form `ref/pdv` uses: the watcher starts with `main worker`, and
   with `storybook` too when the service list names it. Starting and
   stopping the build inside the running server comes with `pdv svc` in
   phase 3.
3. **Keep the emscripten cache and the rustup state** in the shared cache
   volume (section 5.11), so a new container does not rebuild them.
4. **Heap limit and memory return** for the shadow-cljs JVM (section 5.9).
5. **Static mode** for workspaces that do not edit the frontend
   (section 5.4).
6. **One asset watcher**: storybook reuses the app watcher's output when
   both run.
7. **Spike: `:worker` as a module of the `:main` build.** It would remove
   ~990 duplicate compiles and one build's memory. It changes how the
   worker loads (`:browser` vs `:esm`, external JS provider), so it is a
   real frontend change with risk.
8. **Spike: limit shadow-cljs compile threads** for cold builds, trading
   a slower cold compile for a lower peak. The option that controls it in
   3.5 is not verified.
9. **Later option: one cache directory per branch.** `shadow-cljs.edn`
   already reads the cache path from `CACHE`, so switching back to a
   branch would be warm, for ~300 MB of disk per branch.

Expected, to be confirmed by measuring: a frontend shadow-cljs JVM that
settles near 2–3 GiB with storybook (today 4.1 GiB) and less without:
the 1.3–2.4 GiB of heap it uses after the compile plus about 0.6 GiB
outside the heap, and only if the idle heap is given back (section
5.9); an exporter JVM near 1.5–2 GiB (today 2.2 GiB); and with
`clean_cache = "auto"`, a frontend restart in well under a minute when
no dependency changed (today ~3 min).

### 5.11 Disk

The clone is 3% of a workspace (section 3.3). The space is in build
output and in caches that every workspace downloads again.

1. **One shared cache volume** (`penpotdev_cache`) mounted in every
   workspace: Maven (`~/.m2`, `~/.gitlibs`), the cargo home whole (item
   1.19), Playwright browsers, pnpm cache, node cache, emscripten cache.
   rustup stays in the image: two installs of one toolchain at once
   collide, and cargo's lock is at the root of its home (spike 0.8, D45). About
   5.5 GB less per extra workspace, and a new workspace starts warm. It is
   a compose change. The first start after the change downloads once into
   the new volume; the old copies stay in each home volume until cleaned.
   They are about 6 GB per existing workspace and `clean` arrives only
   in phase 4D, so the image release documents a one-off command that
   removes them (item 1.9). The release builds keep their own home
   volume and do not mount this one (section 7, phase 5, "The image release").
2. **render-wasm**
   - Remove the leftover target directories: ~3 GB per existing
     workspace.
   - Copying a prebuilt renderer from ws0 into workspaces that do not
     touch `render-wasm` is kept for later (`new-devenv-later.md`).
   - A shared cargo target directory is possible, but builds would queue
     behind one lock and branches would evict each other's output.
3. **One shared pnpm store, linked on the host.** Today each workspace
   has its own (`storeDir: .pnpm-store`, inside the repository so pnpm
   can hard-link into `node_modules`): 1.1 to 1.3 GB each, almost all
   of it the same files as the main checkout's. A store on a mount of
   its own does not work: hard links do not cross mount points, so pnpm
   copies `node_modules` instead, which costs more than today. Instead,
   when pdv copies a checkout into a slot, it hard-links the source's
   store files (`v11/files/`) into the copy's `.pnpm-store` on the host,
   where there is no mount point, and copies the store's `index.db`,
   which installs rewrite. The container's mounts stay as they are, and
   pnpm in it links from its own store as today. A checkout's worktrees
   share one store in their own folder, one mount (spike 0.32, D55,
   D57). Spike 0.22, D79.
4. **Workspaces stay clones, and the main repository can see them.**
   A new workspace is a full copy of `.git`, as today. That costs
   0.55 GB per workspace and keeps each one apart: a process in a
   workspace's container cannot reach the main repository's hooks,
   configuration or other branches.
   - **Commits come back with a fetch.** Today they are fetched by hand
     from a path. pdv registers each copy it makes in the main
     repository as a git remote named `wsN`, with a fetch rule that
     maps the workspace's `wsN/<branch>` to `wsN/<branch>` here
     (develop's `manage.sh` registers none; D80). Then
     `git fetch ws1` brings the work of ws1, and `git fetch --all` the
     work of every workspace. The remote is a host path, so the fetch
     runs on the host.
   - **`pdv ws start --ws N --branch REF` chooses the branch.** Today a
     new workspace always starts from ws0's current branch, which does
     not fit reviewing someone else's work. With `--branch`, the copy
     of `.git` is followed by a checkout of REF as `wsN/REF`, and ws0's
     working files are not copied over it.
   - **`--sync` is unchanged**: `.git`, then the working files with
     their uncommitted changes and untracked files. Git-ignored files
     are never copied (D30): `node_modules`, the compile caches and the
     build output stay behind, so a copy starts cold and carries no
     file owned by another user. `config.js` is written again from
     `PENPOT_FLAGS` (item 1.21).
   - **A slot that links to a git worktree keeps working.** `manage.sh`
     mounts whatever `wsN` resolves to, so a symbolic link from the
     slot to a worktree made by hand gives a worktree workspace today,
     and `ref/pdv`'s author works that way. Git on the host sees its commits
     at once. Git inside the container is the unsolved half: the
     worktree's `.git` file names a host path the container does not
     have. The plan leaves such a slot as it is. A worktree gets no
     copy of ignored files, so it starts without `config.js` and
     without the skills link (problems 42 and 44); item 1.21 (in
     `pdv`'s first release) covers `config.js`, and the skills link
     stays a local choice (D33). Nothing in the devenv runs git inside the container
     to decide anything, so such a slot loses no feature: the
     dependency check of section 5.6 hashes files.
   - **Workdir mode is ws0's; its main checkout cannot be a
     worktree.** Since `151d53d2d7` (2026-12-06), `./manage.sh
     run-devenv --workdir DIR` mounts a host directory at
     `/home/penpot/workdir` and its `DIR/penpot` at
     `/home/penpot/penpot`, so sibling repositories are visible in the
     container. It is ws0 only (no `--ws`, no `--sync`), and refuses a
     checkout with a `.git` file. `pdv ws start` carries it with the same
     rules, as the flag `--workdir DIR` and as the key `[container]
     workdir`, so it applies at every start without typing it (D23).
     The opencode configuration directory goes the same way
     (`--opencode-config DIR`, `[container] opencode_config`).
   - **Several checkouts in one container** (D24, D55, D57). Since
     `6510146edf` (2026-12-11), Penpot's `select-worktree NAME` inside
     the container makes nginx serve the frontend and static files of
     `~/penpot`, `~/workdir/NAME` or `~/workdir/worktrees/NAME`, the
     first that has a `.git` and a built `js/main.js`. A worktree
     qualifies: the command checks that `.git` exists and runs no git.
     The backend stays the one already running. `nginx.conf` includes
     `/etc/nginx/penpot-checkout.conf`, which sets `$penpot_checkout`;
     the command replaces that file with sudo after `nginx -t` on a
     candidate, reloads, and restores the old file if the reload fails.
     `pdv serve NAME` runs it from the host or the container; `pdv
     serve` alone prints the checkout being served, and `pdv svc status`
     names it too (section 5.5). Item 3.10. pdv runs its own copy of
     the command, which also finds a worktree in the checkout's
     `.worktrees/` (D57).
   - **Worktrees in a workspace's checkout** (D55, D57, journey 6.14).
     Any workspace holds a worktree per light task in its checkout's
     `.worktrees/NAME`: `DIR/penpot/.worktrees` for ws0 in workdir mode,
     `ws1/.worktrees` for ws1's copy, a linked fork's own. `pdv wt new`
     puts the folder in `.git/info/exclude` when the branch does not
     ignore it, so git and a workspace copy skip it; clojure-lsp reads
     only the modules the root `deps.edn` names. Penpot's
     `clean-node-modules` and `sync-pnpm-version` walk into it. A
     workspace stays the unit for a task that needs its own running
     stack.
     - **Made by pdv, usable from both sides.** `pdv wt new NAME`
       runs `git worktree add --relative-paths`. A worktree records
       where its repository is, and the same folder has different
       paths on the host and in the container. Inside the checkout the
       record is `../../.git/worktrees/NAME`, which names no folder, so
       it holds wherever the checkout is mounted: `~/penpot`,
       `~/workdir/penpot`, or the host's `ws1` (spike 0.34). No mount
       is added, and a worktree an agent makes in the container with
       plain git is readable on the host as is. It needs git 2.48 or
       later on both sides: older git refuses the whole repository once
       one relative worktree exists; the last `pdv wt rm` lifts that,
       and a new copy leaves the checkout's worktrees behind. The
       released image has 2.47; Penpot's branch `alotor-devenv-git`
       installs 2.53 from trixie-backports, so a locally built image
       has it until the image release.
     - **Cheap to make.** Each worktree's `.pnpm-store`, which every
       module's `storeDir` names, is a link to the checkout's own
       store, so any install there, an agent's included, hard-links
       from the store the checkout already filled (a worktree's
       frontend install: 10 s; two worktrees: 689 MB with their store,
       against about 2 GB with a store each). The shadow-cljs cache is
       copied from the main checkout, so the first build recompiles
       only the files that differ (33 s, against 57 s from an empty
       cache). The renderer's output is copied when `render-wasm/` is
       the same, and built when it differs. About 1 GB of disk each.
     - **Review builds once; editing runs a watcher.** A build from
       the checkout takes about 30 s for any change, 27 s with none:
       the JVM start and loading `:main`'s cache dominate (spike 0.32).
       So `pdv serve NAME` builds once and serves; `pdv serve NAME
       --watcher` moves the frontend service to that checkout, ready in
       32 s and then about 1 s per change, at 3.6 GiB, the cost of
       ws0's own watcher, which stops meanwhile. One frontend watcher
       runs at a time.
     - **What a worktree shares.** Its workspace's backend and database: a branch
       that changes the backend, the schema or the API needs a
       workspace (journey 6.9). One checkout is served at a time: an
       agent testing one pull request while the developer reviews
       another needs a second workspace (journey 6.13), unless a second
       nginx server is added later. An agent in a worktree reaches its
       checkout's `.git`, as an agent in the workspace does today; a
       wsN's worktrees reach the copy's, not the main repository's.
   - **Considered: worktrees for every new workspace.** Commits would
     be in the main repository at once, and the copy of `.git` saved.
     Against it: the main `.git` must be mounted in every container at
     its host path, which gives an agent's workspace write access to
     the main repository's hooks and configuration; the worktree must
     be locked against a prune run from a container; and the CLI would
     carry two layouts for good, since existing clones stay. A fetch
     gives the same result for one command. Worktrees are made on
     request, in the checkout of the workspace that runs them (D55,
     D57).
5. **`pdv du`** shows sizes per workspace and category,
   including per-workspace databases and buckets;
   **`pdv clean <category>`** removes one (stale targets, old
   caches in home volumes, logs). Databases have their own `db reset`.

Expected size of an extra workspace: from ~23 GB to roughly 4–8 GB,
depending on whether it builds `render-wasm`. An estimate from the table
in section 3.3, not a measurement.

### 5.12 Port binding

`[container] bind = "127.0.0.1"` restricts every published port to
loopback. The default stays all interfaces, as today (problem 31). On a
remote host, loopback plus `ssh -L` means nothing is open but SSH.
Ports that only the developer's own tools use are published on
loopback whatever `bind` says, as Penpot already does for the opencode
ports; the backend's nREPL (item 1.32) and browse's relay (item 4E.1)
are among them.

Remote control (`--remote NAME`, `tunnel`, `pdv ws list --all`) is a shorter way
to type `ssh host 'pdv …'` and `ssh -L`, which work without it.
Its design is kept for later (`new-devenv-later.md`).

### 5.13 Browser and visual tests

**An agent in the developer's own browser: browse** (D25).
[browse](https://github.com/anomalyco/browse) is an MCP server that
runs next to the agent, and an extension in the developer's browser
(Chromium family; Firefox over WebDriver BiDi, in beta) that connects
to it. The agent opens its own tabs, grouped and in the background,
reads, clicks, types, takes screenshots and records network traffic.
When a person must act (a login, a password manager, a 2FA prompt), it
hands the tab back and continues when told. The extension can connect
to an agent on another machine.

This is how Andrey gets the most out of agents: a user-level test
suite for a pull request, run by an agent in a real browser before
review, which finds bugs that review misses. It is also the answer to
problem 23 without the MCP gateway.

- **An agent on the host** needs nothing from the devenv: browse is
  installed on the host and paired once.
- **An agent in the container** (opencode) runs browse in the
  container. Its relay port is published on loopback, one per
  workspace like the other ports, and the developer pairs their
  browser with that workspace once. browse's own traffic is not
  encrypted, so it stays on loopback, or goes through `ssh -L`, Tailscale
  or WireGuard for a remote machine (`new-devenv-later.md`).
- **The relay's port is the same inside and outside** (spike 0.33, D72).
  The pairing proof includes the port, so the relay is pinned with
  `OPENCODE_BROWSER_PORT` to the host port it is published on, and set
  to listen on every interface of the container (`browse set hostname
  0.0.0.0`; its HTTP API stays on the container's loopback). The port
  is browse's own fallback port `19990 + N` (ws0 to ws5: 19990 to
  19995), not the `10000·N` scheme of the others: the extension finds a
  relay by itself only on 19988 and 19990–19997, and a pairing link
  carries a port only from that list. An agent on the host keeps 19988;
  a host relay that finds it taken moves to a free fallback port, and a
  relay that cannot prove the browser's key is never obeyed.
- **One browser profile per paired workspace** (D72). The extension
  holds one relay at a time: pairing a profile with a second workspace
  takes it from the first, whose agent loses its tabs. That is the
  profile per workspace D65 already asks for sessions. A profile
  that has not opened the workspace before stops on the certificate
  warning, which browse cannot click through: the agent hands the tab
  over, and the person proceeds once per profile.
- **`pdv browser [--ws N]`** (item 4E.5, D72) does the profile and the
  pairing: it runs the developer's Chrome with a user data folder of
  pdv's own for the workspace (`browser/wsN` beside the workspaces folder, its
  own window and cookies; the developer's profiles are not touched). The
  first time, it opens the extension's Chrome Web Store page there, and
  the developer clicks **Add to Chrome**: branded Chrome has ignored
  `--load-extension` since version 137, and only a machine-wide policy,
  which needs root, installs an extension without a click. Once the
  extension is in the folder, pdv runs `browse pair` in the container
  and opens `chrome-extension://<id>/welcome.html#code=…&port=…`, the
  link `browse install` opens itself, so the pairing needs no typing.
  Later runs only open the workspace's URI in that window. Chromium or
  Chrome for Testing on the host could load browse's unpacked build
  with `--load-extension`, with no click at all, but they are not the
  developer's browser. To check with the item: whether
  `--ignore-certificate-errors-spki-list` with the workspace
  certificate's key, which Chrome honours only with a user data folder
  of its own, removes the warning for that window alone.
- The browser opens the workspace's public URI, as the developer does.
- **In the image**, at a pinned version with its updates off
  (`OPENCODE_BROWSER_AUTO_UPDATE=off`), so every workspace runs the
  same release. Until the image release, `pdv browser` installs that
  version in the home volume the first time a workspace needs it, and
  every start publishes the relay's port, as it publishes the nREPL's
  (D73). The port reaches the relay through the container's
  environment. Its MCP entry goes into the user-level configuration of
  each agent installed in the container, written by `browse install`
  as `penpot`; not into Penpot's `.devenv/shared`, which the host's
  agents read too (D53, D73).
- None of this needs `pdv svc`, so it can ship right after phase 2 (item
  4E.1). Spike 0.33 showed that it drives Penpot: the canvas, the
  self-signed certificate through a hand-off, a file opened and edited.
  The skill for it says that a drag that draws a shape needs more
  intermediate moves than browse's default (40 worked, 10 is a click).

**`browser` service.** Optional, stopped by default, inside the
container. For agents that run with nobody watching, and for live
inspection when the developer's browser is not wanted.

- The container already has Chrome for Testing 151 and a headless shell
  (from `playwright install chromium`). No image change.
- `pdv svc ensure browser` starts it with `--remote-debugging-port`, its own
  profile directory, and `--headless=new` (the full browser without a
  window).
- One debugging port per workspace on the host, `9223 + 10000·N`
  (9223 for ws0, 19223 for ws1, …), published on every start; inside
  the container Chrome stays on `127.0.0.1:9222`, where Penpot's shared
  Playwright MCP entry looks. `pdv agent` points a host agent's entry at
  the workspace's port while the service runs (D75).
- 9222 on the host stays the developer's own Chrome, started by hand,
  as today; Playwright MCP does not care which browser answers.
- It is off by default, and the developer starts it: it costs memory,
  and it gives full control of a browser.
- The developer's Chrome on the host stays the default browser for an
  agent on the host, as today. An agent inside the container reaches
  the developer's browser through browse (above); this service is the
  browser for one that should not.

How it runs (spikes 0.24 and 0.25, D74):

1. Chrome's debugging port listens on loopback inside the container,
   whatever `--remote-debugging-address` says, and a published port
   cannot reach loopback. A small TCP forwarder (Node or Python, both in
   the image) listens on the container's interface at the published
   number, `9222 + 10000·N`, and connects to Chrome's port. Chrome
   rejects a `Host` that is a name, but takes `localhost` or an IP with
   any port and builds its links from it, so with the same number on
   both sides nothing is rewritten. The image's nginx has no `stream`
   module, so nginx does not do it.
2. Inside the container the app is on port 3449, but for ws1+ the public
   URI says 13449, and the application builds its websockets from the
   public URI. Caddy also listens on the public port inside the
   container, so the browser opens the public URI.
3. The certificate is self-signed: the browser trusts its key with
   `--ignore-certificate-errors-spki-list`, as `pdv browser`'s window
   does (D73).
4. `--disable-dev-shm-usage`: the container's `/dev/shm` is 64 MiB, too
   small for Chrome's shared memory.
5. `--window-size=1440,900`: with no size a headless page is 780×437,
   and Penpot's dialogs do not fit.

**Seeing a headless browser**

| Need | How |
|---|---|
| Watch or drive it live | In your own Chrome, open `chrome://inspect` and add `localhost:<debug port>` (through `ssh -L` for a remote machine). "Inspect" opens DevTools with a live view that accepts clicks and typing. |
| One picture now | `pdv svc browser screenshot` saves a PNG under `.devenv/screenshots/` and prints its path. It runs a short Node script with the Playwright already installed. An agent can open the PNG. |
| A test failed | Playwright's report, below. |

**Visual tests.** Playwright tests do not use the shared browser. Each
run starts its own headless Chromium with a fixed viewport, because pixel
comparisons need that isolation. The `browser` service is for agents and
live inspection.

What exists already:

- `frontend/playwright.config.js` keeps a trace and a video for every
  failed test of the `default` project, in `frontend/test-results/`.
- The e2e suite runs against its own mock server (`e2e-server.js`), not
  the backend: it needs a compiled frontend only, which is the `static`
  mode.
- The reporter is switchable (`PLAYWRIGHT_REPORTER`); the HTML reporter
  writes `frontend/playwright-report/`, already gitignored.

Flow:

```
pdv test e2e --project default --grep "text editor"
```

- runs the suite in the workspace with the HTML reporter,
- prints each failed test with the paths of its expected, actual and diff
  images (also as JSON),
- serves the report from the workspace's nginx at `/playwright-report/`,
  and prints its address on the plain HTTP port:
  `http://localhost:13450/playwright-report/` for ws1. The trace viewer
  needs a service worker, which Chrome refuses on a page whose
  certificate it does not trust; `localhost` over HTTP is trusted
  (spike 0.26, D74).

The report shows expected, actual and diff with a slider, the video, and
the trace viewer, which replays the test step by step with a DOM snapshot
and a screenshot per action. The run uses the devenv image, so the
same Chromium build and fonts on every machine.

Costs and risks:

- Memory: 0.5 GiB started, 2.1 GiB with one Penpot file open
  (proportional set size, spike 0.24), counted against the container.
- Rendering: the renderer needs WebGL2, and a headless browser in a
  container draws in software: SwiftShader through ANGLE, with no flag
  (spike 0.24). A browser on the host draws with the host's GPU.
- The debugging port gives full control of the browser. It is published
  on loopback only, whatever `bind` says, and reached from another
  machine with `ssh -L`.

### 5.14 Databases: shared or own

**Today.** Every workspace uses the same main database (`penpot`) and the
same object bucket (`penpot`). Per workspace there is only a Valkey
database number, a test database and a tenant name. On this machine the
shared data is small: 308 MB of database (18 profiles, 486 files) and
231 MB of objects (6644).

**What sharing gives.** The same users, teams, files and access tokens in
every workspace, nothing to set up, and the same file can be opened from
two branches to compare.

**What sharing costs**

1. **Schema migrations.** A branch that adds a migration applies it to
   the shared database when its backend starts. Every other workspace then
   runs older code against the newer schema, and switching back does not
   undo it.
2. **Files rewritten by older code.** A file saved from a branch with
   a newer version, or a newer named data migration, is opened by every
   other workspace's code, migrated in memory to what that code knows
   and, for a newer version, written back at the older version: `get-file`
   migrates before `check-version!` looks, so the lockout that check was
   meant to give never happens (spike 0.23, D77). The file stays marked
   with the newer migrations, so the newer branch does not run them
   again on data the older code may have changed. Versions have stayed
   at 67 since January 2025; data changes are now named migrations.
3. **Destructive work.** An agent that seeds, bulk-edits or deletes data
   to test something does it to everyone's data.
4. **Clean-ups with branch code.** The nightly tasks run against the
   shared data with the code of whichever workspace fires them
   (appendix A).
5. **No clean slate.** Reproducing a bug from an empty state, or loading
   a dump, means touching the data everyone uses.

**A `database` setting per workspace**

| Value | Meaning | Phase |
|---|---|---|
| `shared` (default) | As today. | — |
| `own` | The workspace's own database and bucket, `penpot_wsN` and `penpot-wsN`, created empty. The backend creates the schema at first start, then the default seed runs (below). | 4C |
| a name | A database and bucket of that name. For work that needs more than one per workspace: a clean database for a scratch task while `own` keeps its data, or a copy made by `db clone`. Created empty and seeded when missing, used as they are when they exist. | 4C |

```toml
[ws.1]
database = "own"
```

```
pdv ws start --ws 2 --db own
pdv ws start --ws 2 --db ws2_scratch   # a clean database beside ws2's own
pdv db status              # which database each workspace uses, with sizes; unused ones listed
pdv db reset --ws 2        # empty the workspace's current database and seed it again
pdv db verify --ws 2       # open every file of that database with this branch's code
pdv db drop ws2_scratch    # remove a database and its bucket that no workspace uses
pdv db clone --ws 2 --as ws2_migration   # later: copy what ws2 uses now, and switch to it
```

**How it works**

- **Same servers, different names.** The workspace gets
  `postgresql://postgres/<name>` and the bucket of the same name, with
  `_` written as `-`, on the shared Postgres and object store. Both
  already reach the container as variables, so only their values
  change. No second Postgres: it would cost memory and add nothing.
- **Names.** `own` is `penpot_wsN`. A name given by the developer is
  lower case, `a-z`, `0-9` and `_`, at most 40 characters; `penpot` and
  the test databases (`penpot_test`, `penpot_test_wsN`) are refused.
  Each database the devenv creates records the workspace that created
  it and when, in a `devenv_meta` table, which the backend's migrations
  ignore. `ref/pdv` names its databases after the worktree directory; the
  plan names them after the workspace, its unit, and takes `ref/pdv`'s names
  through the name value.
- **Creating them is existing code.** The database is created the way
  `ensure-instance-test-database` creates test databases today, and the
  backend applies its migrations to an empty database. `setup_s3_bucket`
  in `_env` already creates a missing bucket at backend start.
- **Database and bucket go together.** Storage rows in a database point
  at objects in a bucket. A database of its own with the shared bucket
  would let a delete in one break the other, so each has its own.
- **The default seed.** An owner with a team, so a person can log in,
  and an agent user with an access token, so an agent can call the API.
  It runs in the container once the backend answers, over the backend's
  nREPL (port 6064), with Penpot's own commands; `ref/pdv`'s `share/seed.clj`
  does this today and is the starting point. Port 6063 is the JSON
  command REPL (`app.srepl/json-repl`) and cannot evaluate Clojure
  forms. `backend/scripts/manage.py` is not used: it has no command for
  access tokens, it needs the PREPL server (`enable-prepl-server`) and
  `python3-tabulate`. The seed records what it created in the database,
  so a second run changes nothing.
- **The agent's credentials** go to `.devenv/agent.json` in the
  workspace, mode `0600` and ignored by git, as the MCP configurations
  in `.devenv/mcp/` are: the host-facing URL, the email, the token and
  the database name. Inside the container the URL is always
  `https://localhost:3449`. `db reset` writes the file again. From `ref/pdv`,
  which writes `.pdv-agent.json` at the root of the tree.
- **Tools follow the workspace.** `scripts/psql` today takes `--ws` only
  with `--test`, for the test database, and always opens the main
  database `penpot` otherwise. It changes to read the workspace's
  database name, so `scripts/psql --ws 2` opens `penpot_ws2` when ws2 has
  its own. `jobs` (item 4A.5) does the same.
- **Nothing is dropped automatically.** A database outlives
  `pdv ws stop` and the workspace's switch to another one. `db status`
  and `du` list the databases no workspace uses, with the workspace that
  created them; only `db drop` removes one, and it refuses a database in
  use. `db reset` acts on the workspace's current database and refuses
  `shared`. `ref/pdv` drops the database of a worktree that is gone; the plan
  does not (principle 6). `ref/pdv` also rebuilds a database when its seed
  changes; the plan warns instead, unless the seed set asks for the
  rebuild (`new-devenv-later.md`, section 6).
- **Sessions.** Two workspaces with different databases have different
  users, but the browser holds one `localhost` session cookie for both
  (problem 48). Phase 4C needs the session isolation that phase 3
  decides (section 5.15).
- **Richer data later.** Seeding from a repository of `.penpot` files,
  as `ref/pdv` does with its fixture profiles, is kept for later
  (`new-devenv-later.md`, section 6).

**`db verify`: the files against this branch's code.** A file in the
database stays at the version of the code that last wrote it, and is
migrated when someone opens it. `db verify` opens every file of the
workspace's database read-only: `app.binfile.common/get-file` with
`:read-only? true` in a transaction that rolls back, then
`app.common.files.validate/validate-file-schema!`, because a read checks
nothing for a file that needs no migration. Nothing is written, so a
second run tests the same stored state. It prints one row per file with
its verdict and the schema paths of a failure, and exits 3 when any
file fails. From `ref/pdv`'s `seed verify`, which checks the files its seed
imported.

**`db clone`: a copy of the current data, later.** It copies the
database and bucket the workspace uses now, shared or its own, into a
new name, and switches the workspace to the copy. It is the setting for
a branch that changes the schema or the file format: the migration runs
on the copy, `db verify` checks the files, and `--db` with the old name
goes back to data the migration never touched. It is the harder one to
make safe, so it waits until `own` has shipped. Spike 0.23 tried
the method and the first check by hand (D77).

- **Clone method.** `pg_dump` piped into the new database works while
  other backends are connected, and takes seconds at this size. (A
  template copy is faster but needs the source to have no connections.)
  Objects are copied bucket to bucket with the `aws` client already in the
  container.
- **Order: database first, then objects.** The dump is one snapshot;
  the bucket copy that follows is not. An object added to the source in
  between becomes an extra file in the copy, which nothing points at.
  Copying the bucket first would turn that into rows that point at
  nothing.
- **A finished copy is not a proven copy.** An object the snapshot
  still references can be deleted from the source and collected before
  the bucket copy reaches it, and a copy that passes can still fail to
  migrate on the target branch. So a clone is validated before it is
  used:
  1. every object referenced by the copied database's storage rows
     exists in the copied bucket;
  2. the target branch's backend starts on the new pair and applies its
     migrations;
  3. a file with media opens and its images load.

  A clone that fails any step is removed and the command says which
  step failed. The source is never touched.
- **Cloning onto a name that exists** builds the new pair beside the
  old one, named with a suffix, and validates it with the steps above.
  Only then does the workspace's record move to the new pair; the old
  pair is removed after the backend has run on the new one. A clone
  that fails or is killed leaves the old pair in use; `db status` lists
  what it left and the next `db clone` removes it.

**What it changes elsewhere**

- Tasks and cron of a workspace on a database of its own are fully
  separate, so the caveats in appendix A do not apply to it.
- The migration warning of `pdv svc status` (section 5.6) points at
  `--db own`, and later `db clone`, when the workspace uses the shared
  database.
- Connections are not a limit: the server allows 160, a backend pool is
  at most 20.

**Recommendation.** Keep `shared` as the default, by principle 1. Use
`own` for agent workspaces that change data, for any branch that changes
the schema or the file data version, and for clean-state reproduction;
a name for a clean database beside `own`; `db clone` when it arrives,
for the same branches when they need realistic data. One case is out
of scope: a branch that changes the Postgres version needs its own
infra.

### 5.15 A deployed backend in place of the local one

A frontend workspace does not always need its own backend. It can use one
that is already deployed, such as `https://hourly.penpot.dev`.

**Where the address is set.** On the command line from phase 3:

```
pdv ws start --services frontend,backend:remote \
  --backend-uri https://hourly.penpot.dev
```

and from phase 4B in the developer's own file:

```toml
# ~/.config/pdv/config.toml
[backend]
mode = "remote"
remote_uri = "https://hourly.penpot.dev"
```

- Nothing committed carries an address. The repository is public, and
  a deployed environment is not something every contributor has an
  account on.
- `[ws.N]` can override it (`backend.remote_uri = …`), so two workspaces
  can use two environments.
- With `backend:remote` and no address, the start stops with a message
  that names the flag and the key.
- `pdv svc status` shows the address in use next to the backend.

**Who uses it.** Any workspace that needs neither an up-to-date backend
nor a database of its own: mostly frontend and design-system work. No
shipped profile uses it, because each developer has to set the address;
a developer can add it to their own profile. Backend work, and agents
that change data, keep a local backend.

**How.** The frontend needs no change: it sends every request to its own
origin (`public-uri` in `frontend/src/app/config.cljs`), and the nginx in
the workspace decides where that goes. Today nginx has the local backend
address written in seven places, and the exporter's in one. With
`backend.mode = "remote"` those locations (`/api`, `/assets`,
`/ws/notifications`, `/link-preview`, `/webhooks`, `/management`,
`/dbg`, and `/api/export` for the exporter) forward to the remote host,
with the `Host` header and the TLS server name set to it.

**The nginx file is in the image today.** The Dockerfile copies
`docker/devenv/files/nginx.conf` to `/etc/nginx/nginx.conf` (line 580)
and the `Caddyfile` to `/home/Caddyfile` (line 591), and `init.sh`
starts both as root before tmux runs. Since `6510146edf` the image also
ships `/etc/nginx/penpot-checkout.conf`, which `nginx.conf` includes
and `select-worktree` rewrites (section 5.11). So:

- The template is read from the branch, at
  `docker/devenv/files/nginx.conf`, so a branch can change the routes
  without a new image. The image keeps its copy for a branch that has
  no template.
- `init.sh` fills the template from the workspace's `PENPOT_DEVENV_*`
  settings (from `config.env` once it exists) before it starts nginx,
  and writes the result to `/etc/nginx/nginx.conf`. A mode change while
  the container runs fills it again and reloads with
  `sudo nginx -s reload`, which the image's sudo rule allows. The
  change follows `select-worktree`'s steps: `nginx -t` on a candidate,
  an atomic replace, and the old file restored if the reload fails.
- The filled file keeps the line `include
  /etc/nginx/penpot-checkout.conf;`, or `select-worktree` refuses to
  run. The image that fills templates is newer than `6510146edf` and
  ships the included file. A branch older than that commit has a
  template without the line: nginx starts, and `select-worktree`
  stops with its own message. The mixed image and branch tests of
  section 5.4 include such a branch.
- Whether a mode change rewrites the whole file or only an included
  file, as `select-worktree` does, is open (section 8; spike 0.15).
- The routes that only make sense locally stay local in both modes:
  `/internal/assets` (files served from the local object store), the
  MCP, mailpit and admin routes. The local `/assets` route recovers
  from a redirect to object storage through the `@handle_redirect`
  location; in remote mode the deployed backend's redirects go to its
  own storage, and spike 0.15 checks that `@handle_redirect` follows
  them (an image upload and its display).
- `init.sh` and the image's copy change in the next image release
  (section 7); the template change goes with them.

Switching between the deployed and the local backend in a running
workspace is kept for later (`new-devenv-later.md`). Without it, the
switch is a restart with another service list.

**Why it should work.** Read in the code and in the remote's public
configuration; not tried.

- The backend does not reject a frontend of another version. The
  `x-frontend-version` header is only logged.
- `hourly` has the fetch-metadata check on. It accepts requests the
  browser marks `same-origin`, which is what it marks them through a local
  proxy.
- The session cookie has no domain attribute, so it attaches to
  `localhost`.

**Sessions: one cookie for every workspace.** That last point is also a
problem (problem 48). Every workspace, local or remote, is
`https://localhost` on its own port, and a cookie is scoped by host and
path, not by port. The backend's cookie is `auth-token` on `/`. So in
one browser profile:

- logging in to a workspace in remote mode replaces the session of a
  local workspace, and the reverse; logging out of one logs out the
  other;
- the local workspace's session cookie is sent through the proxy to the
  deployed backend, and the deployed one's to the local backend.

Two ways out. Phase 3 took the second (D65), and revisits the first
with phase 4C:

| Option | For | Against |
|---|---|---|
| A host name per workspace: `wsN.localhost`, which browsers resolve to loopback | one browser profile works for every workspace; cookies never cross | the public URI, Caddy's site name and the certificate become per workspace; every documented URL changes |
| A browser profile per workspace in these modes | no change to the devenv | easy to forget; the documentation and `pdv svc status` have to say it |

Whichever is chosen is tested the same way: a local and a remote
workspace logged in at once, both reloaded, one logged out while the
other stays logged in, and a look at which cookies reach each upstream.
Phase 4C, where two local workspaces have different users, needs the
same answer.

**What it gives**

- No backend JVM in that workspace: 1–1.3 GiB at rest and the 3.2 GiB
  start peak. With no local backend anywhere, the shared infra (0.9 GiB)
  need not start either.
- Realistic data and the remote's feature set, with nothing to seed.

**Limits**

1. **Frontend-only changes.** The branch must be compatible with what the
   remote runs: same API, same file data version. Nothing checks this, and
   a branch that changes both sides needs a local backend.
2. **Login.** Password or demo user. The OAuth providers redirect to the
   remote domain, so their cookie lands there and not on `localhost`.
3. **Flags.** The local `config.js` decides the frontend flags, and the
   remote's differ from the devenv defaults. Its `config.js` is public, so
   the CLI can copy the flags into the workspace when the mode is set.
4. **Shared data.** A deployed environment is used by other people. An
   experimental frontend writes to it. The remote validates file changes,
   which protects structure but not content. Work in a team of your own
   there, and decide deliberately before pointing an agent at it.
5. **Exports** are rendered by the remote exporter with the remote's
   frontend, so they do not show local changes.
6. **Backend tools do not apply**: `test backend`, `jobs`, `db`, backend
   logs, the backend REPL.
7. The MCP server and plugins against a remote backend were not looked
   at.

### 5.16 Existing tooling to merge: `ref/pdv`

The full comparison, area by area, is in `plan-vs-pdv.md`.

A colleague has published the wrapper they use every day:
[pdv](https://github.com/alvorithm/pdv), under the MPL 2.0 like Penpot.
This section is based on its code, read in full on 2026-11-12 at
`65c10e3`, again on 2026-11-19 at `0ca38d7`, and for its changes on
2026-12-10 at `e58008e`, and on pull request #12808. At `e58008e` it is
about 3,800 lines of bash, a 900-line test harness, for its seeding a
1,170-line Babashka driver and a 900-line Clojure engine, and for its
development tools a 520-line test-JVM harness and three small Python
bridges; everything but one bridge runs in the container. It was not
run here.

**What it is.** A command, `pdv`, on top of a checkout's `manage.sh`. It
loads `manage.sh` and calls its functions, so ports, names, volumes and
the network stay the repository's, and a command it does not know goes
to `manage.sh` unchanged. It owns the start of an instance and its tmux
windows:

| Command | What it does |
|---|---|
| `run [--services LIST] [--clean] [--recreate] [--java-opts OPTS]` | brings a workspace up with the windows asked for |
| `start`, `stop`, with `--services LIST` or `--watchers` | starts or stops windows of a running instance; `stop` alone stops the instance |
| `status` | every instance with its state, ports, directory, branch and windows; a broken one with its last log lines |
| `plan` | prints the windows and commands a selection would create |
| `acl` | grants the container user write access to the mounted tree (rootless Docker) |
| `tune` | repairs after a start, safe to repeat: `config.js`, the clojure-lsp setting, the skills link, the cargo home, the image check |
| `run --db NAME`, `run --seed PROFILE` | the worktree's own database and bucket, `pdvwt_<slug>` after the worktree directory, seeded from a profile; `--db penpot` is the shared one |
| `seed`, `seed status` | rebuild the database from its profile; show the profile, its hash, the schema head and the files |
| `seed verify` | open every seeded file read-only with the tree's code, one verdict per file |
| `bundle save` | export a project into the fixture repository |
| `restart --services LIST` | stops and starts the named windows; for the backend, waits for its nREPL |
| `stop --watchers`, `build-frontend` | backend-only work: stops the watchers, says what bundle the UI serves, builds the release bundle and repairs `config.js` and write access after it |
| `testjvm start, run, cold, stop` | a persistent backend test JVM with clj-reload and kaocha; `cold` is a fresh JVM, under `scripts/run-isolated` when the tree has it |
| `eval` | Clojure in the test JVM, or with `--target backend` in the running backend |
| `repl`, `lsp` | cider-nrepl bridged to a host port; clojure-lsp in the container with paths translated |
| `jobs`, `bug-report` | the newest rows of the tenant's job table; the checklist to send a reporter |

The tools from `restart` down act on the running instance that serves
the caller's worktree, found by matching the git top level against each
container's mount, so they need no `--ws`.

**It is the first part of this plan, built outside the repository.** Its
author states the same goal: everything `ref/pdv` does works around something
in Penpot, and its `CONTRIBUTING.md` gives, for each workaround, the
change to Penpot that makes it unnecessary. In this plan a workaround
on the host side becomes part of `pdv`, written again in Python (D19);
one in the container's scripts becomes a pull request to those
scripts. Mapping:

| `ref/pdv` | In this plan | What the plan does with it |
|---|---|---|
| `--services LIST`, and its own window plan in place of `start-tmux.sh` | service list at start (item 1.8) | The same change to Penpot on both sides: the start script reads a list (the branch's `start-workspace.sh`, section 5.4). `--services` is the one way to choose services in the first release (phase 2); `--with` and `--without` come with profiles (phase 4B). |
| the storybook build compiled only when storybook is selected | `:storybook` out of the app watcher (item 1.4) | Shipped in this form in phase 2. Starting and stopping the build in the running server comes in phase 3. |
| one heap cap for every JVM, in `_JAVA_OPTIONS` | heap limits (item 1.2) | The plan keeps one limit per service, with the caller's limit winning. It takes the finding that the image's `bashrc` resets `JAVA_OPTS` too, and adds `entrypoint.sh`, which does the same (section 5.9). |
| caches kept at start, `--clean` to clear | `clean_cache` (item 1.7) | `ref/pdv` is the `never` value, with months of use. The `auto` stamp stays (section 5.10). |
| `acl` | rootless Docker (item 1.17) | Adopted as written; details below. |
| `status`, and a start that waits and reports | `pdv ws list` and `pdv svc status` (phase 3) | Not written in bash first: it becomes `pdv ws list`, computed on demand (section 5.5), with the state and last log lines of a workspace that is down. |
| `start` and `stop` of windows in a running instance | `pdv svc start`, `pdv svc stop` (phase 3) | A working first version. Section 5.4 builds on its checks of a tmux pane. |
| `test/parity.sh` | the check that `pdv` and `manage.sh` give the recorded workspace (section 5.2), the "nothing changes" rule (section 7) | Adopted as the regression check of every phase, from phase 1; see below. |
| a wsN slot that links to a git worktree | workspaces and git (section 5.11) | Keeps working as today, from the host. The plan keeps clones for its own workspaces and adds a git remote for each. |
| the recreate on a removed network, `safe.directory`, the cargo home, the image check, `config.js`, the clojure-lsp setting, the skills link, the tmux setting | — | New to this plan: problems 37 to 45; items 1.16, 1.20 and 1.21 in `pdv`'s first release, and 1.18, 1.19, 1.22 and 1.24 in phase 0 and the image release. The skills link stays local (D33; 1.23 dropped). |
| a database and bucket per worktree, `pdvwt_<slug>`, by default; `--db NAME` | databases of their own (section 5.14, phase 4C) | Opt-in, per workspace (`penpot_wsN`), with a name value that takes `ref/pdv`'s names. The database of a removed worktree is listed as unused, not dropped. |
| the built-in profile seeded over the backend's nREPL (`seed.clj`); `.pdv-agent.json` | the default seed and the agent's credentials (item 4C.2) | Adopted: the engine is the starting point; the credentials go to `.devenv/agent.json`. |
| `seed verify` | `db verify` (item 4C.5), spike 0.23 | Adopted, over every file of the database. |
| profiles in a fixture repository, `bundle save`, the rebuild when a profile changes | seed sets (`new-devenv-later.md`, section 6) | Kept for later. A changed set warns; `force_db_reset` in the set asks for the rebuild. |
| `backend_heap` in a profile | `heap` of `[backend]` (section 5.9) | The setting stays in the configuration; the 2 GiB import goes into spike 0.2. |
| the admin console off in the backend, `stop` of stopped containers, the shared Postgres left alone, exit 0 and 143 as stopped | — | New to this plan: problems 50 to 52, items 1.27 to 1.29, and section 5.5. Item 1.27 has since landed in Penpot. |
| `testjvm` | the `testjvm` service and `test backend` (items 4A.1, 4A.2) | Built on Penpot's `test-repl`, which has shipped; `ref/pdv`'s reload, exit statuses, restart detection and idle exit are taken into it. `ref/pdv`'s `cold` under `run-isolated` is the plan's full-suite run (section 5.7). |
| `eval` | `test-repl eval` and the `clj_eval` tool, both in Penpot | Already there; `--target backend` is a call to the backend's nREPL, which item 1.32 publishes. |
| G1 in place of Shenandoah for the backend | item 1.30, spike 0.31 | Dropped (D34): spike 0.31 did not reproduce problem 53; `_env` keeps Shenandoah. `ref/pdv` may keep its override. |
| `repl`: cider-nrepl and a bridge to a host port | item 1.32 | New to this plan: problem 54. The port is published on loopback and cider-nrepl goes into the `:dev` alias, so no bridge is needed. |
| `lsp`: clojure-lsp run in the container | item 1.33, in the image release | New to this plan: problem 55. With clojure-lsp in the image, `ref/pdv`'s path translator stays `ref/pdv`'s. |
| `build-frontend` repairing `config.js` and write access | item 1.31 | New to this plan: problem 56. |
| `stop --watchers` and its bundle verdict | the `static` mode and `pdv svc status` (phase 3) | The verdict (none, dev build, stale or current release) goes into `pdv svc status` for a frontend in `static` mode (problem 57). |
| `restart --services backend` | `pdv svc restart backend` (phase 3) | Taken: a full process restart, never `(app.main/restart)` (problem 59). |
| `jobs`, `bug-report` | `jobs` and `report` (items 4A.5, 4A.6) | Taken, as commands of their own. |
| the instance found from the caller's worktree | the default workspace from the current directory (section 5.4) | Taken as the method for slots linked to worktrees. |
| `status` warnings: a mount source renamed or repointed, a stale label, idle panes | `pdv ws list` and `pdv svc status` (phase 3) | Taken into `pdv ws list`. |
| `skills/pdv/SKILL.md` | the skill of item 4A.4 | The model for its recipes. |

**What `ref/pdv` did not have, and now has.** An earlier description of the
colleague's tooling listed `jobs`, `report`, `slim` and `fatten`. At
`0ca38d7` `ref/pdv` had none of them; at `e58008e` it has `jobs` and
`bug-report`, and `slim` and `fatten` are its `stop --watchers` and
`start --watchers`. Here they are `jobs`, `report`, and `pdv svc stop` and
`pdv svc start` with the watchers named.

**The harness.** `test/parity.sh` is what lets `ref/pdv` change safely, and it
does not depend on the language of what it tests.

- *Offline*, it compares the windows `ref/pdv` would create with the ones
  `start-tmux.sh` creates, and checks the rules for the service
  selection, the caches and the heap. No container is touched.
- *Live*, it brings one workspace up twice, with `ref/pdv` and with
  `./manage.sh run-devenv`, and compares container state, published
  ports, mounts and tmux windows. With `--fast` it also checks that a
  recreate keeps every volume, that the repairs work, that a JVM
  carries the heap cap and that `status` reports a stopped instance. It
  removes the container of the workspace it tests, so it needs a
  workspace nobody is using.
- It runs on rootless and on rootful Docker. Its author runs rootless
  and has no rootful daemon; this plan was measured on a rootful one.
  The two machines together cover both modes (spike 0.13).

In this plan the harness moves into the repository in phase 1, before
the first change to the start path (item 1.14), and becomes the check behind "nothing changes
for someone who configures nothing" (section 7). It takes the command
to test (`--cmd pdv` or `--cmd manage`), and both must match one
recording: `pdv ws start` with no configuration, and `./manage.sh
run-devenv` for as long as it exists (D22). One thing changes
first. The reference it compares with is the `manage.sh` of the same
checkout, and the offline mode reads `start-tmux.sh` line by line. Both
stop working once phase 2 changes those files. So the reference becomes
a recording: the windows, ports, mounts and state of a workspace started
from the commit before phase 2, kept with the tests. The harness is
adapted from a pinned `ref/pdv` revision, `0ca38d7` or later, named in the
pull request, so a later change to `ref/pdv` cannot change what the recording
means. Its checks of `ref/pdv`'s database naming are left out, since the plan
names databases its own way. Its paths are relative to
the workspace and the home directory, because the mount sources differ
from one machine to another.

The recording changes only on purpose. Some pull requests mean to
change what a default start gives: a new mount (the shared cache
volume), another window, a different command. Such a pull request
updates the recording itself, and the diff of the recording is reviewed
like code: each changed line must be something the phase says it
changes. Any other pull request
leaves the recording alone, and the harness fails if the result moved.

**How it moves in.** The host-side workarounds arrive together, in
`pdv`'s first release (phase 2); the container-side ones are one pull
request each, in any order. Meanwhile `ref/pdv` stays outside the
repository and keeps working, with its own `pdv` command; a machine
that has both installs one under another name (D19). Its maintainer retires each workaround
once Penpot has shipped the replacement and they have verified it,
not when a pull request merges, and `ref/pdv` passes the flag through from
then on. Several of `ref/pdv`'s controls (starting and stopping windows of a
running instance, `status`) are replaced only by `pdv svc` and `pdv ws list` in
phase 3, so `ref/pdv` stays useful at least until then; whether it ends as a
thin alias or goes is its maintainer's call. Both are MPL 2.0, so code
can be copied.

Not carried over, because the move makes them unnecessary: loading
`manage.sh` from outside by sourcing it; the start script `ref/pdv` generates
and copies into the container; `_JAVA_OPTIONS`; the copy of `config.js`
kept in the home volume. From `ref/pdv`'s seeding: the bash half
(`lib/pdv-seed.sh`), by principle 8; a database named after the
worktree by default, and its removal with the worktree (principle 6);
the database choice and the heap kept in the worktree's git directory.

**What else the plan takes**

1. **Warm test JVM** (PR #12808, merged as `a421cf0b60` on
   2026-11-26). A second JVM in the container with an nREPL server on
   port 6067, started by the first test call;
   `backend/scripts/test-repl test <ns>` reloads changed code and runs
   the tests in it with `clojure.test`, and `test-repl eval` evaluates
   in it. Calls take turns through a lock per port, because they share
   the workspace's test database. The PR explains why tests cannot run
   in the live backend (the test helpers redefine global state). `ref/pdv`'s
   `testjvm` does the same job its own way, with clj-reload and kaocha.
   In this plan, Penpot's script is the base, because it has shipped:
   - It becomes a service, `testjvm`, on demand, with the `[tests]` heap
     limit. That answers the PR's question "tmux window or on demand?".
   - `test backend --focus` uses it; full-suite and cold runs start
     their own JVM under `run-isolated` (section 5.7).
   - From `ref/pdv` it takes, one pull request each against `test-repl`:
     kaocha with the repository's `tests.edn`, so a focused run selects
     tests as CI does; the exit statuses that tell a failing test from a
     failed reload, a timeout and a JVM that needs a restart; the
     restart check after a change to `deps.edn`, to `backend/dev` or to
     a namespace that is not reloaded, which also puts
     `backend/deps.edn` in its stamp (section 5.6) so `pdv svc status` says
     so; and an exit after two hours without a call, so a forgotten
     JVM does not hold 2 GiB.
2. **Thin MCP tools.** The PR adds `clj_test` and `clj_eval` to the
   Penpot MCP server in developer mode; they only call the scripts, and
   they are in Penpot since the merge. Its argument: agents follow a
   tool in their list more reliably than a command in a memory. The
   root-user problem (problem 24) is evidence for that: the memories
   did not stop agents from calling `docker exec`. This plan covers
   `pdv svc` and `test` with a skill and the CLI for now; offering them as
   tools is part of the gateway proposal (`new-devenv-gateway.md`).
3. **Rootless Docker.** With rootless Docker the container's root is the
   host user, and every other container user, including `penpot`, maps to
   a sub-uid that has no rights on the mounted repository. Watchers then
   fail with `EACCES`. `ref/pdv`'s `acl` is the working answer, and item 1.17
   moves it into `pdv ws start`:
   - The container user's uid on the host is measured, not computed: a
     one-shot container creates a file and the host reads its owner. When
     it is the host user's own uid (rootful Docker), nothing is granted.
   - The grant covers every entry the host user owns: read and write for
     the container user, the same as the default on directories, and a
     default for the host user too, so that the host can still write
     what the container creates. Symbolic links are not followed. The
     host needs `setfacl`.
   - It runs before the container starts, because the watchers install
     their dependencies within seconds. For a copied wsN it runs after
     the copy: `rsync` sets the ACL mask from its own modes, so a grant
     made on the parent beforehand ends up read-only.
   - A git worktree does not inherit the main checkout's ACL. Each tree
     is granted on its own.
   - A directory the host made can carry a mask that takes the write bit
     from the container user. `ref/pdv` then writes as root and gives the file
     to the directory's owner. The files of this plan that cross the
     boundary meet the same case: `config.env` from the host; the logs,
     stamps and lock files from the container. Each must be readable and
     replaceable from the other side: written to a temporary name,
     renamed, mode `0664` (section 5.2).
   - Files written in the container by `penpot` belong to a sub-uid on the
     host, so the host user may be unable to delete them. Clean-up
     commands (`clean`, cache clears) must run inside the container,
     never as host-side `rm`.
   - Any check of build files (`pdv svc fix-permissions`, the cache clear's
     message) must test "writable by `penpot`", not "owned by root": in
     rootless mode every host-created file looks root-owned from
     inside.
   - `[container] memory` depends on cgroup delegation, which rootless
     setups may lack. Warn, do not fail.
   - The daemon is the one the caller chose. A rootless daemon is often
     reached through `DOCKER_HOST`, which `manage.sh`'s `env -i` drops
     from its compose calls; pdv's compose calls carry it (D36).
   - Test every phase on both rootful and rootless Docker; phases 2 and 3
     are checked on rootful only, and their rootless rows run in phase 5
     (D40, D67).
4. **A second measurement.** 15.6 GiB with every watcher on and 4.7 GiB
   without the frontend watchers, on their machine. In line with section
   3.1: 11 GiB here before the language servers, about 13.5 GiB with
   them.
5. **Seeding.** The colleague's idea of filling a workspace's data from
   a git repository of `.penpot` files, through the backend's nREPL, is
   now in `ref/pdv`. Its engine gives `own` the default seed and `db verify`
   (section 5.14, phase 4C); its profiles and fixture repository are
   kept for later (`new-devenv-later.md`, section 6).
6. **An agent's setup guide.** `docs/setup-for-agents.md` takes an agent
   through setting the devenv up on someone else's machine: each step
   says whether it runs on the host or in the container, the output
   that means success, and the failures to expect. It is the model for
   the setup documentation of journey 6.1 and phase 4A.

**The language.** `ref/pdv` is bash. Its author proposed Babashka for
a port and accepted Python as the second choice. `pdv` is Python (D20).
`ref/pdv`'s seeding is Babashka and Clojure run inside the container
with the image's `bb`, and stays so when it is taken (D12): `pdv`
calls it in the container, as it calls the other scripts there, and
does not write it again.

### 5.17 Commands and flags

Every command and flag of `pdv`, and where each of `manage.sh`'s went
(D19). The "Since" column names the phase of section 7; the roadmap
there is the one source for delivery order, and this table follows it.
"Phase 2" is `pdv`'s first release.

**From `manage.sh` to `pdv`**

| `manage.sh` | `pdv` |
|---|---|
| `run-devenv` | `pdv ws start` |
| `run-devenv-agentic` | `pdv ws start --agentic` |
| `create-devenv` | none: `pdv ws start` creates what is missing |
| `attach-devenv` | `pdv ws attach` |
| `stop-devenv` | `pdv ws stop` |
| `drop-devenv` | `pdv ws drop` |
| `log-devenv` | `pdv ws logs` |
| `start-coding-agent <client>` | `pdv agent <client>` |
| `pull-devenv` | `pdv image pull` |
| `build-devenv` | `pdv image build` |
| `select-worktree NAME`, inside the container | `pdv serve NAME`, from either side |
| `version`, `build-*-bundle`, `build-*-docker-image` | stay in `manage.sh`: release builds, not the devenv |

The devenv commands of `manage.sh` keep working until item 3.9 removes
them. The MCP gateway proposal (`new-devenv-gateway.md`) brings
commands of its own if it is built.

**How the commands are grouped** (D28). What acts on a workspace's
container is under `pdv ws`, what acts on the services inside it under
`pdv svc`; there is no top-level shortcut such as `pdv start` or `pdv
stop`, so `pdv ws stop` and `pdv svc stop` cannot be mistaken for each
other. `pdv` with no arguments, `pdv help` and `pdv help COMMAND` print
the same as `--help`. A mistyped command, service, profile or flag
exits 2 with the closest known name ("did you mean `exporter`?") and
acts on nothing; extra arguments to a command that takes none are
refused the same way.

**Common to every command**

| Flag | Meaning | Since |
|---|---|---|
| `--ws N` | the workspace to act on, 0 to 5; default 0, or N when the checkout is wsN's copy or the checkout a wsN slot links to, from any of its directories (section 5.2, D32) | phase 2 |
| `--repo PATH` | the checkout to act on, when not the one of the current directory (section 5.2) | phase 2 |
| `--json` | machine-readable output, on `pdv svc status`, `pdv ws list`, `test`, `config`, `db status`, `du`, `profiles list` | phase 3, and with each command after |
| `-h`, `--help`; `pdv help [COMMAND]`; `pdv` alone | usage | phase 2 |
| `pdv help agents` | pdv's guidance for coding agents, as Markdown (D68) | phase 4A |

**The devenv image**

| Command | Flags | Since |
|---|---|---|
| `image pull` | — | phase 2 |
| `image build` | `--tag TAG`, `--push` | phase 2 |

**`ws start`: bring one workspace up**

It creates what is missing, returns once the tmux session exists, and
prints the workspace's URLs and the next commands to run. A new wsN is
a copy of ws0's `.git` and working files, uncommitted and untracked
ones included, without git-ignored files: no `node_modules`, caches or
build output, so a copy starts cold and carries no file owned by
another user (D30).

| Flag | Meaning | Since |
|---|---|---|
| `--sync` | copy the live repository into wsN before starting; not allowed on ws0 | phase 2 |
| `--attach` | attach to the tmux session after starting | phase 2 |
| `--agentic` | adds `mcp` and `serena` to the service list | phase 2 |
| `--serena-context CTX` | context passed to Serena; default `desktop-app` | phase 2 |
| `--opencode-config DIR` | mount DIR as the container's opencode configuration; also the key `[container] opencode_config` | phase 2; the key in phase 4B |
| `--workdir DIR` | ws0 only: mount DIR at `/home/penpot/workdir` and use `DIR/penpot` as the checkout; not with `--ws` or `--sync`; also the key `[container] workdir` | phase 2; the key in phase 4B |
| `--mount HOST[:CONTAINER][:ro]` | mount a host directory in the container, by default at `/home/penpot/mnt/<name>`; repeatable; joined to the key `[container] mounts`; applied when the container is created | phase 4B |
| `--gpu` | give the container the host's NVIDIA GPU, as `manage.sh run-devenv --gpu`; applied when the container is created | phase 2 |
| `--git-user-name NAME`, `--git-user-email EMAIL` | git identity inside the container; default from the host | phase 2 |
| `-e KEY=VAL` | environment variable for the session | phase 2 |
| `--recreate` | remove the container before starting; its volumes are kept | phase 2 |
| `--services LIST` | start exactly these services; an empty list starts none | phase 2 |
| `--clean`, `--no-clean` | override `clean_cache` for this start | phase 2 |
| | a service may carry its mode: `frontend:static`, `exporter:run`, `backend:remote` | phase 3 |
| `--backend-uri URL` | use a deployed backend for this start | phase 3 |
| `--wait` | wait until every selected service is ready, with the exit statuses of `pdv svc ensure` | phase 3 |
| `--ws new` | take a slot that was never used, after the developer confirms | phase 4A |
| `--yes` | answer the confirmation for a script | phase 4A |
| | warns, and starts, when the profile's estimated memory (section 5.8) and what already runs exceed the memory available | phase 4A |
| `--profile NAME` | start with a named profile | phase 4B |
| `--with LIST`, `--without LIST` | add or drop services from the profile's list for this start | phase 4B |
| `--db shared`, `own` or a name | the workspace's database (section 5.14) | phase 4C |
| `--branch REF` | put the workspace on that branch | phase 4D |

**The other `ws` commands**

| Command | Flags | Since |
|---|---|---|
| `ws attach` | — | phase 2 |
| `ws stop` | `--all`; removes stopped containers too, volumes kept; stops the shared infra when no running workspace needs it | phase 2; the infra rule in phase 3 |
| `ws drop` | `--all`; also removes the image on a full teardown | phase 2 |
| `ws logs` | the container's log; `--tail N` (default 50), `--no-follow` | phase 2 |
| `ws exec` | `-- <command>`; runs it in the container as `penpot` | phase 2 |
| `ws list` | `--json`; every workspace, running or not; replaces `ref/pdv`'s `status` | phase 3 |

**Other commands**

| Command | Flags | Since |
|---|---|---|
| `agent <claude, opencode, vscode or codex>` | `--bin EXE` in place of the client's executable; then anything else goes to the client | phase 2 |
| | starts the workspace when it is down, after the developer confirms; `--ws new` | phase 4A |
| `config` | `--json`; prints the resolved configuration and where each value came from | phase 4B |
| `profiles list` | `--json`; each profile, where it is defined, its services and modes, and its estimated memory; more `profiles` commands may follow | phase 4B |
| `browser` | `--ws N`; the developer's Chrome with a folder of pdv's own for the workspace, the browse extension added with one click the first time and paired by link, then the workspace's Penpot (section 5.13, D72) | phase 4E |

**Services of one workspace**

| Command | Flags | Since |
|---|---|---|
| `svc status` | `--json`; exit 0 when no service failed, 1 when one failed or exited or the workspace is down (section 5.5) | phase 3 |
| `svc start <name>…` | — | phase 3 |
| `svc ensure <name>…` | — ; exit statuses in section 5.4 | phase 3 |
| `svc stop <name>…` | — ; also stops the services that need it, and says so | phase 3 |
| `svc restart <name>` | `--clean` | phase 3 |
| `svc logs <name>` | `--since DURATION`, `--follow` | phase 3 |
| `svc fix-permissions` | — | phase 3 |
| `svc browser screenshot` | — | phase 4E |
| `serve [NAME]` | serve NAME's frontend (section 5.11); with no name, print the checkout served | phase 3 |

All of them take `--ws N` on the host and none inside the container.

**Disk**

| Command | Flags | Since |
|---|---|---|
| `du` | `--json` | phase 4D |
| `clean <category>` | — | phase 4D |

**Tests**

| Command | Flags | Since |
|---|---|---|
| `test <frontend, common, exporter or backend>` | `--focus NS`, `--json`; for `backend`, `--postgres-version 16` or `18` on an isolated run | phase 4A |
| `test e2e` | `--project NAME`, `--grep TEXT` | phase 4E |

**Data**

| Command | Flags | Since |
|---|---|---|
| `db status` | `--json` | phase 4C |
| `db reset` | empties the workspace's database and seeds it again | phase 4C |
| `db verify` | opens every file with the branch's code | phase 4C |
| `db drop` | `NAME`; refuses a database in use | phase 4C |
| `db clone` | `--as NAME` | after 4C, when its checks are designed (section 5.14) |
| `jobs` | a count, `--json`; recent backend tasks of the workspace's tenant, from the host or inside the container | phase 4A |
| `report` | bug-report checklist with container, tenant, database, branch and commit filled in; placeholders when the workspace is down | phase 4A |

**Environment variables**

| Variable | Meaning | Since |
|---|---|---|
| `PENPOT_REPO` | the checkout, when `pdv` runs outside one (section 5.2) | phase 2 |
| `DEVENV_TAG` | tag of the devenv image; default `latest` | phase 2 |
| `PENPOT_WORKSPACES_DIR` | where wsN directories live; default `~/.penpot/penpot_workspaces` | phase 2 |
| `PENPOT_FLAGS` | extra Penpot flags for the session; also written into `config.js` when the file is missing | phase 2 |
| | set from the `flags` key, for backend and frontend | phase 4B |
| `JAVA_OPTS` | inside the devenv, `bashrc` adds to it, and a limit given in it wins over the shadow-cljs JVMs' default; the backend's `_env` replaces it, as on develop, and appends `PENPOT_DEVENV_BACKEND_JVM_OPTS`; `entrypoint.sh` still replaces it, since `manage.sh`'s `build()` passes its `-Xmx1000m` default to the bundle builds | phase 2 |
| `PENPOT_DEVENV_*` | the settings of section 5.3 as variables, with defaults in the scripts; the config file writes them from phase 4B | phase 2 |

`manage.sh`'s `PENPOT_PLUGIN_DEV` is read by nothing and is not
carried over. `BUILD_STORYBOOK`, `BUILD_WASM` and
`SHADOWCLJS_EXTRA_PARAMS` belong to the release builds and stay with
them.

## 6. User journeys

How the design is used, by kind of work. Each journey says what the
developer does, what it costs, and from which phase of section 7 it is
possible. Remote machines and scratch checkouts have journeys of their
own in `new-devenv-later.md`.

Memory figures are sums of today's measured sizes (section 3.1), so they
are upper bounds: the heap limits of phase 2 should lower them. Against
all of them stands today's single option: 11 GiB at rest for every
workspace.

**Profiles shipped in `devenv.toml`** (phase 4B). Before they ship, the
same sets are written as a service list: `--services
frontend:static,backend` is the `backend` profile.

| Profile | Services | Settings |
|---|---|---|
| `full` (default) | frontend, storybook, exporter, backend | as today |
| `frontend` | frontend, backend | — |
| `backend` | frontend, backend | `frontend.mode = "static"` |
| `agent` | frontend, backend, mcp | the shared database; a developer can add `database = "own"` |

Everything else is a service list, a mode or a flag: storybook with
`--services frontend,storybook`, a deployed backend with `backend:remote`
and `--backend-uri`, the renderer with `wasm` in the list.

### 6.1 A new contributor, first day

Nothing to configure, and one thing to install.

1. `devenv/install` from `pdv`'s repository puts the `pdv` launcher
   on the `PATH`; it needs Python 3.11.
2. `pdv ws start --attach`, as the documentation says. The same services
   start in the same tmux session as `./manage.sh run-devenv --attach`.
3. What is different: the machine has more memory left, a status window
   lists every service with its state, and logs are also in
   `.devenv/logs/`. The cold compile at start is still there; the
   warm-cache setting removes it.
4. When the machine struggles, the first step is one flag:
   `pdv ws start --services frontend,backend`.

Cost: 11 GiB today, lower with the heap limits. From: phase 2 (limits,
`--services`), phase 3 (status window).

### 6.2 A frontend developer on one branch

Edits ClojureScript and SCSS all day. Most of the work touches only the
frontend, so the backend can be one that is already deployed. Wants
storybook now and then, and a local backend for the changes that need it.

```
pdv ws start --services frontend,backend:remote \
  --backend-uri https://hourly.penpot.dev --attach
```

or, from phase 4B, the same in the developer's file:

```toml
[defaults]
services = ["frontend", "backend"]

[backend]
mode = "remote"
remote_uri = "https://hourly.penpot.dev"

[frontend]
clean_cache = "auto"
```

1. Only the frontend starts. No backend, no database and no shared infra
   on this machine.
2. Open `https://localhost:3449` and log in with a password account of
   the deployed environment. Requests go to its backend; the page and its
   code are local. Its session cookie is the same `localhost` cookie a
   local workspace uses, so a second workspace in the same browser
   profile logs this one out (section 5.15).
3. The second start of the day is warm when the warm-cache setting is
   on: the dependencies have not changed, so the caches are kept.
4. `pdv svc status` shows the frontend compiling, then done. A build failure
   shows there with the file and line, without opening tmux.
5. Storybook, when needed: the tmux service menu, or
   `pdv svc ensure storybook`, which prints the URL. `pdv svc stop storybook`
   afterwards.
6. When a change needs the backend too — a new RPC call, a migration, a
   branch far from what the deployed environment runs — restart with
   `--services frontend,backend`. The two hold different data: the
   local one has the devenv's own users and files.
7. To check an export of local changes, the same restart is needed, plus
   `pdv svc ensure exporter`: the deployed exporter renders with its own
   frontend.
8. After pulling `develop` with new dependencies, `pdv svc status` says
   "frontend: restart needed, `deps.edn` changed". `pdv svc restart frontend`
   does it.

Cost: about 5.4 GiB against the deployed backend (frontend 4.9, the rest
0.5); about 6.5 GiB with a local backend. The limits of a deployed
backend are in section 5.15: the branch must match what it runs, and its
data is shared. From: phase 2 (warm starts, as an opt-in), phase 3
(deployed backend, services on demand, status).

### 6.3 A backend developer

Works on RPC handlers and the database. Needs the application to click
through, but does not edit the frontend.

1. `pdv ws start --services frontend:static,backend`, or
   `--profile backend` from phase 4B. The frontend is compiled once and
   served as files; the only JVM left running is the backend.
2. Edit and evaluate through the REPL as today.
3. `pdv test backend --focus backend-tests.db-test` runs in
   the warm test JVM: no start-up wait per run.
4. After a branch switch, `pdv svc status` names what needs a restart:
   the backend when `deps.edn` or `_env` changed, the frontend's build
   when its dependencies did. Source changes go through the REPL as
   today.
5. A branch with a migration goes in a workspace with a database of its
   own (journey 6.9).

Cost: 2–3.5 GiB (backend 1–1.3, the rest 0.5, the test JVM up to its
1.5 GiB limit while it runs). From: phase 3 (static frontend), phase 4A
(`test`).

### 6.4 A design-system developer

Works on components in storybook. Needs neither the backend nor the
exporter.

1. `pdv ws start --services frontend,storybook`. The status
   window shows the storybook URL.
2. Component and SCSS edits rebuild as today.
3. Storybook does not need a backend. To see a component in the real
   application at `https://localhost:3449`, add `backend:remote` and a
   deployed backend's address to avoid starting one here.
4. Visual tests of the design system:
   `pdv test e2e --project ds`. A failure prints the report URL
   with expected, actual and diff images.

Cost: about 6.3 GiB (frontend 4.9, storybook 0.9, the rest 0.5). From:
phase 2 (the service list), phase 3 (the deployed backend, the status
window), phase 4E (the served report).

### 6.5 A render-wasm developer

Works on the Rust renderer.

1. `pdv ws start --services frontend,backend,wasm`. The `wasm`
   service runs `render-wasm/watch`, which rebuilds the renderer on
   every Rust change. Today that is a command typed by hand in a spare
   window.
2. With the warm-cache setting there is no `cargo clean` at start, so
   the first build of the day is incremental.
3. Serena runs rust-analyzer when its language list names Rust.
4. Visual regressions: `pdv test e2e --project render-wasm`, then
   the report with the image diffs.

Cost: about 6.5 GiB with its local backend, plus the Rust build while it
runs (2.4 GiB peak). From: phase 2 (no forced clean, as an opt-in),
phase 3 (`wasm` service), phase 4E (report).

### 6.6 Reviewing a pull request without stopping your own work

1. `pdv ws start --ws new --services frontend:static,backend`.
   It asks for confirmation, prints the workspace it took, say ws2, and
   its URL. From phase 4D, `--branch feature-x` puts it on the branch.
2. With `--db own` (phase 4C) it gets an empty database of its own, so
   whatever the branch does to data or schema stays there. Without it,
   it uses the shared database, as today.
3. Open `https://localhost:23449`, try the change, run its tests:
   `pdv test backend --ws 2`. Use another browser profile than
   your own workspace's, or the two log each other out (section 5.15).
4. `pdv ws stop --ws 2`. The workspace stays for the next
   review, reopened with `--ws 2`.

Cost: about 2 GiB, plus one cold frontend compile. From: phase 4A
(`--ws new`, `test`); phase 4C for the database, phase 4D for
`--branch`.

### 6.7 One developer, several agents

The case that started this plan: ws0 for the developer, three more
workspaces with an agent each.

1. ws0 as in journey 6.2, here with a local backend (6.5 GiB).
2. Three agents, each with `pdv agent claude --ws
   new`. Each time the command shows the profile and its cost against
   the free memory, the developer answers `y`, a workspace with the
   `agent` profile starts, and the client is launched in it.

   Each workspace has a backend, the Penpot MCP and a live frontend.
   The frontend is live because agents mostly edit code: they need
   their changes compiled and the compiler's errors after each edit.
3. `pdv ws list` lists the four workspaces with branch, memory and
   state. An agent's broken build or dead service shows there.
4. For a task that does not touch the frontend, `--services
   frontend:static,backend,mcp` gives a workspace a third of the size.
5. Agents run tests through `test`: warm JVM, one run at a time per
   workspace.
6. An agent that needs Serena or a browser says so, and the developer
   starts it: `pdv svc ensure serena --ws 2`.
7. The agent's commits come to the main repository with
   `git fetch ws1`, on `ws1/<branch>`: then
   `git log develop..ws1/fix-x` from ws0 (phase 4D).
8. At the end: `pdv ws list` shows what is left, with sizes;
   `pdv ws stop --ws N` clears it.

Cost, per agent workspace, at today's sizes:

| Services | Size |
|---|---|
| `agent` (live frontend) | 6.5–6.8 GiB |
| frontend static, backend, mcp | 1.5–2 GiB |
| a full workspace, the only choice today | 11 GiB |

ws0 plus three `agent` workspaces come to about 27 GiB, too much for
this 31 GiB machine once the desktop and the shared infra are counted.
Two things bring it within reach. The heap limits of phase 2 should take
1–2 GiB off each frontend JVM (section 5.9), which would put four
workspaces near 19–23 GiB; that is an estimate, not a measurement. And
each workspace whose task allows it can use a static frontend. Four full
workspaces today would need 44 GiB. Serena adds 2–2.5 GiB to each
workspace that enables it. From: phase 3 and phase 4A; phase 4D for the
fetch from a workspace.

### 6.8 The same day, seen by an agent

What an agent does, on the host or in the container, with the same
commands.

1. `pdv svc status --json`: what runs, what is ready, the URLs.
2. `pdv svc ensure backend`: idempotent, returns when it is ready; the exit
   status says whether it is ready, its build failed or it timed out.
3. Edit code. Read `.devenv/logs/backend.log` as a file, or
   `pdv svc logs backend --since 2m`.
4. `test backend --focus <ns>`; on failure, read the output and repeat.
5. To compare with the parent commit: a checkout outside the
   repository, made and used on the same side, removed after.
6. To look at the result: the frontend is already compiling its edits
   (the build status says whether they compiled). Through browse (item
   4E.1), it opens the page in a tab of the developer's browser and
   takes a screenshot; with nobody watching, it uses the browser
   service (phase 4E), which the developer starts.
7. Anything else inside the container: `pdv ws exec -- <command>`.

What it no longer does: start its own JVMs, create worktrees inside the
workspace, call `docker exec`, capture tmux panes. From: phase 3
(services, logs), phase 4A (tests, guidance), phase 4E (browser).

### 6.9 A branch that changes the schema or the file format

1. `pdv ws start --ws 2 --db own`. The workspace gets an
   empty database and bucket of its own, with a development user and
   an access token seeded.
2. The migration runs against that database. Every other workspace keeps
   working on the shared data, untouched.
3. `pdv db verify --ws 2` opens every file with the branch's
   code and names the ones that fail.
4. To start again: `db reset --ws 2`. For a clean database without
   losing this one: `--db ws2_scratch`.
5. Someone whose workspace runs on the shared database and whose branch
   changes the migrations sees it in `pdv svc status`, which names this
   option.

From: phase 4C. Later, `db clone --ws 2 --as ws2_migration` copies the
data the workspace uses now, so the migration runs on realistic data
and `--db` with the old name goes back to the untouched original
(section 5.14).

### 6.10 A laptop with 16 GB

```
pdv ws start --services frontend,backend
```

with, from phase 4B, `[container] memory = "7g"` in the developer's file.

1. One working workspace as in journey 6.2: about 5.4 GiB against a
   deployed backend, 6.5 GiB with a local one, before the heap limits.
2. A second one only with a static frontend: about 2 GiB.
3. The container limit keeps a runaway compile inside its workspace; the
   laptop stays usable.
4. Disk: the shared caches mean a second workspace downloads nothing
   again; `pdv du` and `clean` show and reclaim the rest.

From: phases 0 to 3; phase 4B for the memory limit, 4D for `du` and
`clean`.

### 6.11 Working on the plugins runtime

1. `pdv ws start --services frontend,backend,plugins`, or in a
   running workspace `pdv svc ensure plugins`.
2. The service rebuilds the runtime on every change; the frontend's
   watch bundles it into `libs.js` about 2 s later, and a page reload
   shows it (spike 0.16).
3. An example plugin's own server, when needed:
   `pdv ws exec -- pnpm --dir plugins run start:plugin:contrast`.
4. `pdv svc stop plugins` when done.

Cost: about 6.5 GiB with its local backend, plus one Vite watcher (not
measured). From: phase 3.

### 6.12 When something is wrong

| Symptom | First step |
|---|---|
| Not sure what is running | `pdv ws list` |
| The workspace does not come up | `pdv ws list` shows the container's state and its last log lines; for a container left on a removed network, `pdv ws start --recreate` |
| A service selection is refused at start | the message names what to update: the image (`pdv image pull`) or the branch |
| A feature does not show | `pdv config` shows the resolved `PENPOT_FLAGS` and where each word came from |
| The application does not load | `pdv svc status`; then `pdv svc logs <service> --since 5m` |
| The build is broken | `pdv svc status` carries the file and line |
| A service died | `pdv svc restart <service>` |
| "Permission denied" on a cache | the cache clear names it; `pdv svc fix-permissions` |
| Serena has no language server | `pdv svc status` names it; usually extra checkouts inside the workspace |
| Odd behaviour after a branch switch | `pdv svc status` for stale dependencies; if it persists, `pdv svc restart frontend --clean` |
| Logged out of one workspace when using another | separate browser profiles per workspace (section 5.15) |
| The disk is full | `pdv du`, `clean <category>` |
| Reporting a bug | `pdv report` |

From: phases 0 to 4.

### 6.13 An agent tests a pull request in your browser while you review another

You are reviewing one pull request by hand. Another has a user-level
test suite, written for it by a person or by an agent from its issue
and its code, and an agent runs it.

1. `pdv ws start --ws new --branch <pr-branch> --services
   frontend:static,backend`: a workspace on that branch, with its
   frontend built once and no watcher.
2. `pdv agent opencode --ws 2`, with the task: run the suite against
   the workspace's address with browse.
3. The agent opens its tabs in your browser, grouped and collapsed, in
   the background. You keep working in your own tabs. When a step
   needs a login, it hands the tab to you; you log in with your
   password manager and click **Continue**.
4. It reports each case as passed or failed, with screenshots; a
   failure points to the tab where it happened, still open.
5. Meanwhile you review the other pull request in ws0, in your own
   workspace or with `pdv serve` (journey 6.14).

ws2's browse is paired with a browser profile of its own, not the one
you review in: the extension holds one workspace's relay at a time, and
both workspaces are `https://localhost` on different ports, so a shared
profile would also share the session cookie (D65, D72). The first time
that profile opens ws2, the agent hands you the certificate warning
with the login.

Cost: the second workspace, about 2 GiB; the browser is the one you
already run. From: phase 4E.1 (browse, any time after phase 2), phase
3 (`frontend:static`), 4A (`--ws new`), 4D (`--branch`; before it,
`--sync` and a checkout in the workspace).

### 6.14 Worktrees beside your checkout

One container with your branch, your backend and your data, and a
worktree for every light task; a workspace only for a task that needs
its own running stack (D55, D57). Andrey's way of working, with git on
both sides.

1. Your own file says it once:
   ```toml
   [pdv]
   repo = "~/work/penpot"

   [container]
   workdir = "~/work"            # Penpot, a fork, other projects
   opencode_config = "~/work/penpot-opencode"
   ```
2. `pdv ws start`, from any directory: ws0 in workdir mode, your branch
   in `~/work/penpot`, served at `https://localhost:3449`. The opencode
   server runs in the container; its ports are published on loopback,
   so a desktop or phone client pairs with one server for every branch.

**Reviewing a pull request that changes the frontend**

3. `pdv wt new pr-1234 --pr 1234`: a worktree at
   `~/work/penpot/.worktrees/pr-1234`, which git ignores, so Serena and
   clojure-lsp do not index it. Its dependencies come from the shared
   store and its compile cache from your checkout: seconds.
4. `pdv serve pr-1234` builds its frontend once (about 33 s) and
   nginx serves it at the same address, against your backend: same
   login, and the pull request's change tried on your own files.
5. `pdv serve penpot` goes back; `pdv wt rm pr-1234` when done.

**Editing on another branch without leaving yours**

6. `pdv wt new fix-tooltip -b fix/tooltip`, then `pdv serve fix-tooltip
   --watcher`: the frontend watcher moves to the worktree, ready in about
   32 s, then about 1 s per change. Your checkout's watcher stops
   meanwhile, so the memory is the same.
7. You edit `~/work/penpot/.worktrees/fix-tooltip` in your editor on the host,
   and commit on the host or in the container: git reads the worktree
   on both sides. `pdv test backend` runs in any worktree, each run
   with its own test database.
8. `pdv serve penpot` brings your own watcher back.

**An agent's task**

9. The agent in the container runs `pdv wt new` for its task and works
   there. Its commits are in your repository at once: `git log
   fix/flaky-test` on the host, no fetch.

**When it needs a workspace**

10. The pull request also changes the backend, the schema or the API;
    you want two versions side by side; several agents run browser
    tests at once; or it comes from a fork. Then `pdv ws start --ws N`
    on its branch (journeys 6.9 and 6.13), or `pdv ws link` from the
    fork's checkout. That workspace takes worktrees of its own: `pdv wt
    new` from its checkout puts them in `ws1/.worktrees/`, for its
    agents, on its stack.

Limits: a worktree runs its workspace's backend and database, not its
branch's; one checkout is served at a time; an agent in a worktree
shares the workspace's container and its checkout's `.git`, as an agent
in the workspace does.

Cost: one container; about 1 GB of disk per worktree; a frontend
watcher only while one runs. From: phase 2 (`--workdir`,
`--opencode-config`, `--services`), phase 3 (`pdv svc`, `pdv serve`),
4A (`test`), 4B (the file), 4G (`pdv wt`, git 2.48 in the image).

## 7. Roadmap

Phases in order, each after its spikes. Each ships on its own and leaves
the devenv working. This section says what each phase contains and how
it is judged; the tasks, files and commands of a phase are in its own
execution plan, written when the phase is picked up. Phase 2's is
`new-devenv-release-1.md`.

```
phase 0  independent fixes ─────────────── any time, one pull request each
phase 1  baseline
        │
        ▼
phase 2  pdv and selective startup  (the first release; closed, D62)
        │
        ├──► 4E.1 browse ─────────────────── any time after phase 2
        ▼
phase 3  services on demand  (closed, D69)
        │
        ▼
phase 4  chosen by need, each with its own plan; 4E first:
         4E browser and agent tests   4A agent tooling
         4B configuration and profiles
         4C own databases     4D disk and git
         4G worktrees beside a checkout ── on a local image until phase 5
         4F deeper frontend work (spikes) ── any time after phase 1
        │
        ▼
phase 5  cleanup, after the rest (D62):
         the image release (D48), then manage.sh's devenv commands point to pdv (3.9)
```

Item numbers are stable names. Items 1.1 to 1.24 keep the numbers they
had when this was one milestone, because sections 4 and 5 refer to
them; new items of phases 0 to 2 continue from 1.25.

**Done, for every phase.** Each phase below has its own list. These
apply to all of them:

- **Nothing changes for someone who configures nothing**, beyond what the
  phase says it changes. Checked by the parity harness (section 5.16,
  item 1.14): it starts `pdv ws start` with no config file, and `./manage.sh
  run-devenv` while it exists, and compares container state, published
  ports, mounts and tmux windows with the recorded reference.
- **`manage.sh` is not changed** (D22), until item 3.9, in phase 5,
  removes its devenv commands. A change to a file it shares with `pdv` keeps
  `./manage.sh run-devenv` passing the harness.
- **The baseline script is run before and after**, on the reference
  machine, and both outputs go in the pull request. A phase that
  promises less memory or less time shows the two numbers.
- **The automated tests pass**, and so does `scripts/ci` for the modules
  touched.
- **It works on rootful and on rootless Docker.** The harness runs on
  both: `ref/pdv`'s author has a rootless machine, and this plan was measured
  on a rootful one. Phases 2 and 3 are the exception: rootful only, their
  rootless checks done in phase 5, on the rootless machine (D40, D67).
- **The release builds are untouched**: the bundle workflow in CI is
  green.
- **The documents say what the code does**: the developer guide,
  `mem:devenv/core`, and `pdv --help`.
- **Its spikes are answered first**: the group of section 9 that gates
  the phase has its written answers before the work starts.
- **A migration and rollback note.** For a developer with running
  containers and existing volumes: what changes at their next start,
  what they do (if anything), and how to go back. Each phase's plan has
  this note, and its pull requests point to it.
- **Image changes go out together.** A change to the Dockerfile,
  `entrypoint.sh`, `init.sh`, `bashrc`, `tmux.conf`, `nginx.conf` or the
  `Caddyfile` waits for the next image release, so contributors pull
  once. A branch-side change that needs it says which image version.
- **`ref/pdv` keeps working.** A workaround leaves `ref/pdv` when its maintainer has
  seen the replacement shipped and verified, not when the pull request
  merges.

Memory targets below come from the measurements in section 3.1. They are
targets: if the measured limits give other numbers, the target changes
and the reason is written down.

### Phase 0 — Independent fixes

Fixes that do not depend on `ref/pdv`, on `pdv`, on the harness, or on
each other. Each is a pull request of its own, in any order, and each
runs its spike when it is picked up. A fix that touches the start path
also passes the harness once phase 1 has landed it. None touches
`manage.sh` (D22).

Every item of this phase has landed or been dropped (below). Starting
Serena after the cold compile, the start-order part of item 1.12, goes
with the branch's `start-workspace.sh` in phase 2 (task A1).

1.33 of the image release comes from `ref/pdv` (section 5.16); it
leaves `ref/pdv` as the last rule above says. Items 1.31 and 1.32
already landed in Penpot; their host-side remainder (the nREPL compose
override) is phase 2.

**Moved to phase 2.** Six items of this phase only changed
`manage.sh`. With `manage.sh` frozen (D22), each becomes behaviour of
`pdv`'s commands in its first release (item 1.35), and keeps its
number: the `pdv ws exec` command and the agent rule "never `docker exec`
directly" (1.11), the container recreated when its network is gone,
and `--recreate` (1.16), the image notice (1.20), `config.js` written
from `PENPOT_FLAGS` on the host (1.21), `pdv ws stop` of stopped containers
(1.28), and infra never recreated while it runs (1.29).

**Dropped.** Kept here by number so it is not picked up again:

| # | Change | Why |
|---|---|---|
| 1.23 | Commit `.claude/skills` as a link to `.agents/skills` | Each developer keeps their own Claude layout (D33). Pull request #13766 closed without merging. |
| 1.30 | The backend on G1: `_env` drops Shenandoah (problem 53) | Spike 0.31 did not reproduce the keyword loss on Zulu 27.28; `_env` keeps Shenandoah (D34). |

**Landed in Penpot.** Kept here by number only:

| # | Change | Where it landed |
|---|---|---|
| 1.10 | The stale documents on the worker policy corrected (problem 28) | `3733e5c4a2`, 2026-11-23 |
| 1.18 | `safe.directory` added only when missing (problem 39) | pull request #12667, 2026-11-27 |
| 1.27 | The admin console off in the devenv backend (problem 50) | `f7e61b8053`, 2026-11-19 |
| 1.5 | Sass pool of 4 | pull request #13763, 2026-12-14 |
| 1.11 | The cache clear fails loudly on a file it cannot delete, and names it | pull request #13764, 2026-12-14 |
| 1.13 | Agentic mode on Pythons older than 3.11: lazy `tomllib` import in the MCP config script | pull request #13765, 2026-12-14 |
| 1.22 | RPC handlers no longer reported as unused (`sm$` hook + exclude) | pull request #13772, 2026-12-14 |
| 1.31 | A frontend release build leaves `resources/public` directories and `config.js` in place (problem 56) | pull request #13767, 2026-12-14 |
| 1.32 | The backend's nREPL with `cider-nrepl-handler` from `:dev`, published on loopback via compose override (problem 54) | pull request #13770, 2026-12-14 |
| 1.12 | Serena analyses only the real source paths: `source_paths` in `.serena/project.yml`, `tmp/` and `external/` ignored. The native clojure-lsp has no heap limit to set (spike 0.7), so the container's limit stays its only ceiling | pull request #13776, 2026-12-14 |

Item 1.27 landed in another form than the plan's. `_env` lists
`disable-admin-console` among its own flags, after the developer's
`PENPOT_FLAGS`, so `enable-admin-console` turns the module back on from
`_env.local` today, and from the `flags` key once phase 4B puts the
configured list after `_env`'s (section 5.3). Nothing more is needed.

Item 1.11's loud cache clear is done; `pdv ws exec` and the agent rule
remain in phase 2 (Moved above). Item 1.32's Penpot side is done; the
host-only compose wiring that only `pdv` adds stays phase 2 (item
1.35).

### Phase 1 — Baseline

| # | Change | Where |
|---|---|---|
| 1.14 | The parity harness in the repository, adapted from a pinned `ref/pdv` revision, with a recorded reference: the windows, ports, mounts and state of a workspace started from the commit before phase 2. Paths in the recording are relative to the workspace and the home directory, so one recording serves every machine. It takes the command to test, `--cmd manage` or `--cmd pdv`, and both are judged against the same recording (section 5.16) | `scripts/`, from `ref/pdv`'s `test/parity.sh` |
| 1.1 | Baseline script: memory per service, peak memory, time until the editor opens a file, disk per category (start from the sampler in appendix B) | `scripts/` |

Spikes 0.13, 0.1 and 0.12 (section 9). Three people can run this at
once: one adapts the harness, one measures a full start and a
representative lean start (`--services frontend,backend`, through `ref/pdv`),
one runs rootless on their own machine. Performance runs are
sequential, on the reference machine.

**Done when** the harness passes against its recording on a rootful and
a rootless machine, and the baseline has, for the full and the lean
start: windows, ports, mounts, peak memory, memory at rest, and the time
until the editor opens a file. The acceptance thresholds of phase 2's
heap limits are agreed and written down (section 5.9).

### Phase 2 — `pdv` and selective startup (the first release)

The execution plan is `new-devenv-release-1.md`. In outline:

| # | Change | Track |
|---|---|---|
| 1.34 | `pdv`'s core, in its own repository (D39): the launcher on the `PATH` and the checkout lookup, `Instance(n)` (ports, names, paths, database numbers), the compose calls for infra and instance, unit tests; the compose command lines equal `manage.sh`'s for ws0, ws1 and ws5 (section 5.2) | P |
| 1.35 | `pdv`'s commands: `ws start`, `ws stop`, `ws drop`, `ws attach`, `ws logs`, `ws exec`, `agent`, `image pull`, `image build`, `help`, with the phase 2 flags of section 5.17. They carry the items moved from phase 0 (1.11, 1.16, 1.20, 1.21, 1.28, 1.29) and the host side of 1.32 | P |
| 1.8 | Service list honoured by the branch's `start-workspace.sh`; `--services` on `pdv ws start`; `mcp` in the list adds the `enable-mcp` flag, and the flag adds `mcp`, as today | A, P |
| 1.4 | `:storybook` compiled by the app watcher only when the service list names storybook | A |
| 1.25 | Dependencies installed once at start, before the watchers; `frontend/scripts/watch` no longer runs `pnpm install` | A |
| 1.26b | `pdv ws start` runs a service selection through the branch's script when the image and the branch support the same start version, and otherwise opens the windows itself, as `pdv svc start` does (D49, D52) | P |
| 1.17 | Rootless Docker: write access granted before the container starts, and after the copy for a copied workspace, by `pdv` | P |
| 1.2b | Heap limits for backend, shadow-cljs and test JVMs, from measured peaks; `_env` adds to `JAVA_OPTS`, and a limit the caller gives wins over the default | B |
| 1.3 | shadow-cljs JVMs return memory after the compile peak | B |
| 1.7 | `clean_cache` with the `auto` stamp, for frontend, wasm and exporter; `--clean` / `--no-clean`. Penpot's scripts clear by default; pdv sets `auto` (spike 0.5, D46, D47) | C |

Track P owns `pdv`'s repository: its code, tests and documents (D39).
Tracks A, B and C are pull requests to Penpot. Track A owns the
start path inside the container: the branch's `start-workspace.sh`,
the install step and the service-list variable of the watch scripts.
Track B owns heap settings: `_env`'s `JAVA_OPTS`, the `JAVA_OPTS` line
of each watch script, `scripts/ci`. Track C owns the cache-clear
scripts in `package.json`. A and B agree first on the variables each
watch script reads (`PENPOT_DEVENV_SERVICES`, `PENPOT_DEVENV_*_HEAP`),
so neither edits the other's lines. B and C can ship separately from P
and A, each when its checks pass. No track edits `manage.sh`.

**Done when**

| What | How to check |
|---|---|
| Default startup is unchanged | the harness passes offline and live against the recording, rootful, with `--cmd pdv` and with `--cmd manage`; rootless in phase 5 (D40, D67) |
| `pdv` covers the devenv | every row of section 5.17's table "From `manage.sh` to `pdv`" but `serve` works, and each `pdv` command works on a workspace `manage.sh` started |
| `pdv` runs from anywhere | from a directory outside any checkout, with `PENPOT_REPO` set, `pdv ws start` starts that checkout's ws0; from ws1's directory, it acts on ws1; on a checkout without `devenv/`, as every Penpot checkout is, it works; with Python older than 3.11, the launcher says how to install one and exits with an error |
| The first release works | `pdv ws start --services frontend,backend`: the editor opens a file against the local backend; `pdv ws exec -- ps -eo args` shows no exporter process; the frontend log shows `:main` and `:worker` and no `:storybook` |
| Leaving a service out saves its cost | the baseline of the lean start against the full one: the omitted services' memory is gone and the container's CPU is idle at rest |
| Mixed versions are handled | old image with this branch: `--services` opens the windows from pdv (D49, D52); a plain start works. New image with an older branch: a plain start opens today's windows |
| Installs happen once | a start runs `pnpm install` once per module; restarting the frontend window runs none |
| No ACL on rootful | after `pdv ws start`, `getfacl --skip-base` shows no ACL in the workspace; the rootless rows are phase 5's (D40, D67) |
| Every JVM has an explicit heap limit (track B) | `jcmd <pid> VM.flags` on both shadow-cljs JVMs and a test run shows the configured maximum; none shows a quarter of the host's memory. The backend had none by default (D41) until phase 3 gave it 2g (D67). This holds for starts by pdv; `manage.sh` keeps today's sizes (D42) |
| A limit from outside wins (track B) | with `JAVA_OPTS="-Xmx2g"` set before the start, `jcmd <pid> VM.flags` shows `MaxHeapSize` of 2 GiB on the backend and on the shadow-cljs JVMs |
| The limits pass the agreed thresholds (track B) | the thresholds of phase 1, measured on the reference machine: peak memory, cold start time to an editor with a file open, a real export, the frontend, backend and common tests, with no `OutOfMemoryError` in any log |
| The exporter's shadow-cljs JVM gives memory back (track B) | `jcmd <pid> GC.heap_info` ten minutes after the cold compile: the exporter's committed heap within 1.5 times the used heap (on G1 about 2.3 times). The frontend's keeps its compiled builds live and stays on G1, bounded by its limit (D44) |
| The cache setting works (track C) | default: a restart recompiles everything, as today. With `auto`: a second start with the same dependencies compiles a handful of files and is usable in under a minute, also after a branch switch that changes none of them; after a change to `deps.edn` or the lockfile it is cold again |
| Andrey's setup works | `pdv ws start --workdir <his folder> --opencode-config <his directory> --services ''` gives him a shell with his projects and his opencode configuration, as `manage.sh` does today; he tries it before the release |

Risk: 1.2 changes a default for the whole team (section 5.9).

**Closed without the image** (D62). Every row above holds on the
released image and a locally built one, except what the new image
itself brings, which moves to phase 5: the start stub and its version
label (1.26a), `bashrc` adding to `JAVA_OPTS` (1.2a), and the half of
1.26b and of the row "Mixed versions are handled" in which the branch's
start script runs a selection on the new image. Until then pdv opens
the windows itself (D52, D53), which needs no image change. The
rootless rows were already phase 3's (D40), and moved to phase 5 (D67).

### Phase 3 — Services on demand

Spikes first: 0.4, 0.14, 0.15, 0.16 and 0.32 (section 9).

| # | Change |
|---|---|
| 3.1 | — (the language, decided before phase 2: D20) |
| 3.2 | `pdv svc` with one optional daemon end to end, one that has a shadow-cljs build so failed builds are covered: `start`, `ensure` with its exit statuses and lock, `stop`, `status`, `logs`; log files under `.devenv/logs/`; ignore rules for `.devenv/` |
| 3.3 | The other services: `frontend`, `exporter`, `backend`, `mcp`, `serena` separate from `mcp` with its language list, `media-processor`, `wasm`, `plugins`, `frontend-tests`; the branch's `start-workspace.sh` starts the list through `pdv svc` |
| 3.4 | Modes: frontend `static`, exporter `run`; the storybook build inside the shadow-cljs server; `name:mode` in `--services` |
| 3.5 | `pdv ws list` across workspaces, with `--json`; status window and service menu in tmux; `pdv svc fix-permissions` |
| 3.6 | Dependency stamps and the migration warning (section 5.6) |
| 3.7 | `backend.mode = "remote"` and `--backend-uri`: the nginx template, reloaded as root, in the next image release (section 5.15); the shared infra started and stopped by the rule of section 5.4; the session question of section 5.15 decided |
| 3.8 | Docs: pdv's README, `devenv/README.md` and `pdv --help`; Penpot's `.devenv/README.md`, `devenv.md`, `agentic-devenv.md` and `mem:devenv/core` change with item 3.9, in phase 5 (D66) |
| 3.9 | Moved to phase 5 (D62): `manage.sh`'s devenv commands point to `pdv` once the rest has shipped |
| 3.10 | `pdv serve`: `select-worktree` (pdv's copy of Penpot's, which also finds `.worktrees/`) run from either side, the served checkout in `pdv svc status`; one build before serving, and `--watcher`, which moves the frontend service to the served checkout and back (spike 0.32; section 5.11, D24, D54, D55) |

3.2 comes first and alone: it settles readiness and failure handling.
After it, 3.3 to 3.7 can run in parallel, two or three at a time, on
the file split of "Working in parallel".

Outcome: services start and stop on demand from the host or the
container; frontend and design-system work can run with no local
backend.

**Where it stands** (D66). Every item of phase 3 is in pdv; the
rows below say where each landed. Work stayed in this repository on
purpose (D53): no Penpot image stub and no branch `start-workspace.sh`,
whose parts wait for the image release in phase 5 (D62). The rootless
rows move to phase 5 (D67); the memory targets are met with the
backend's 2g default (D67), also with the container held to the
reference machine's 31 GiB, so the JVMs size themselves as they would
there: `frontend:static,backend` rests at 1.9 GiB, `frontend,backend:remote`
at 2.7 GiB.

Checked live on 2026-12-18, on ws5 of a 62 GiB machine that is not the
reference: the system suite (`scripts/devenv-system`, its new `phase3`
step included) and the parity harness pass. `frontend,backend:remote`
rests at 2.7 GiB (target 6). `frontend:static,backend` rests at 3.3 GiB
with the backend unlimited (D41), whose JVM takes a quarter of the host
as its ceiling, at 1.3 GiB with a 1 GiB backend heap, and at 2.2 GiB
with 2g, which became pdv's default (D67). Those three are uncapped on
the 62 GiB host; held to 31 GiB, the 2g start rests at 1.9 GiB
(`measurements/2026-12-18/`).

In a real terminal attached to the session, prefix A opens the service
menu, and it starts and stops a service. With
`--profile hourly` (`backend:remote` on `https://hourly.penpot.dev`), a
password login in a browser profile of its own (D65), a rectangle drawn
in a new file and an image uploaded through the workspace all reached
the deployed backend: the file read back at revision 1 with both
shapes, and the image's media answered 200 through the workspace's
nginx.

The other rows, checked the same day on ws5:
- **Exporter `run`.** The exporter's own export (`/api/export`, a board
  to PNG) fails in develop in both modes: the render page refuses the
  `embed=true` the exporter sends, because `render.cljs` declares it a
  plain `:boolean`, which the JSON decoder leaves as the string `"true"`.
  With `::sm/boolean` there (in ws5's copy only, then undone), the
  export in `run` mode gives a 160×100 PNG, with no shadow-cljs JVM for
  the exporter. The fix is Penpot's, as a plain bug fix. With
  render-wasm on, the workspace's own PNG export renders in the browser
  and does not reach the exporter.
- **`pdv ws list`.** It listed only workspaces with a container, and
  `pdv ws stop` removes the container, so a stopped workspace was
  missing. Each slot without one now shows as `stopped`, with its
  branch, its link and `pdv ws start --ws N`; live, ws1 stopped beside
  ws2 and ws5 running.
- **The infra.** `ws stop --ws 5` left it up for ws2's backend;
  stopping ws2, the last local backend, stopped it. With none running, a
  `backend:remote` start of ws5 started no infra, `svc ensure backend`
  started it, and `ws stop --ws 5` stopped it again. Once, the first such
  start's container ended nine seconds in, not killed for memory, while
  the host's DNS was timing out; three runs of the same sequence did not
  repeat it.

Phase 3's rows are done; its rootless rows run in phase 5 (D67).

| What shipped | Where | Still open for the full item |
|---|---|---|
| `--services LIST` on `pdv ws start`; pdv copies its own `start-workspace.sh` into the container when a list is given (item 1.8 host side) | pdv-next #8 | the branch's script runs when the image and branch support it (D49); the image label waits for the release (D48) |
| `pdv svc status [--json]`: known services as `running` / `stopped` from tmux window presence | pdv-next #9 | — (readiness, mode, memory per service and the deployed backend's address came with phase3-leftovers) |
| `--backend-uri` + `backend:remote`: rewrite container nginx (6060/6061 → URI), skip infra and backend window; spike 0.15 mechanism + live against hourly | pdv-next #10 | image/template path, in phase 5 (D66); switch remote↔local without `--recreate`, kept for later. The session decision (D65) and the infra stop came with phase3-leftovers |
| `pdv svc start` / `stop`: open or kill tmux windows; `~/penpot/…` paths; stop frontend also stops storybook | pdv-next #11 | — |
| `pdv svc ensure backend` / `frontend`: `/readyz` and shadow `:main`/`:worker` (pane capture); idle shell or pane dead → `failed`; Ctrl-C on ensure stops the window; exit 0/2/3/4/5/130 | pdv-next #14 | — |
| `pdv svc logs` + pipe-pane into `.devenv/logs/`; per-service `flock` on start/ensure; `.devenv/.gitignore` | pdv-next #15 | — |
| `pdv svc ensure` for all known services; exit 4/5 include log tail; status probes for storybook/exporter/mcp/serena | pdv-next #16 | — |
| `pdv ws list [--json]`: every container; running → svc status; exited 0/143 stopped, other exit → failed + docker log tail | pdv-next #17 | — (status window, service menu and memory per service came with phase3-leftovers; stopped slots listed since) |
| `pdv svc fix-permissions`: chown/chmod build+cache paths penpot cannot write (writability test, not ownership) | pdv-next #18 | — (the cache clear's message names it since phase3-leftovers) |
| Registry: `media-processor`, `wasm`, `plugins`, `frontend-tests` (start/stop/status/ensure + start-workspace.sh) | pdv-next #19 | — (the `:test` build joins the frontend's server since phase3-leftovers) |
| Ensure needs (storybook / frontend-tests → frontend); exporter both panes piped + failed if either idle | pdv-next #20 | — |
| Log line timestamps + `--since` filter; plugins ready_log (`built in` / `watching for file changes`) | pdv-next #21 | — |
| `pdv svc restart [--clean]`; `/opt/cargo` in fix-permissions; `ws list` branch + cgroup `memory_mb` | pdv-next #22 | warm frontend restart needs Penpot C1 (watch:app still clears) |
| `pdv svc` from inside the container (local exec via `/.dockerenv`; refuse `ws` / `image`) | pdv-next #23 | — (`/usr/local/bin/pdv`, linked at `ws start`, D64) |
| `frontend:static` (item 3.4): the frontend built once and served, no frontend process; `name:mode` in `--services`, `pdv svc`, profiles and `config.toml`; the `backend` profile uses it (D60) | main | — (both came with phase3-leftovers, D66) |
| `backend_uri` in `config.toml` (`[defaults]`, `[profile.NAME]`, `[ws.N]`): the address `backend:remote` uses without `--backend-uri`; config and profile lists may name `backend:remote` (D61) | main | |
| pdv inside the container: its code copied into the checkout's `.devenv/pdv/` at each install, `/usr/local/bin/pdv` linked to it at `ws start` (D64) | phase3-leftovers | — |
| `exporter:run` (item 3.4): compiled once, node alone, one pane, no shadow-cljs JVM; a branch whose start differs is refused (D66) | phase3-leftovers | — |
| Storybook and frontend-tests build on the frontend's running shadow-cljs server, added and removed through its nREPL port with pdv's `nrepl-eval` (items 3.3, 3.4; D66) | phase3-leftovers | — |
| Status window (a start with a selection) refreshed only while shown; prefix S and prefix A, the service menu (item 3.5; D66) | phase3-leftovers | — |
| `svc status`: mode, memory per service and of the container, stale dependency files and migrations, the deployed backend's address (items 3.5, 3.6, 3.7) | phase3-leftovers | — |
| The infra follows the local backends: none for a start without a backend or test JVM, stopped when no running workspace has one, started first by `svc start` / `ensure` / `restart` (item 3.7; D66) | phase3-leftovers | — |
| A failed cache clear names `pdv svc fix-permissions` (item 3.5); pdv's README lists what pdv writes in `.devenv/` (item 3.8) | phase3-leftovers | Penpot's documents, with 3.9 in phase 5 |
| Sessions: a browser profile per workspace (D65); nginx rewritten in place until the image (D66) | phase3-leftovers | `wsN.localhost` revisited with 4C |

Also related, from phase 2's track ahead of the image release: selective
startup is usable today via the injected script; the parity path without
`--services` is unchanged.

**Done when**

| What | How to check |
|---|---|
| Every service is known | `pdv svc status --json` lists each registry entry with its state; the output is checked against its schema in the tests |
| `ensure` keeps its contract | for each service: `ensure` returns 0 only once the service answers, and for the frontend once `:main` and `:worker` have compiled; a second `ensure` returns at once and starts nothing; two `ensure` at the same moment leave one window; with a compile error, `ensure` returns 3 and the watcher stays alive, and after the fix the next `ensure` returns 0; a service whose command exits at start returns 4 with its last log lines |
| Stop and recover | after `pdv svc stop` no process of the service is left; a service whose process is killed shows `failed` in `pdv svc status`, and `pdv svc ensure` brings it back |
| Both sides agree | the same `pdv svc` command on the host and inside the container prints the same JSON |
| Logs are files | each service has a log under `.devenv/logs/`, readable from the host at the same relative path; `pdv svc logs` shows a coloured compile error as a plain line |
| Modes and the service list agree | `--services frontend:static,backend` serves a compiled frontend and runs no frontend process; a mode set for a service outside the list starts nothing |
| The modes do what they say | `static`: no frontend JVM, the application loads, `pdv svc ensure frontend` brings the watcher back. Exporter `run`: one JVM fewer and an export still works. Storybook: starting and stopping it adds and removes the `:storybook` build while the number of Java processes stays the same |
| Stale dependencies are named | after a change to `backend/deps.edn`, `pdv svc status` lists it under the backend; after `pdv svc restart backend` it is gone; in a worktree slot, `pdv svc status` runs without git errors |
| Another checkout can be served | with a worktree made by `pdv wt new`: `pdv serve <worktree>` builds it and loads that checkout's frontend against the running backend; `pdv svc status` names it; with `--watcher`, a `.cljs` change shows within 5 s and one shadow-cljs JVM runs; `pdv serve penpot` goes back, with its own watcher; a build that fails leaves the served checkout as it was |
| A deployed backend works | with `--services frontend,backend:remote`: log in with a password, open and edit a file, upload an image and see it (the redirect to object storage) |
| The infra follows the workspaces | start ws1 with `backend:remote` alone: no infra container runs; stop the last workspace with a local backend: the infra stops |
| `pdv ws list` is complete | it lists two running workspaces and a stopped one with its state |
| tmux still feels like home | attaching shows one window per running service plus the status window, and the service menu starts and stops one |
| The lighter setups are lighter | `frontend:static,backend` at rest at most 2.5 GiB; `frontend,backend:remote` at most 6 GiB |

Rootless, phase 2's paths included (D40), is checked in phase 5, on the
rootless machine (D67).

**Closed** (D69). Every row above was checked live on 2026-12-18. The
memory rows were measured on a 62 GiB machine with the container held to
the reference machine's 31 GiB; the reference machine reconfirms them at
its next baseline run, and a miss there reopens the backend's default,
not the phase. Spike 0.16 was run after the close, on 2026-12-21: yes,
after a reload (section 9).

### Phase 4 — Chosen by need

Each option is independent of the others unless it says so, and each
gets its own execution plan with its own acceptance tests when it is
picked. 4E is picked first (D25), and its item 4E.1 needs no `pdv svc`, so
it can start as soon as phase 2 has shipped.

#### 4A — Agent tooling

Needs phase 3.

| # | Change |
|---|---|
| 4A.1 | `test` for `frontend`, `common`, `exporter` and `backend`: dispatch per module, each module's shadow-cljs server reused when it runs (the exporter's nREPL port read from its file), heap limit, `enable-backend-asserts`, locks and `max_parallel`; full-suite and cold backend runs under `scripts/run-isolated`; `scripts/ci` calls it for those four |
| 4A.2 | `testjvm` service on Penpot's `backend/scripts/test-repl`, used by `test backend --focus`; `ref/pdv`'s kaocha selection, exit statuses, restart check and idle exit added to the script, one pull request each (section 5.16) |
| 4A.3 | `pdv ws start --ws new`, `pdv agent --ws N` starting a stopped workspace, `--ws new`, the confirmation and `--yes`, the slot rules of section 5.8 |
| 4A.4 | What agents learn of pdv's tools (D68). One skill, `devenv/pdv/agents/skills/pdv/SKILL.md` in the Agent Skills format, inside a Claude Code plugin (D71), that Claude Code, opencode and Codex read, with `ref/pdv`'s `skills/pdv/SKILL.md` as the model for its recipes: when to use `pdv svc ensure`, `svc status`, `svc logs`, `test`, `pdv ws exec`, `pdv wt` and `jobs`, and what not to do (start a JVM or a watcher of its own, `docker exec`, a worktree outside `pdv wt`). It stays short and sends the agent to `pdv <command> --help` for the options, so it does not restate them. It travels with pdv's copy in the checkout's `.devenv/pdv/` (D64), ignored by git, so it is in reach on the host and in the container. `pdv agent` hands it to each client by that client's own option for an extra skill or instruction file, which the execution plan settles per client, and never by writing into Penpot's tracked `AGENTS.md`, `.agents/skills/` or `.serena/memories/`, or the developer's own agent configuration. `pdv help agents` prints the same text as Markdown, for an agent started another way or one without skills. Penpot's `mem:devenv/core` and `agentic-devenv.md` get a line that points to it in phase 5, with item 3.9 |
| 4A.5 | `jobs [count]`: the newest rows of the workspace database's `job` table for its tenant, from `ref/pdv`'s `jobs` |
| 4A.6 | `report`: the bug-report checklist with the workspace's container, tenant and commands filled in, and placeholders when the workspace is down; from `ref/pdv`'s `bug-report` |

**Where it stands** (D59, D71). Every item's code is in pdv. Their
execution plans are `new-devenv-test.md` (4A.1, 4A.2) and
`new-devenv-agents.md` (4A.3 to 4A.6).
- 4A.1 and 4A.2: `pdv test` and the `testjvm` service, checked live by
  the system suite's `tests` step at phase 3's close (2026-12-18).
  Still open: `scripts/ci` calling `pdv test`, and `ref/pdv`'s additions
  to Penpot's `test-repl`, which are pull requests to Penpot.
- 4A.3: `--ws new` on `ws start` and `agent`, the confirmation, `--yes`,
  `pdv agent` starting a workspace that is down, and the memory line of
  every start, in unit tests. A live `--ws new` waits for a machine
  with a slot and the memory to spare.
- 4A.4: the skill, handed to Claude (`--plugin-dir`), opencode
  (`instructions`) and Codex (`developer_instructions`); `pdv help
  agents`. Live with Claude: it lists the skill and answers `pdv svc
  restart frontend`. opencode and Codex, and the three-task check, wait
  for a live session with each.
- 4A.5 and 4A.6: `pdv jobs` and `pdv report`, live on ws2 and on a
  stopped ws4 (2026-12-21).

**Done when**

| What | How to check |
|---|---|
| Backend tests reuse a warm JVM | `test backend --focus <ns>` twice: the second starts running within a few seconds; a failing test gives a non-zero exit code and a readable result; an `assert` that fails in backend code fails the test |
| Full backend runs are isolated | `test backend` with no `--focus`, while a transaction is held open in another workspace's database: `backend-tests.loggers-audit-consumers-test` passes; afterwards no private PostgreSQL or Valkey is left running |
| `jobs` and `report` follow the workspace | after a save in ws1, `jobs --ws 1` shows its webhook job; `report` with the workspace down still prints the checklist, with placeholders |
| Frontend tests start no JVM | during `test frontend`, with the watcher up, the number of Java processes does not change |
| Each module's tests are its own | for `frontend`, `common` and `exporter`, with `target/tests` removed and one test made to fail, while the frontend and exporter watchers run: `test <module>` compiles that module's suite, fails, and names the test; `test common` runs both its Clojure and its ClojureScript tests |
| CI is unchanged | `scripts/ci` runs the same nine modules and gives the same results as before |
| Test runs do not pile up | a second `test` in the same workspace while one runs gets a clear "busy" answer; the number of test JVMs never passes `max_parallel`; a killed run leaves no lock behind |
| Slots are safe | a stopped slot with uncommitted changes is never taken by `--ws new`; two `--ws new` at the same moment get two different workspaces; a start killed halfway does not hand its slot to the next; with every slot used, the message lists them |
| Nothing starts unconfirmed | `pdv agent claude --ws new` with no terminal starts nothing; answering `N` starts nothing; `--yes` starts it |
| Agents use it | given three test tasks in a fresh session, an agent runs them through `test` and starts no JVM of its own |
| Agents find the guidance (D68) | in a session started by `pdv agent` with each of `claude`, `opencode` and `codex`, the agent lists pdv's skill, and asked to restart the frontend it runs `pdv svc restart frontend` without being told the command; `git status` in the checkout shows nothing new; a unit test fails when the skill names a command or flag pdv's parser does not have |

#### 4B — Configuration and profiles

Needs phase 3.

| # | Change |
|---|---|
| 4B.1 | The developer's file at `~/.config/pdv/config.toml`, with `[pdv] repo`, `[container] workdir` and `[container] opencode_config` (D23) |
| 4B.2 | Config layers, checked when read → `<workspace>/.devenv/config.env`, written atomically; `config` command |
| 4B.3 | Profiles: the mechanism, `--profile`, `[ws.N]` overrides, `--with` and `--without`; the four shipped profiles; the shell profile (no services) in the documentation (D26) |
| 4B.4 | The `flags` key in every layer and in profiles; `config.js` and the backend's `PENPOT_FLAGS` written from the one list; a hand-written `penpotFlags` line left alone until a layer sets flags |
| 4B.5 | `[container] memory` and `bind` |
| 4B.6 | Workspace inferred from the current directory |
| 4B.7 | Extra host directories mounted in the container (D63): `--mount HOST[:CONTAINER][:ro]` on `pdv ws start`, repeatable, and the key `[container] mounts`, a list of the same strings, in the developer's file, `[profile.NAME]` and `[ws.N]`; the lists join, the file's before the flags'. `HOST` is absolute or starts with `~`, and must exist; `CONTAINER` is absolute or relative to `/home/penpot`, by default `/home/penpot/mnt/<HOST's name>`; read-write unless `:ro`. Refused: a target on or under `~/penpot`, `~/workdir` or `~/.config/opencode`, and two mounts with one target. Added by a compose override file of pdv's own, when the container is created: a running container keeps its mounts, and `ws start` names the difference and asks for `--recreate`. `pdv config` shows the list with each entry's source |

Spike 0.30 first; answered (D76). The execution plan for what is
left is `new-devenv-config.md` (D76).

**First cuts in pdv-next (not yet the full items above).**

| What shipped | Where | Still open for the full item |
|---|---|---|
| Shipped profiles `full` / `frontend` / `backend` / `agent`; `pdv profiles list`; `ws start --profile` / `--with` / `--without` (service lists only); the `backend` profile runs `frontend:static` (D60) | this branch | — |
| `[defaults] profile` or `services` and `[profile.NAME] services` in `~/.config/pdv/config.toml`; custom profiles in `profiles list`; default profile or list on plain `ws start` | this branch | — |
| 4B.6: the workspace from the current directory (the launcher finds the checkout, a wsN copy is wsN) | this branch | — |
| `[container] workdir` / `opencode_config`; `[ws.N] profile` / `services`; `pdv config [--ws N] [--json]` | this branch | — |
| `flags` in `[defaults]` / `[profile.*]` / `[ws.N]` (joined); `config.js` managed rewrite + `.bak`; `.devenv/config.env` written at `ws start` | this branch | — |
| `[frontend]` / `[backend]` / `[exporter]` / `[tests]` heaps and `clean_cache`; `[ws.N]` / `[profile.*]` overrides; session + `config.env` | this branch | `[serena] lsp_heap` left for later; modes stay in the service list (D76) |
| `[container] memory` (docker update; warn on rootless) and `bind` (publish ports on that address) | this branch | — |

**Where it stands** (D76). Every item of 4B is in pdv, after the plan
`new-devenv-config.md`. Unknown tables and keys stop pdv;
`[defaults] services` and `[agents] default_profile` are read; a service
started from the host reads the file again, so a heap or flag changed
there reaches `pdv svc restart`; the backend takes the configured flags
after `_env`'s, each flag's last word alone; `svc ensure mcp` adds
`enable-mcp` to `config.js` and every rewrite says to reload; extra
mounts come from `--mount` and the `mounts` keys. Live on ws5
(2026-12-22): `disable-backend-asserts` left `*assert*` false, a heap
changed in the file reached a restart, a read-only mount refused a
write, `--recreate` kept `--mount`; the system suite's `config` step
passes, and the suite now runs with an empty configuration of its own.
Left for later: the `[serena]` keys, `[backend] db_pool`.

**Done when**

| What | How to check |
|---|---|
| The keys match the flags | with `[container] workdir` and `opencode_config` in the developer's file, `pdv ws start` gives the same container as `--workdir` and `--opencode-config` give |
| No config means no change | `pdv config` with no file prints the defaults, and the workspace is the phase 3 workspace |
| The file serves every checkout | with `repo` set, `pdv config` from a directory outside any checkout reports that checkout; from ws1's directory, ws1 |
| The config file drives the settings | with a heap, a service list and a profile in `~/.config/pdv/config.toml`: `config --ws 1` shows each value and the file it came from; `.devenv/config.env` holds them; after a restart `jcmd` shows the new heap |
| Mistakes are caught | a misspelt key or a wrong value stops with an error naming the file and the key |
| Flags follow the configuration | with `enable-login-with-ldap` in a profile and `disable-login-with-ldap` in `[ws.1]`: `config --ws 1` shows the resolved list with `disable-login-with-ldap` last; `config.js` and the backend's `PENPOT_FLAGS` carry the same list; a service list with `mcp` gives `enable-mcp` on both sides |
| A hand-written `config.js` survives | with a customised `penpotFlags` line and no `flags` key, a restart leaves the file byte for byte the same; after a `flags` key is added, the old file is in `config.js.bak` and the start has printed the words the configuration did not carry |
| The shipped profiles run | a test loads every profile of the committed file and fails on a service or key the code does not have; by hand, each profile starts exactly its services in its modes |
| The workspace follows the directory | run from the ws1 directory, `pdv config` reports ws1 |
| Container settings apply | `docker inspect` shows the memory limit; with `bind = "127.0.0.1"`, `docker port` shows loopback only |
| Extra directories are mounted | with `--mount ~/notes` and `mounts = ["~/data:/data:ro"]` in `[ws.1]`: `docker inspect` on ws1 shows both; a file written in `~/mnt/notes` in the container is on the host; writing in `/data` fails; `pdv config --ws 1` lists both with their sources; with no mounts configured, the parity harness passes unchanged |
| A mount change is not lost | adding a mount while ws1 runs: `ws start --ws 1` says which mounts differ and that `--recreate` applies them; after `--recreate`, `docker inspect` shows the new list |
| Mount mistakes are caught | a missing host directory, a relative host path, a target under `~/penpot` or two mounts on one target: the start stops with an error naming the flag, or the file and the key, before any container is touched |

#### 4C — Databases of their own

Needs phase 3. Spike 0.23 first; answered (D77). The execution plan is
`new-devenv-db.md` (D78).

| # | Change |
|---|---|
| 4C.1 | `--db own`, `--db NAME` and the `database` key: an empty database and bucket per workspace, or under a name, on the shared servers, recorded in `devenv_meta`; `db status` with the unused ones, `db reset`, `db drop` |
| 4C.2 | The default seed: an owner with a team, and an agent user with an access token, created over the backend's nREPL from `ref/pdv`'s `share/seed.clj`; the agent's credentials in `.devenv/agent.json`, ignored by git |
| 4C.3 | `scripts/psql` follows the workspace: today `--ws` works only with `--test` and the main database is always `penpot`; it reads the workspace's database name |
| 4C.4 | The session isolation decided in phase 3 (section 5.15), required here: two workspaces with different databases share the `localhost` cookie |
| 4C.5 | `db verify`: every file of the database opened read-only with the branch's code, one verdict per file, exit 3 on a failure |

**Done when**

| What | How to check |
|---|---|
| An empty database is usable | after `--db own`: log in with the seeded user, and the token in `.devenv/agent.json` works against the API, from the host and from the container |
| A named database sits beside `own` | `--db ws2_scratch` on a ws2 that has its own: both exist; `db status` lists `penpot_ws2` as unused; `--db own` returns to it unchanged |
| `db verify` judges files | on a database with a file whose data this branch's schema refuses (one spoiled on purpose, as in spike 0.23): that file fails with its schema path, the others pass, the exit code is 3; a second run gives the same verdicts, and a file at a newer version keeps it |
| `psql` reaches it | `scripts/psql --ws 2` opens `penpot_ws2` |
| Sessions do not collide | logged in to ws0 and to a ws2 with its own database at once, by the decided means: both reload logged in; logging out of one leaves the other logged in |
| Data is never dropped by accident | `pdv ws stop` keeps the database and the bucket; only `db reset` empties them and `db drop` removes them; `db drop` refuses a database in use and `db reset` refuses `shared` |
| Migrations stay where they ran | a migration applied in ws2's database is absent from the shared one |

`db clone` comes after `own`, with the checks spike 0.23 tried by hand
(section 5.14, D77).

**Where it stands** (D78). Every item of 4C is in pdv, after the plan
`new-devenv-db.md`:
- `--db own` or a name, and the `database` key, set the database in the
  workspace's session.
- pdv's backend start makes a missing database, and a seed in the
  background writes `.devenv/agent.json`.
- `--db` on a running workspace moves its backend.
- `pdv db status`, `reset`, `drop`, `verify` and `psql`.
- `jobs`, `report`, `ws exec` and `svc status` follow the workspace's
  database.

Live on ws5 (2026-12-22): the token answered from the host and the
container; a backend restart kept `agent.json`; a file made on `own`
was back after a move to a scratch database; `db verify` failed a file
broken on purpose, twice; `db reset` reseeded; the system suite's `db`
step passes. Open: the check by hand of two workspaces logged in at
once through `pdv browser`.

#### 4D — Disk and git

Needs phase 3. Spike 0.22 first; answered (D79). The execution plan is
`new-devenv-disk.md` (D80).

**Where it stands** (D80). Every item of 4D is in pdv:
- each copy pdv makes is a git remote `wsN` of the main checkout, and a
  test proves the fetch runs nothing the copy sets;
- `--branch REF` starts a new copy on `wsN/NAME`;
- a new copy's pnpm store is linked to the main checkout's, and
  `pdv dedupe` relinks older copies, `node_modules` included;
- `pdv du` and `pdv clean` by category.

Live on ws5 (2026-12-23): 5.5 GB of checkout to 4.0 GB, `du` matching
plain `du` over every checkout, the system suite's `disk` step passes.
The 8 GB per workspace counts the home volume (3.7 GB on ws5), which
item 1.6's shared cache volume shrinks at the image release.

| # | Change |
|---|---|
| 4D.1 | Each workspace registered in the main repository as a git remote `wsN`; `--branch` |
| 4D.2 | Shared pnpm store: a copy's `.pnpm-store` gets the source's `v11/files/` hard-linked on the host and its own `index.db`; existing workspaces' store files that main's store holds are replaced by links. Same file system only; otherwise the store fills as today (spike 0.22, D79) |
| 4D.3 | `du` and `clean` |

**Done when**

| What | How to check |
|---|---|
| Commits come back with a fetch | after a commit in ws1, `git fetch ws1` in the main repository shows it on `ws1/<branch>`; `git fetch --all` does the same for every workspace |
| `--branch` works | `pdv ws start --ws new --branch <ref>` comes up on that branch |
| An extra workspace is smaller | `pdv du` after its first full start: at most 8 GB (today about 23) |
| The pnpm store is shared | `pnpm install` in a second workspace downloads nothing |
| `du` and `clean` are right | `du`'s totals match the file system within a few percent; `clean <category>` removes that category only |

#### 4E — Browser and agent tests

First of phase 4 (D25). 4E.1 needs phase 2 and spike 0.33, answered (D72);
4E.5 needs 4E.1; the rest needs phase 3 and spikes 0.24 to 0.26,
answered (D74). The execution plan for 4E.1 and 4E.5 is
`new-devenv-browser.md` (D73); for 4E.2 to 4E.4,
`new-devenv-browser-service.md` (D75).

| # | Change |
|---|---|
| 4E.1 | browse for an agent in the container: in the image at a pinned version with its updates off, its relay port published on loopback per workspace by a compose override file that only `pdv` adds, at the same number inside the container (`OPENCODE_BROWSER_PORT`) with the relay on every interface there (spike 0.33, D72), its MCP entry in the user-level configuration of each agent installed in the container (D73), pairing documented, one browser profile per workspace; a skill for running a pull request's user-level test suite with it (section 5.13) |
| 4E.2 | `browser` service: headless Chromium, one debugging port per workspace |
| 4E.3 | `pdv svc browser screenshot` |
| 4E.4 | `test e2e` with the HTML report served by nginx |
| 4E.5 | `pdv browser [--ws N]`: a Chrome user data folder of pdv's own per workspace, the extension added there with one click in the Chrome Web Store, the pairing done by browse's own pairing link (section 5.13, D72) |

4E.1's image part goes in the image release (D48).

**Done when**

| What | How to check |
|---|---|
| An agent in the container drives your browser | opencode in ws1, browse paired with your browser: it opens ws1's Penpot in a background tab, logs in after you take over and hand the tab back, opens a file and edits a shape; the screenshot shows the shapes |
| A suite runs end to end | given a short user-level test suite for a pull request, the agent runs every case and reports each as passed or failed, with a screenshot for each failure |
| Two workspaces keep their tabs apart | agents in ws1 and ws2, each paired through its own relay port with its own profile of the developer's browser, each drives only the tabs it opened; both work at the same moment |
| The browser is one command | `pdv browser --ws 1` on a machine that never ran it: after one click on **Add to Chrome**, ws1's relay lists the browser as connected with nothing typed; a second run opens ws1's Penpot in the same window and asks for nothing; the developer's own Chrome profiles are unchanged |
| A fresh profile gets past the certificate | `pdv browser`'s window, on a folder that never opened the workspace, loads Penpot with no warning; another site's self-signed certificate still warns. Without the flag, the agent's first tab stops on Chrome's warning and the agent hands it over |
| The browser service renders Penpot | `pdv svc ensure browser`, open a file: the screenshot shows the shapes, so WebGL2 works without a GPU |
| Each workspace has its own browser | two workspaces, two debugging ports, and an agent in each drives only its own |
| A headless browser can be watched | `chrome://inspect` on the debugging port shows the page live and accepts a click |
| A failed visual test can be inspected | `test e2e` with a test made to fail prints a URL; the page shows expected, actual and diff, and the trace opens |

**Where it stands** (D73). 4E.1 and 4E.5 are in pdv, after the plan
`new-devenv-browser.md`: every start publishes the relay's port
(parity checked on ws5), and `pdv browser` installs browse, adds it to
the container's agents, opens a Chrome folder of the workspace's own and
pairs it by link. Live on ws5 (2026-12-21): one click on **Add to
Chrome**, the pairing with nothing typed, a folder that never opened
Penpot loaded it with no certificate warning, a second run only opened
Penpot, and Claude Code in the container listed browse among its MCP
servers; the system suite's `browse` step passes. Open: an agent session
in the container driving the window (it needs the agent's credentials
there), a pull request's suite run with the `pr-tests` skill, and two
workspaces through `pdv browser` at once (the spike showed two profiles
and two relays working together). Spikes 0.24 to 0.26 answered yes
(D74). 4E.2 to 4E.4 are in pdv, after the plan
`new-devenv-browser-service.md` (D75): every start publishes the
browser's debugging port, `pdv svc ensure browser` starts the headless
Chrome, `pdv agent` points a host agent's Playwright at it,
`pdv svc browser screenshot` takes its picture, and `pdv test e2e` runs
the Playwright suite with its report served at `/playwright-report/`.
Live on ws5 (2026-12-22): a drawn shape in the screenshot, a failed
visual test with its images and a working trace viewer, and the system
suite's `browser` and `e2e` steps. Open: two workspaces' browsers at
once with an agent in each.

#### 4F — Deeper frontend work (spikes)

Independent; any time after phase 1, ideally by someone who knows the
frontend build.

| # | Change |
|---|---|
| 4F.1 | Spike: `:worker` as a module of `:main` |
| 4F.2 | One asset watcher for app and storybook |
| 4F.3 | Compile-thread limit; GC choice confirmed with the baseline |
| 4F.4 | Cache directory per branch |

**Done when.** These are spikes, so done means a written answer, not a
feature:

- each has a short note with the baseline numbers before and after
  (files compiled, heap used, time to a usable frontend), what broke, and
  a decision: adopt, drop, or what is missing to decide;
- for the worker spike in particular: the workspace opens, thumbnails
  render and exports work with the merged build before any number counts;
- an adopted spike becomes ordinary items in a later plan, with its
  own checks.

#### 4G — Worktrees beside a checkout

Needs item 3.10 and git 2.48 in the image: one relative worktree locks
git 2.47, the released image's, out of the whole repository (spike
0.34, D55). The newer git is on Penpot's branch `alotor-devenv-git`, so 4G is built and
checked on a locally built image (`pdv image build`), and reaches
everyone with the image release (D48).

| # | Change |
|---|---|
| 4G.1 | `pdv wt new NAME [REF \| -b BRANCH \| --pr N]`, `pdv wt list`, `pdv wt rm NAME`, from either side: `git worktree add --relative-paths` in `<checkout>/.worktrees/`, refused when the host's or the workspace's git is older than 2.48; dependencies from the checkout's store (`.pnpm-store` a link to it in each worktree); the shadow-cljs cache copied from the main checkout; the renderer's output copied when `render-wasm/` matches, built otherwise. `list` shows each worktree's branch, size and whether it is served; `rm` refuses uncommitted changes without `--force` and keeps the branch |
| 4G.2 | Worktrees in any workspace, in the checkout's `.worktrees/`: `pdv wt new` adds it to `.git/info/exclude` on a branch that does not ignore it; a new copy leaves the checkout's worktrees behind; `ws start --sync` refused while a copy has worktrees (D57) |
| 4G.3 | git 2.48 or later in the image, from trixie-backports (2.53); on Penpot's branch `alotor-devenv-git`, released with the image (D48) |
| 4G.4 | The agents' skill (4A.4): in workdir mode, a task goes in a `pdv wt` worktree; a task that changes the backend, the schema or the API asks for a workspace |

**Where it stands.** 4G.1 and 4G.2 run on the host, for ws0 and for
a wsN copy, checked on ws2 with the local image: git and commits on
both sides, a worktree made with plain git in the container read on the
host, two installs sharing the checkout's store. From the container,
`pdv wt` runs since pdv is there (D64); an agent there can also make its
worktrees with plain git, which `worktree.useRelativePaths`, set by the
first `pdv wt new`, makes relative. 4G.3 is on `alotor-devenv-git`.
Building and serving a checkout's frontend is item 3.10's (D54): `pdv
serve NAME` finds a worktree in `.worktrees/` through pdv's copy of
`select-worktree`, and `pdv wt list` and `pdv wt rm` know the one served
and the one the frontend watch runs in.

**Done when**

| What | How to check |
|---|---|
| Git works on both sides | a worktree made by `pdv wt new` on the host: `git status` and a commit in the container; one made in the container: the host's `git log` shows its commit; from `~/penpot`, `git worktree prune --dry-run -v` lists nothing; the same in a wsN |
| An old git is refused | with a git older than 2.48 on either side, `pdv wt new` makes nothing and the repository has no `extensions.relativeWorktrees` |
| A worktree is cheap | `pdv wt new` with the frontend's dependencies returns within a minute; a second worktree's `node_modules` adds under 100 MB; its first build compiles only the files that differ from the main checkout |
| Review and editing work | `pdv serve NAME` shows the worktree's change at ws0's address; `pdv serve NAME --watcher` follows a `.cljs` change within 5 s with one shadow-cljs JVM running; `pdv serve penpot` goes back |
| Nothing is lost | `pdv wt rm` refuses a worktree with uncommitted changes; with `--force` the folder and its `git worktree list` entry are gone and the branch stays |

### Phase 5 — Cleanup

After phases 3 and 4, or the options of phase 4 that are picked (D62).
Both items change what every contributor runs, so they come once the
rest has shipped and settled: one image pull and one change of habit,
not one per phase. The rootless checks of phases 2 and 3 (D40) run here
too, on the rootless machine, against the released image (D67).

#### The image release

One pull request and one image, built and released at the end of the
plan, once every other phase's image changes are on the branch (D48). Spike
0.8 is answered (D45); spike 0.9 comes before item 1.9.

| # | Change | Where |
|---|---|---|
| 1.2a | `bashrc` adds to `JAVA_OPTS` and no longer replaces it (`bashrc:5`, for every shell). `entrypoint.sh:40` still replaces it: `manage.sh`'s `build()` runs the image with its `-Xmx1000m -Xms50m` default, which the bundle builds must not get, and pdv's variables reach the shells through `docker exec`, not the entrypoint | `docker/devenv/files/entrypoint.sh`, `docker/devenv/files/bashrc` |
| 1.6 | Shared cache volume (`penpotdev_cache`), including the emscripten cache and the whole cargo home; rustup stays in the image; the start resolves the Clojure dependencies again when a resolution fails (spike 0.8, D45) | `docker-compose.main.yml`, `render-wasm/_build_env`, `entrypoint.sh` |
| 1.19 | One cargo home, writable by the container user, for every way into the container; designed with the cargo part of 1.6 | `docker/devenv/Dockerfile`, `entrypoint.sh`, `bashrc` |
| 1.24 | The image's `tmux.conf` loads `~/.tmux.conf.local` last | `docker/devenv/files/tmux.conf` |
| 1.26a | The image's `start-tmux.sh` becomes the stub that runs the branch's `docker/devenv/files/start-workspace.sh` when it has one, and the legacy start otherwise; the image gains the label `penpot.devenv.start-version` (section 5.4, "Who owns startup") | `docker/devenv/files/start-tmux.sh`, `docker/devenv/Dockerfile` |
| 1.9 | Documented one-off commands: remove the leftover render-wasm target directories, and the old download caches of each home volume once the shared volume is in use | `docs/` |
| 1.33 | clojure-lsp installed on the image's `PATH`, for editors and for Serena alike (problem 55) | `docker/devenv/Dockerfile` |
| 1.36 | Dropped (D39): `bashrc` was to put `pdv` on the `PATH` from `~/penpot/devenv/`, which no branch has; how `pdv` runs inside the container is open (section 8) | — |

**Migration and rollback.**

- Existing home volumes (`penpotdev_wsN_user_data`) keep their old
  caches, about 6 GB each, until the commands of 1.9 remove them. The
  first start downloads once into `penpotdev_cache`.
- The release builds of `manage.sh` (`build()`, `manage.sh:1252`) mount
  `PENPOT_USER_DATA_VOLUME`, which there is `defaults.env`'s
  `penpotdev_user_data`, not a workspace's `penpotdev_wsN_user_data`.
  They do not mount `penpotdev_cache` and keep working without it.
  The plan writes that down and tests one release build after the
  change.
- Going back: pull the previous image tag (`DEVENV_TAG`), and
  `docker volume rm penpotdev_cache` if wanted. The old home volumes
  still work, if their caches were not removed.

The nginx and `init.sh` changes of phase 3 (section 5.15) go in the next
image release.

#### `manage.sh`'s devenv commands

| # | Change |
|---|---|
| 3.9 | `manage.sh`'s devenv commands print the `pdv` command that replaces each, for one release, and are removed in the next; `manage.sh` keeps its release builds (D22) |

It follows the image release, so the commands it points to run on the
released image.

**Done when**

| What | How to check |
|---|---|
| One image carries every change | `docker inspect -f '{{index .Config.Labels "penpot.devenv.start-version"}}' penpotapp/devenv:latest` prints `1`; the release-1 prerequisites hold on it; 4G's checks pass on it with git 2.48 or later |
| Mixed versions are handled | the new image with this branch: a selection runs the branch's start script; the new image with an older branch: a plain start opens today's windows (phase 2's row, its second half) |
| The release builds still work | one release build after the image change, with its own home volume and no `penpotdev_cache` |
| `manage.sh` points to pdv | each devenv command of `manage.sh` prints its `pdv` command for one release, and is gone in the next; the release builds are unchanged |
| Rootless works (phases 2 and 3's rows, D40, D67) | on a rootless setup, the harness passes with `--cmd pdv` and `--cmd manage`; `pdv ws start --services frontend,backend` needs no manual step and the watchers start without `EACCES`, in ws0, in a copied wsN and in a worktree |

### Why this order

- **Spikes before each phase** because the plan leans on things nobody
  has run. Each group runs just before the phase it gates, so no answer
  goes stale and no spike is spent on a phase that is never started.
- **Phase 0 at once** because those fixes help today and depend on
  nothing; holding them behind the harness would only delay them.
- **The baseline before phase 2** because every claim of less memory or
  less time is checked against it, and the harness is what lets the
  start path change safely.
- **`pdv` with selective startup as the first release** because the
  selection is the change most people feel and it is already written
  in `ref/pdv`; building it in `manage.sh` first would be the work
  twice (D21). The first release also has to cover every devenv
  command, so nobody needs both tools.
- **`pdv svc` after the first release** because it builds on a start path
  that the harness has already checked.
- **Browser tests by agents first in phase 4** because they find bugs
  before review, and browse needs nothing from `pdv svc` (D25).
- **Cleanup last** (D62) because the image and the end of
  `manage.sh`'s devenv commands reach every contributor: one image pull
  and one change of habit, once the rest has settled.
- **Phase 4 by need** because each option answers a different
  complaint, and building one that nobody asks for costs more than it
  saves.
- **Nothing is written twice.** No phase builds in bash what a later
  one would replace: the selection is `pdv`'s from the start, and
  status, profiles and the config file wait for `pdv svc`.

### Working in parallel

**What sets the pace.** Two things do not shrink with more agents or
machines:

- **The chain.** The harness (1.14) → tracks P and A of phase 2 →
  `pdv svc`'s first slice (3.2). Each step needs the one before it.
- **Review.** Every pull request is reviewed and merged by a person. A
  rough rule: no more streams than the reviewer can take one pull
  request a day from. A review agent can do a first pass, and run the
  harness, before a pull request reaches the reviewer.

**Two or three streams at a time, split by the files they own.** A file
belongs to one stream for the length of a phase; a second stream that
needs it waits or asks its owner.

| Phase | Streams | What each owns |
|---|---|---|
| 0 | as many as review allows | each fix owns its files |
| 5 | one | the image files, then `manage.sh` (3.9) |
| 1 | three | the harness; the baseline and its measurements; rootless |
| 2 | P, A, B, C | as listed in phase 2 |
| 3 | one for 3.2, then up to three | `pdv svc` core and registry; the modes and nginx (3.4, 3.7); `pdv ws list`, the status window and the stamps (3.5, 3.6) |
| 4 | one per option picked | each option owns its files; 4A and 4B both touch `pdv`'s argument handling and do not run together |

**Machines**

| Role | What it does | Rule |
|---|---|---|
| Reference | the baseline before and after each change; spikes 0.1 to 0.3 and 0.5; the harness's recorded reference | Runs no agents. The same machine for every phase. If it is not the machine of section 3, spike 0.1 runs there first and the targets are reset from its numbers. |
| Rootless | the harness on rootless Docker for every pull request that touches start-up, mounts or files shared between host and container; spike 0.12 | From phase 5, against the released image; phases 2 and 3's rootless checks run there (D40, D67). |
| Agent machines | one stream each | About two agents with a running workspace per 31 GiB until the heap limits land. |
| macOS, if available | spike 0.11; later, the devenv on macOS | — |

The harness's offline mode needs no container, so it can also run in CI
on every pull request. Its live mode needs a privileged container and the
devenv image, and stays on the reference and rootless machines.

**Rules for an agent working on the devenv**

- **A script change comes with its variable** (D43). A change to a
  script in Penpot is selected by a variable; unset, the script does
  what it does on `develop`. pdv sets the value.
- **One slot per agent.** The live harness removes the container of the
  workspace it tests, and two agents in one slot overwrite each other.
- **Work inside the slot.** Container names are global
  (`penpot-devenv-wsN-main`), so an agent that starts ws0 from a
  checkout of its own replaces the developer's ws0 container. An agent
  works in its `wsN` directory and runs `pdv ws start --ws N` from there:
  the launcher runs that checkout's edited `pdv` (section 5.2), and the
  container mounts its edited scripts. It never passes `--ws 0`.
- **Its own image tag.** A stream that changes the image builds it with
  its own `DEVENV_TAG`.
- **Shared infra on a machine of its own.** A change to the infra compose
  project or to how its services start affects every workspace on the
  machine, so that stream does not share one.
- **No measuring on agent machines.** The numbers in a pull request come
  from the reference machine.
- **Branches on the shared remote** are where streams meet. Agents on
  different machines do not see each other's working trees.

## 8. Decisions and open questions

### Decided

| Question | Decision |
|---|---|
| Starting point | `ref/pdv` (section 5.16). Its workarounds become part of `pdv`, the container-side ones as pdv's own watch scripts (D53). Its parity harness moves into the repository in phase 1 and judges every phase after, for `pdv` and for `manage.sh`. |
| The CLI | A new command, `pdv`, in Python 3.11 with the standard library only, not a drop-in replacement for `manage.sh`: a shorter command set of its own, code in a repository of its own, with the devenv's script changes too (D53), a launcher on the `PATH` that finds the checkout from any directory (sections 5.2 and 5.17; D19, D20, D23, D39). Workspace commands under `pdv ws`, service commands under `pdv svc`, no top-level shortcuts; `pdv` alone prints the help; a mistyped name gets the closest match and nothing runs (D28). |
| `manage.sh` | Frozen. Its release builds stay; its devenv commands point to `pdv` for one release once `pdv` covers them, then go (item 3.9, D22). |
| Shape of the document | This document is the research and the design. Each phase gets its own execution plan when it is picked up; phase 2's is `new-devenv-release-1.md`. The MCP gateway, and remote control, the widget, scratch checkouts and the extras, are in documents of their own. |
| The first release | `pdv`, covering every devenv command of `manage.sh`, with selective startup: `--services`, the storybook build following the list, installs out of the watchers, rootless (checked in phase 5, D40, D67). Heap limits and warm caches ship beside it, each when its checks pass (D21). |
| Cache clears on start | Penpot's scripts keep clearing; pdv's watch scripts read `PENPOT_DEVENV_CLEAN_CACHE` (`always`, `auto`, `never`), and pdv sets `auto` (D47, D53). `ref/pdv`'s author proposes keeping the caches by default; spike 0.5 found the kept cache safe and a warm restart twice as fast (D46), so pdv sets `auto`; Penpot's scripts and `manage.sh` keep clearing (D47). The `auto` stamp is the dependencies only; the branch is not in it. `--clean` and `--no-clean` apply to the windows of the start they are given to; later starts in the session go back to its mode (D58). |
| Changes to Penpot's scripts | None: pdv carries them, in watch scripts it installs in `.devenv/bin/` and runs while the branch's watch recipe is develop's; a branch whose recipe differs runs its own. They read `PENPOT_DEVENV_*` variables whose default is develop's behaviour; pdv sets them. `ref/penpot` follows develop (D53, superseding D43). |
| Image release | One image with every phase's image changes, built and released at the end of the plan (D48), in phase 5, the cleanup, with item 3.9; phase 2 closed without it (D62). |
| `pdv` inside the container | A copy of pdv's code in the checkout's `.devenv/pdv/`, written at every install of pdv's scripts, and `/usr/local/bin/pdv` linked to it at `ws start`; no mount, no image change (D64). |
| Sessions | A browser profile per workspace that needs a session of its own, a deployed backend above all; `pdv svc status` says so. `wsN.localhost` is revisited with phase 4C, in the image release (D65). Phase 4C keeps the profiles: `pdv browser --ws N` gives each workspace its own, and a start on a database of its own says to use it (D78). |
| Backend mode and nginx | pdv rewrites the running container's `nginx.conf` for `backend:remote`; the choice between a branch template and an included file goes with the image release, in phase 5 (D66). |
| Extra mounts | Host directories beyond the checkout, the workdir and the opencode configuration: `--mount` and `[container] mounts`, applied when the container is created (item 4B.7, D63). |
| Selective start | pdv opens every start's windows from the host, with the code of `pdv svc start`; a plain start opens the image's four, the first in the session's first window (D52, D53). |
| Heap limits | One limit per service. The shadow-cljs JVMs get it from pdv's watch scripts, before `JAVA_OPTS`; the backend, and `scripts/ci` through `pdv ws exec`, in `JDK_JAVA_OPTIONS`, which neither `bashrc` nor `_env` replaces, so an option `_env` also sets wins (D53). Acceptance thresholds, agreed before the trial (D37): a cold start at most 15% slower, at least 0.5 GiB saved per limited JVM, no memory errors over the trial's work, and a default 50% above the smallest limit that passed. Defaults from spike 0.2: 1152m for the frontend's and the exporter's shadow-cljs JVMs (D41), and 2g for the backend from phase 3 (D67, superseding D41's none), set by pdv; `manage.sh` starts unlimited (D42, D53). The exporter's shadow-cljs JVM runs on Shenandoah, which gives its idle heap back; the frontend's stays on G1 (D44). |
| Services and modes | The service list says whether a service runs; its mode says how, written with it (`frontend:static`), with no mode key (D60, D76). There is no `off` mode: a service outside the list does not run (section 5.3). |
| Kinds of service | One: services keep running until stopped. Builds, installs and test runs are the repository's scripts, called directly. |
| Service selection | `--services` alone in the first release. Profiles, `--with` and `--without` come with the configuration file (phase 4B). |
| Profiles | Four: `full`, `frontend`, `backend`, `agent`. Everything else is a service list, a mode or a flag. A profile with no services gives a shell with nothing started (D26). `pdv profiles list` shows each one with its services and estimated memory (D28). |
| The `mcp` service and its flag | They go together: the service adds `enable-mcp`, and the flag adds the service, as today. |
| Serving another checkout | `pdv serve NAME` prepares and builds the checkout's frontend once, then runs pdv's copy of Penpot's `select-worktree`, which also finds a worktree in the checkout's `.worktrees/`, and waits for nginx's new workers; a checkout that does not build is not served. `--watcher` moves the workspace's frontend watch to it instead, and serving any other checkout moves it back. One checkout is served at a time (D24, D54, D57). |
| Who owns startup | pdv, for its starts; the image's `start-tmux.sh` stays `manage.sh`'s. The windows run pdv's watch scripts, or the branch's own when its recipe differs from develop's (D52, D53). |
| tmux | Stays as the process host, with a status window and a service menu. Not a hard requirement; process-compose is the alternative to revisit. Zellij, proposed with `ref/pdv`, is not taken now. |
| Status | Computed when asked, from tmux, ports, logs and the cgroup. No background process; no status file, only each compile's duration, recorded when a log is read. States `stopped`, `installing`, `starting`, `ready`, `failed`; a table for people, JSON for tools; exit 1 only when something failed or the workspace is down (sections 5.4, 5.5; D29). `pdv status` shows the machine at a glance, from any directory: the shared infra and every workspace, with its services by state (D70). |
| Branch changes | `pdv svc status` names the services whose dependency or environment files changed since they started. Nothing restarts by itself. |
| Penpot flags | One list for backend and frontend, from a `flags` key in every layer and in profiles, edited by hand. The devenv's backend flags stay in `_env` as the base. `config.js` is written from the list once a layer sets flags; until then a hand-written line is left alone, but for the word a service brings (`enable-mcp`), added to it (D58). The flag brings its service to any start with services, never to `--no-services` (D58). The configured list reaches the backend after `_env`'s base and before `_env.local`, through pdv's copy of `start-dev`, which keeps each flag's last word alone, since the backend reads the list into a set; a reload brings it to the page, never to the web worker, which keeps Penpot's defaults (spike 0.30, D76). No picker. |
| Host requirements | Python 3.11 for `pdv`, from phase 2; git 2.48 or later for worktrees (phase 4G, D55). Nothing else new. |
| The developer's file | `~/.config/pdv/config.toml`, outside every checkout; workdir mode and the opencode configuration are keys of it as well as flags (D23). Every table and key is known or an error; a service started from the host reads the file again (D76). |
| What starts by default | The same services as today, on every workspace. Fewer services through `--services`, later profiles. Memory and compile improvements apply to everyone. |
| Where agents run | Both host and container. `pdv svc` is first-class on both sides; logs live inside the repository mount. |
| Agents and new workspaces | `pdv agent` and `pdv ws start` take `--ws new`; the developer confirms the cost in their terminal. `--ws new` takes only a slot that was never used. |
| Shared files and locks | Written to a temporary name and renamed; locks are `flock` on dedicated files (section 5.2). |
| Shared infra | Started for a workspace with a local backend; stopped by the `pdv ws stop` that leaves no running workspace needing it. |
| Backend workers on ws1+ | Stay on: tasks are scoped by tenant. Only the stale documents are corrected (appendix A); Penpot has done that. |
| Port binding | All interfaces by default, as today; `bind` setting for loopback. |
| Agent browser | The developer's own browser through browse, for agents on the host and in the container; the optional `browser` service in the container for agents nobody watches. Agent-driven user tests of pull requests are the first option of phase 4 (section 5.13, D25). In the container the relay's port is the same inside and outside, and each paired workspace has a browser profile of its own (spike 0.33, D72). Every start publishes the relay's port; `pdv browser` installs browse in the home volume until the image has it, and sets up the profile and the pairing (D73). The `browser` service is the image's Chrome for Testing, headless, drawing in software, with its debugging port, `9223 + 10000·N`, forwarded to the published number by a small process in the container; the e2e report is served under `/playwright-report/` from the checkout's `.devenv/run/` and opened over the plain HTTP port (spikes 0.24–0.26, D74, D75). |
| pnpm store | Each checkout keeps its `.pnpm-store` and its mounts. pdv hard-links the source checkout's store files into a copy's store on the host and copies `index.db`; a store on a mount of its own would make pnpm copy `node_modules` (spike 0.22, D79). |
| Workspaces and git | Workspaces stay full clones. Each copy pdv makes is registered in the main repository as a git remote `wsN`, marked as pdv's, so its `wsN/…` commits come with a fetch; a linked slot's remotes are the developer's (D80). Worktrees for every workspace were considered and left out (section 5.11); a slot linked to a worktree keeps working. |
| Several checkouts in one container | Worktrees and workspaces together (D55, D57): any workspace holds a worktree per light task, in its checkout's `.worktrees/`, made by `pdv wt` with relative paths so git works on both sides, sharing the workspace's backend and database; a workspace for a task that needs its own running stack. `pdv serve` builds a checkout once and serves it; `--watcher` moves the one frontend watcher to it (item 3.10, phase 4G, D24, D54). |
| Stopping a service | `pdv svc stop` closes the service's window and also stops the services that need it; an install belongs to its module and outlives one of its services (D29). |
| Workspace copies | `.git` and the working files with uncommitted and untracked ones, never git-ignored files: a copy starts cold. `pdv ws start` returns once the session exists, `--wait` for readiness; it warns, and starts, when memory looks short (D30). |
| Databases | Shared by default, as today. `own` (empty, `penpot_wsN`) or a database named by the developer, each with its own bucket, as opt-in. The database and bucket are chosen by `PENPOT_DATABASE_URI` and `PENPOT_OBJECTS_STORAGE_S3_BUCKET` alone (spike 0.23, D77). pdv sets them in the workspace's session from `--db` or the `database` key, and sets nothing for `shared`. pdv's backend start creates a missing database, and a seed in the background over the nREPL writes `.devenv/agent.json` (D78). A copy of the current data (`db clone`) comes after `own`: dump, then bucket copy, then a check that every live storage row's object is in the copy (spike 0.23). Nothing is dropped without `db reset` or `db drop`; unused databases are listed. |
| Seeding | The default seed, an owner and an agent with a token, over the backend's nREPL, from `ref/pdv`'s `seed.clj`; the credentials in `.devenv/agent.json`. `db verify` opens every file with the branch's code. Seed sets from a repository of `.penpot` files are deferred: a changed set warns, and `force_db_reset` in the set asks for the rebuild. |
| Admin console | Off in the devenv backend by default, as in the frontend; `enable-admin-console` turns it on (item 1.27, landed in Penpot). |
| Warm test JVM | Penpot's `backend/scripts/test-repl` (pull request #12808) is the base of the `testjvm` service. `ref/pdv`'s kaocha selection, exit statuses, restart check and idle exit go into it (item 4A.2, D14). |
| Backend test isolation | Full-suite and cold backend runs go through Penpot's `scripts/run-isolated`, with a private PostgreSQL and Valkey; focused runs share the workspace's test database in `testjvm`, under its lock (section 5.7, D15). |
| `jobs` and `report` | Commands of phase 4A, from `ref/pdv`'s `jobs` and `bug-report` (items 4A.5 and 4A.6, D16). |
| Backend collector | Shenandoah as `_env` selects today. Spike 0.31 did not reproduce the keyword loss; item 1.30 dropped (D34). `ref/pdv` may keep its G1 override. |
| Editor access | The backend's nREPL published on loopback with cider-nrepl, and clojure-lsp in the image; `ref/pdv`'s clojure-lsp path translator stays `ref/pdv`'s (items 1.32 and 1.33, D18). |
| Agent profile | Agents mostly edit code, so `agent` has a live frontend. A static frontend is one flag away for tasks that do not touch it. |
| Optional services | The plugins runtime, the renderer and the media processor get their own services, off by default. |
| MCP gateway | A separate proposal (`new-devenv-gateway.md`), picked up only if `pdv agent --ws new` proves not to be enough; if built, in `mcp/` on the TypeScript SDK. |
| Deferred | Scratch checkouts, branch-change automation, the status widget, remote control, the extras and seed sets (`new-devenv-later.md`). |
| Deployed backend | Any workspace that needs neither an up-to-date backend nor its own database may use one, with `backend:remote` and an address set by the developer. |
| Claude skills link | Not committed. Each developer keeps their own `.claude` layout; item 1.23 dropped (D33). |
| Agents' guidance on pdv | A skill that ships inside pdv, handed to each client by `pdv agent`, and the same text from `pdv help agents`; nothing written into Penpot's tracked agent files or the developer's own configuration (item 4A.4, D68). |

### Open

- **The devenv's base flags and the frontend.** The words in `_env`
  reach the backend only, as today. So the two sides disagree on
  `subscriptions` and `login-with-ldap` until someone sets them.
  Sending the base to the frontend too would make them agree, and
  would change what someone who configures nothing sees. The admin
  console and demo users already agree: the frontend turns them off
  and on from `PENPOT_DEVENV`, and `_env` lists the same words
  (item 1.27; `38462b3a53`).

## 9. Not verified: the spikes

This plan rests on things read in code or documentation and never run.
This section is the one list of them. Each is a spike: a cheap check by
hand that produces a written answer and no shipped code.

The spikes are grouped by the phase they gate. Each group runs just
before its phase, and a phase 0 fix runs its own spike when it is picked
up: an answer is fresh when it is used, and a phase that is never
started costs no spikes.

`ref/pdv` (section 5.16) answers part of this already. Spike 0.13 comes
before the others of phase 1, because everything taken from `ref/pdv` rests
on it, and 0.2, 0.5 and 0.12 start from `ref/pdv` and not from nothing.

**A spike is done when**

- it has a written answer here, with what was run and what was seen;
- a "no" has changed the design section it touches, and the decision
  table if it overturns a decision;
- the numbers in the "done when" table of the phase it gates are the
  measured ones.

**With the phase 0 fixes**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.6 | Does restricting the source paths bring Serena back in ws1? What does a normal indexing run peak at? | set the paths in `.serena/project.yml`, then in `.lsp/config.edn`; start Serena in ws1 with its three extra checkouts; sample clojure-lsp | move or remove the checkouts, and reconsider scratch checkouts (`new-devenv-later.md`) |
| 0.7 | Does clojure-lsp accept a memory limit, and can Serena pass it? | start the binary by hand with a maximum heap; then through Serena's settings or a wrapper script | the container's memory limit is the only ceiling for it |
| 0.9 | Are the leftover `render-wasm/target` directories unused? What is in `backend/assets`? | move them aside, build and run; look at what writes to `backend/assets` | they stay, and the disk figures change |
| 0.10 | Why were the cache clears added? | ask the authors of `bebc189061` and `23b268b414` | — |
| 0.27 | Can an exclude in `.clj-kondo/config.edn` stop clojure-lsp from reporting `sv/defmethod` handlers as unused? | read what `hooks.export/service-defmethod` expands to; under the `:clojure-lsp/unused-public-var` linter, try `:exclude-when-defined-by` for `app.util.services/defmethod`, then `:exclude-regex` for the handler namespaces; restart clojure-lsp and look at a handler | the linter is turned off in a committed `.lsp/config.edn` (item 1.22) |
| 0.28 | Can `penpot` be the container's default user? | run the container as `penpot` and let the entrypoint do its root steps through `sudo`, which the image already allows; start a workspace, then `docker exec` with no `-u` | the two layers of section 5.7 stay the only answer |
| 0.31 | Does Shenandoah lose keyword identity in the backend under heap pressure, and does G1 not? | start the backend with `-Xmx768m`, import a large file or run a loop that builds maps with run-time keywords until the heap is under pressure; then `(identical? :family-id (keyword "family-id"))` and a lookup on such a map. Repeat with `-XX:-UseShenandoahGC -XX:+UseG1GC` | `_env` keeps Shenandoah; the backend's heap limit is chosen with this in mind, and `ref/pdv` keeps its override |

**Before the image release**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.8 | Can several workspaces share one Maven, cargo and pnpm cache at the same moment? | two workspaces on one cache volume, both installing and building from empty at once | share only the caches that pass |

**Before phase 2** (phase 1 runs these)

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.13 | Does `ref/pdv` give the same workspace as `manage.sh` on rootful Docker too? | on this machine, from a pinned `ref/pdv` revision: `test/parity.sh`, then `test/parity.sh --live --fast --ws N` on a workspace nobody is using (the live mode removes that workspace's container) | each difference is fixed in `ref/pdv`, or written down as intended, before anything is taken from it |
| 0.1 | Are the measurements repeatable? | run the sampler of appendix B on three cold starts of a full workspace, without stray checkouts; time until the editor opens a file | the targets in the "done when" tables are reset from the new numbers |
| 0.2 | Which heap limits hold, and what do they cost? | agree first how much slower a cold start may get. Then start with `ref/pdv`'s `-Xmx768m` for every JVM, then with the proposed limits: cold compile of all three builds, time until the editor opens a file, a real export (the baseline had none), the unit tests, the backend tests, an import of a large file from the Penpot hub (`ref/pdv` needs 2 GiB for some); peak memory of each; raise until none fails, then add headroom | the limit is whatever passes; the memory targets follow |
| 0.3 | Do the shadow-cljs JVMs give memory back? | try the periodic collection of G1, then ZGC and Shenandoah; read the committed heap ten minutes after the compile | keep the heap limit alone |
| 0.5 | How fast is a warm start? | start with `ref/pdv`, which keeps the caches: restart with nothing changed and time it; then pull a large update, and switch between distant branches with the same dependencies, and look for stale output each time; ask `ref/pdv`'s author when a kept cache has gone wrong | `auto` stays opt-in with a warning, or the stamp covers more |
| 0.12 | Is `ref/pdv`'s write-access grant all that rootless Docker needs? | on the colleague's rootless setup: the live harness in ws0, in a copied wsN and in a worktree; note every failure | rootless stays unsupported and the document says so |
| 0.11 | Does `pdv`'s Python run on every setup the team uses? | a small script that finds the checkout, reads a TOML file with `tomllib` and talks bencode to a shadow-cljs server, with the standard library only, on the Linux distributions in use, macOS and WSL, from the host and from the container; note which need Python 3.11 installed | the launcher's message names the install for each setup that lacks it; a setup with no way to get 3.11 is written down |

**Answers**

- **0.1: yes, repeatable.** Three cold starts of ws2 on `develop` at
  `2b9ec9ec35`, image of 2026-12-06, `./manage.sh run-devenv --ws 2
  --agentic`, on the machine of section 3, sampled by
  `scripts/devenv-baseline` (item 1.1). Results and method are in
  `measurements/2026-12-14/`. The editor has a file open at 180–189 s.
  Peak memory is 18.1–18.3 GiB, steady (270–510 s) 14.7–15.0 GiB, at rest
  (600–900 s) 13.6–13.9 GiB. The container uses 8.9 cores over the first
  180 s and 0.2 at rest. The machine is still the reference, so the targets
  stand. They are measured from this baseline, which has a working Serena
  (3.3 GiB steady). Without Serena the steady figure is 11.6 GiB, against
  section 3.1's 11.1 GiB.
- **0.6: yes on paths; normal peak about 4.4 GiB.** A normal indexing
  run peaks at about 4.4 GiB (3.9–4.7 GiB) for every language server
  together, in a workspace with no stray checkouts. Serena's Clojure
  project-descriptor walk (Serena 2.1.0) does not honour `.gitignore`
  and does not prune via `ignored_paths`—only a fixed set of directory
  names (`node_modules`, `target`, …). A `deps.edn` under `tmp/wt-…`
  is therefore picked up and synthesised into `source-paths`. Setting
  `ls_specific_settings.clojure.source_paths` in `.serena/project.yml`
  skips that walk; `ignored_paths` for `tmp/**` and `external/**` still
  helps Serena's own file tools. Item 1.12 does both (Penpot pull
  request #13776). A full re-run of Serena against ws1's three live
  checkouts was not repeated; the scan behaviour is enough to show why
  those checkouts broke indexing and how the explicit list prevents it.
- **0.7: no hard heap limit on the native binary.** clojure-lsp as
  shipped for Serena is a GraalVM native image; its troubleshooting
  docs say there is no hard memory ceiling to set at start, and Serena
  exposes no heap setting for Clojure beyond `ls_path` /
  `ls_extra_args`. A wrapper onto the JVM build with `-J-Xmx` was left
  out: path restriction (0.6 / item 1.12) is the fix, and a container
  memory limit stays the only hard ceiling.
- **0.27: `:exclude-when-defined-by` for the macro does not work; fix
  the hook and exclude `sm$`.** In the devenv image (`clj-kondo
  v2026.10.20`), analysis of
  `backend/src/app/rpc/management/nitrate.clj` showed the old
  `hooks.export/service-defmethod` rewrite as `(declare <gensym>)` plus
  a fake `defmethod`, so `:defined-by` was `clojure.core/declare` (42
  public vars such as `authenticate343`), not
  `app.util.services/defmethod`. After rewriting the hook to match the
  real macro (`def sm$name …`), analysis reports `sm$authenticate` etc.
  with `:defined-by clojure.core/def`. Item 1.22 therefore keeps the
  hook aligned with the macro and adds
  `:clojure-lsp/unused-public-var {:exclude-regex ["sm\\$.*"]}` in
  `.clj-kondo/config.edn`; no `.lsp/config.edn` and no turning the
  linter off.
- **0.31: no, not on Zulu 27.28.** On the devenv image's JDK
  (`Zulu27.28+101-CA`, OpenJDK 27+35, 2026-09-15), with `_env`'s
  flags (`-XX:+UseShenandoahGC`, `-XX:ShenandoahGCMode=generational`,
  `-XX:+UseCompactObjectHeaders`) and `-Xmx768m`, keyword identity
  held: `(identical? :family-id (keyword "family-id"))` stayed true
  and `(:family-id row)` on a small `PersistentArrayMap` with
  run-time keys kept working. Attempts included a minimal Clojure-only
  concurrent churn, aggressive and SoftMax-pressure runs, identityHashCode
  stability under relocation, and twenty-five near-OOM fill/drop cycles
  inside the live backend over nREPL. A hard OOM left the JVM unhealthy
  but did not show a lasting keyword split before restart. Item 1.30 is
  therefore dropped and `_env` keeps Shenandoah (D34). Plausible that
  OpenJDK's 2025–2026 Shenandoah + Compact Object Headers fixes removed
  the failure `ref/pdv`'s author saw, or that a rarer workload is still
  needed; neither justifies changing every developer's collector without
  a repro. `ref/pdv` may keep its G1 override.

- **The lean start** (`measurements/2026-12-14/lean/`, three runs):
  frontend and backend through `ref/pdv`, uncapped, with the full wasm
  rebuild. The editor has the file open at 135 s (134–136 s; 184 s for
  the full start). Peak memory is 8.8 GiB (8.1–9.5 GiB; 18.2 GiB), at
  rest 8.3 GiB (7.7–9.1 GiB; 13.8 GiB), and the container uses 4.8 cores
  over the first 180 s (8.9). The spread in memory is the backend's heap
  on G1, from `ref/pdv`'s override (section 5.9).
- **0.13: yes, `ref/pdv` gives the same workspace on rootful Docker.**
  `ref/pdv` at `e58008e`, ws2 on `develop` at `2b9ec9ec35`, on the
  reference machine. Offline, `test/parity.sh` passes 46 of 46 checks.
  Live with `--fast`, agentic, 8 of 9: container state, ports, mounts and
  windows match `./manage.sh run-devenv`, and so do the recreate, the
  repairs, the heap cap, the killed-instance status and the stop of a
  stopped container. Two findings, both in the harness, not in what it
  tests:
  - It finds the checkout from `--repo` but does not pass it on to its own
    `pdv` calls; run outside a Penpot checkout, 16 offline checks fail
    with "no Penpot checkout found". Setting `PENPOT_REPO` as well is the
    workaround.
  - The status check of a cleanly stopped instance expects `docker stop`
    to end the container with 143. Here the container does not exit on
    its stop signal (SIGINT) within `docker stop`'s 10 seconds and is
    killed (137), also right after a plain `./manage.sh run-devenv`, so
    the check fails on this machine whatever `ref/pdv` does.
  The live run also left a `pdvwt_ws2` database in the shared Postgres,
  `ref/pdv`'s per-worktree database. Both findings go to `ref/pdv`'s
  maintainer; nothing is taken from it that depends on them.
- **0.12: yes, the grant is all rootless Docker needs, replicated on the
  reference machine.** A rootless daemon (Docker 29.10.1, rootlesskit
  3.4.0, slirp4netns, overlayfs, cgroup v2 with cpu, memory and pids
  delegated) ran beside the rootful one, with the rootful infra stopped,
  since both publish the same ports. `ref/pdv` at `e58008e`, live with
  `--fast`, agentic, 8 of 9 in each tree: a copied ws2 and a git worktree
  of it in slot ws3. Container state, ports, mounts and windows match
  `./manage.sh run-devenv`, and so do the recreate, the repairs, the heap
  cap, the killed-instance status and the stop of a stopped container.
  The one failure is 0.13's clean-stop status (137), the same as on
  rootful. With the grant in place, `scripts/devenv-parity check` passes
  for `--cmd manage` and `--cmd pdv`, plain and agentic. ws0 was not run,
  to leave the main checkout's ACLs alone. Findings:
  - Without the grant, the container's `penpot` (host uid 100999) cannot
    write the tree, and `frontend watch` and `frontend storybook` fail
    with `EACCES` within a minute: problem 32, seen on a pdv start of
    ws1. The grant, `user:100999:rwx` with its default, fixes it; item
    1.17 (task P4) moves it into pdv.
  - `manage.sh` drops `DOCKER_HOST` from its compose calls (`env -i`).
    With a rootless daemon chosen that way, `ref/pdv` brought the infra
    up on the rootful daemon and failed with "No such container"; the
    runs above reached the rootless daemon through a `docker` wrapper on
    `PATH`. A docker context does not have the problem. pdv passes the
    daemon's variables to compose (D36), and passes the check with
    `DOCKER_HOST` alone.
  - In the worktree, git inside the container fails: its `.git` names a
    host path the container does not have. Not specific to rootless;
    section 5.11 already leaves it as it is.
  The colleague's own setup can still confirm it on another distribution
  and Docker version.
- **0.15: yes.** `pdv ws start --services frontend,backend:remote
  --backend-uri https://…` rewrites the container's `/etc/nginx/nginx.conf`:
  every `proxy_pass` to `127.0.0.1:6060` or `:6061` becomes the remote
  origin, with `Host`, `proxy_ssl_server_name` and `proxy_ssl_name` set;
  `nginx -t`, install, `nginx -s reload` (same discipline as
  `select-worktree`). No backend tmux window; shared infra is not
  started. Live against `hourly.penpot.dev` (2026-12-15): frontend
  against the remote backend works. Cookie scope across workspaces was
  settled by a browser profile per workspace (D65); the included-file
  form of the rewrite is an image change and moved to phase 5 (D66);
  switching remote↔local without `--recreate` is later
  (`new-devenv-later.md`).
- **0.4: yes** (2026-12-18, D66). The `:storybook` build starts and
  stops inside the frontend's running shadow-cljs server: storybook's
  window adds it through the server's nREPL port (3447) with pdv's
  `nrepl-eval` and `shadow.cljs.devtools.api/watch`, and `pdv svc stop
  storybook` takes it out with `stop-worker`. The system suite's
  `phase3` step checks it on every run: after `pdv svc ensure
  storybook`, `active-builds` lists `:storybook`; after `svc stop` it
  does not; ensured again it is back, and the number of Java processes
  is the same throughout. The frontend's tests' `:test` build joins the
  same way.
- **0.14: yes** (2026-12-18, D60). A frontend compiled once works with
  no watcher: pdv's `frontend-build` builds the renderer when its output
  is missing, the assets, `shadow-cljs compile main worker` and the
  libraries, then leaves no frontend process, and nginx serves the
  build. Measured on ws5 with the backend: the container at 4.1 GiB,
  against 6.5 GiB with the watch; the build 41 s with a warm cache. The
  system suite's `static` step checks that no shadow-cljs JVM runs and
  that nginx answers 200 for the build's `main.js`; the application
  loading in the browser was checked live the same day (phase 3, "The
  modes do what they say"). Opening a file in the static mode was not
  recorded on its own.
- **0.16: yes, after a reload** (2026-12-21, on ws5 with `--services
  frontend,plugins`, on `develop` at `f308e8b4db`). The frontend's
  `package.json` links `@penpot/plugins-runtime` to
  `plugins/libs/plugins-runtime`, whose `module` is `dist/index.js`;
  shadow-cljs takes it as a shim of a global, and the global comes from
  `libs.js`, which esbuild bundles from `target/index.js`. The frontend's
  watch runs `watch:app:libs`, esbuild in watch mode, which watches the
  linked `dist/index.js` too. A marker string put in the runtime's
  `src/index.ts` five times, with the `plugins` service running, was in
  `dist/index.js` and then in `libs.js` 1.8 to 2.7 s later each time, and
  nginx served it (`cache-control: no-store`). Nothing was started by
  hand and no frontend restart was needed. `libs.js` is not hot-reloaded,
  so the application sees the change at the next page reload; the
  browser itself was not opened.
  Two side effects of vite rewriting `dist/`: three of the five rebuilds
  first logged esbuild's `Could not resolve "@penpot/plugins-runtime"`
  in the frontend's window, followed within the same second by a clean
  build; and `libs.js` was missing for under a second during one
  rebuild. A reload in that moment fails once; the next one works.
- **0.2, the thresholds: agreed** (2026-12-14, D37). Taken from the
  baseline of 0.1, whose spread is 5% in time and 1–2% in memory, so each
  threshold is outside the noise. Every number is the mean of three cold
  starts on the reference machine, with the measurements of
  `scripts/devenv-baseline`.

  | Measure | Baseline | A set of limits passes when |
  |---|---|---|
  | Editor has the file open, cold start | 184 s | at most 15% slower: 212 s |
  | Backend answers RPC; `:main`, `:worker` and `:storybook` built | 69 s; 166 s | each at most 15% slower: 79 s; 191 s |
  | RSS of the limited JVM, peak or at rest (600–900 s) | frontend 3.3 GiB, exporter 2.3 GiB, backend 2.3 GiB steady and 3.1 GiB peak | at least 0.5 GiB lower; a limit that saves less is left out |
  | The limit applies | 7.76 GiB, a quarter of the host | `jcmd <pid> VM.flags` shows the configured `MaxHeapSize` |
  | Failures | none | no `OutOfMemoryError` and no `GC overhead limit exceeded` in any log, over the cold compile of all three builds, a real export, the frontend, backend and common tests, and an import of a large file from the Penpot hub |

  The default is then at least 50% above the smallest limit that passed
  all of that work, which is the headroom section 5.9 asks for: a
  backend that passes at 800m ships with 1.2g. The trial itself, the
  limits it tries and the numbers they give, is phase 2's track B.
- **0.2, the trial: answered** (2026-12-16, D41;
  `measurements/2026-12-15/heap-trial/`). Three cold starts each of no
  limits and of three sets: 768m everywhere; backend 1g, frontend 2g,
  exporter 1536m; backend 1536m, frontend 3g, exporter 2g. After each
  set's first start, an export of 10 boards, an import of a 214 MB hub
  file and the frontend, common and backend tests.

  | Measure | No limits | 768m everywhere |
  |---|---|---|
  | Editor has the file open; backend answers; builds done | 180 s; 63 s; 163 s | 189 s; 65 s; 172 s |
  | Frontend shadow-cljs RSS at rest | 3934 MiB | 1354 MiB |
  | Exporter shadow-cljs RSS at rest | 2857 MiB | 1174 MiB |
  | Backend RSS at rest; peak | 1374 MiB; 3290 MiB | 1156 MiB; 1437 MiB |
  | Export; tests | pass; pass | pass; pass |
  | Import | pass, 74 s | backend `OutOfMemoryError` |

  Every set met the time thresholds. Both shadow-cljs JVMs passed at
  768m, the lowest limit tried, so pdv gives them 1152m (D42). The backend
  failed the import at 768m, 1g and 1536m, and saved at most 253 MiB at
  rest under any limit, so it has no default.

- **0.3, the collectors: answered** (2026-12-16, D44;
  `measurements/2026-12-16/gc-spike/`). One cold start per collector on
  both shadow-cljs JVMs, with pdv's 1152m limits; the heap read about 12
  minutes after the compile.

  | Collector | Exporter: committed / used; RSS at rest | Frontend: committed / used; RSS at rest | Frontend builds done |
  |---|---|---|---|
  | G1 | 799 / 342 MiB; 1325 MiB | 1140 / 889 MiB; 1779 MiB | 171 s |
  | G1, periodic collection every 60 s | 808 / 170 MiB; 1322 MiB | 1124 / 1025 MiB; 1748 MiB | 181 s |
  | ZGC, uncommit after 60 s | 244 / 228 MiB; 882 MiB | 1064 / 966 MiB; 1880 MiB | 207 s |
  | Shenandoah, uncommit after 60 s | 155 / 153 MiB; 634 MiB | 982 / 961 MiB; 1617 MiB | 213 s |

  G1's periodic collection does not uncommit. ZGC and Shenandoah do,
  and slow the frontend's compile past D37's 15%. The exporter's JVM,
  idle after its compile, goes on Shenandoah; the frontend's, whose
  heap stays live, stays on G1.

- **0.8, the shared cache: answered** (2026-12-16, D45;
  `measurements/2026-12-16/cache-spike/`). Two containers on one cache
  volume, installing and building from empty at once, then checked
  offline. Passed: Playwright, the pnpm and npm caches, emscripten (its
  lock makes one wait), and the whole cargo home. Maven and gitlibs never
  damaged the cache, but 3 of 48 resolutions failed on a first download,
  so the start resolves again. Cargo with only `registry/` and `git/`
  shared, and rustup, collide every time: the cargo home goes in whole,
  rustup stays in the image.
- **0.5, the warm start: answered** (2026-12-16, D46;
  `measurements/2026-12-16/warm-spike/`). Ten starts of ws2, caches
  cleared or kept.

  | Start | Frontend files compiled | Editor open |
  |---|---|---|
  | cold | 1273 of 1293 | 157–180 s |
  | kept, nothing changed | 5 | 74 s |
  | kept, switch between branches with the same dependencies | about 740 | 121–134 s |
  | kept, pull across a shadow-cljs update | 1273 (shadow-cljs clears itself) | 158 s |

  Each kept start's output, compared with a cold build of its commit
  with gensym numbers, hashes and generated UUIDs replaced, had the same
  tokens in every file but one, which writes a number as `(20)` instead
  of `20`. No stale output.
- **0.32: a watcher is needed for frontend work; a build is enough for
  review** (2026-12-16; `measurements/2026-12-16/worktree-spike/`). Two
  worktrees in workdir mode, the renderer's output copied in:

  | In a worktree | Time | Peak RSS |
  |---|---|---|
  | first build, empty cache | 9 s assets + 57 s compile | 3.4 GiB |
  | first build, a sibling's `.shadow-cljs` copied in | 33 s | 3.3 GiB |
  | (a) a `.cljs` and a `.scss` change, built from the checkout | 4 s + 28 s | 3.3 GiB |
  | (a) the same compile with nothing changed | 27 s | 3.3 GiB |
  | (b) watcher started on demand, to ready | 32 s | 3.6 GiB |
  | (b) then each `.cljs` or `.scss` change | about 1 s | 3.6 GiB |

  (a) costs about 30 s whatever changes: the JVM start and loading
  `:main`'s cache dominate. A worktree selected for review gets one build;
  frontend work in it needs a watcher, at the same memory as ws0's.
  A worktree's first build starts warm from a sibling's cache. Penpot's
  `pnpm-workspace.yaml` gives every checkout its own 1 GB store; one store
  under the workdir hard-links into every worktree (689 MB for two, against
  about 2 GB), which answers 0.22 for worktrees. Serving was not checked:
  this image has no `select-worktree`.
- **0.34: yes, with git 2.48 on both sides and one mount**
  (2026-12-16; same folder). A worktree made with `--relative-paths` on
  the host works in a container with git 2.52, commits included, and one
  made in the container works on the host. The image's git 2.47.3 refuses
  the whole repository once one relative worktree exists
  (`unknown repository extension found: relativeworktrees`). From
  `~/penpot`, workdir mode's second mount of the checkout, relative
  worktrees show as `prunable` and `git worktree prune` would remove
  them; with `~/penpot` a symbolic link to `~/workdir/penpot`, none is.
  Absolute worktrees made in the container stay broken on the host.
- **0.33: yes, with the relay's port the same on both sides and a
  browser profile per workspace** (2026-12-21, D72;
  `measurements/2026-12-21/browse-spike/`). browse 0.5.1 in ws5, its
  relay on every interface of the container, published on loopback by
  hand with `socat`, driven by browse's CLI, which calls the tools an
  agent's `browse mcp` calls. It opened ws5's Penpot in the developer's
  Chrome, made a draft, drew rectangles on the wasm renderer's WebGL
  canvas and took screenshots that show them; after a logout it handed
  the login tab over and went on once the person clicked Continue, and
  the edits were saved. Three findings:
  - The port is part of the pairing proof: a relay on 19988 published as
    20005 is refused with "wrong pairing code". The relay is pinned with
    `OPENCODE_BROWSER_PORT` to the host port it is published on.
  - The extension holds one relay: pairing a profile with a second relay
    disconnects the first, and its agent loses its tabs. Two relays
    paired with two profiles of one Chrome worked at the same moment, in
    one file.
  - A profile that never opened the workspace does not trust its
    certificate: `ERR_CERT_AUTHORITY_INVALID`, and browse cannot act on
    Chrome's warning page. A tab opened first with `tabs new` stays on
    it, and a hand-off lets the person proceed. A drag with browse's
    default 10 steps reaches Penpot as a click; 40 steps draws the
    shape.

  No agent ran: the MCP entry in an agent's configuration and the
  compose publish wait for item 4E.1.
- **0.24: yes, in software, with shared memory moved to `/tmp`**
  (2026-12-21, D74; `measurements/2026-12-21/browser-service-spikes/`). The image's
  Chrome for Testing 151, `--headless=new`, opened ws5's Penpot, and
  a rectangle drawn with the `r` tool showed on the wasm canvas.
  WebGL2 runs on SwiftShader through ANGLE with no GPU flag and no
  virtual display. Three conditions:
  - `--disable-dev-shm-usage`: with the container's 64 MiB `/dev/shm`
    every request of the first page failed
    (`net::ERR_INSUFFICIENT_RESOURCES`).
  - Penpot opened at its public URI, which Caddy must also serve inside
    the container: from `https://localhost:3449` the application's
    websockets go to the public port and fail.
  - The certificate's key flag, `--ignore-certificate-errors-spki-list`,
    which works headless too.

  Memory, the proportional set size of all its processes: 0.5 GiB
  started, 2.1 GiB with one file open, back to 0.5 GiB some time after
  the tab closes. The workspace was ready 8.5 s after the file was made.
- **0.25: yes, through a forwarder in the container** (2026-12-21, D74).
  Chrome 151 ignores `--remote-debugging-address` and listens on the
  container's loopback, which a published port cannot reach. A plain TCP
  forwarder from `0.0.0.0:59222` to `127.0.0.1:9222` (15 lines of
  Python) was enough: Chrome accepts a `Host` of `localhost` or an IP
  with any port and builds its WebSocket links from it, so no header is
  rewritten when the published port has the same number on both sides.
  From the host, with only that port, a client opened a tab, received a
  screencast (224 frames in 12 s) and clicked in the page; in the
  developer's Chrome, `chrome://inspect` listed the tab, showed it live
  and passed a click to it. A headless Chrome started with no size gives
  its pages 780×437, too small for Penpot's dialogs: the service sets a
  window size. The image's nginx cannot do the forward: its `stream`
  module is not installed.
- **0.26: yes, over HTTP for any browser** (2026-12-21, D74). A real
  visual test of the `default` project, made to fail, with the HTML
  reporter; its folder served by one `location ... alias` line in the
  workspace's nginx. Under `/playwright-report/` the report shows the
  expected, actual and diff images with the slider, the video plays, and
  the trace viewer's service worker registers with that sub-path as its
  scope and replays the test. In a Chrome that does not trust the
  certificate the service worker is refused over HTTPS ("An SSL
  certificate error occurred"), and the trace viewer stays empty; over
  the published plain HTTP port (`http://localhost:53450` for ws5) it
  works. Side finding: the test passed with a different text's snapshot
  as its expected image: `maxDiffPixelRatio: 0.001` of a 1920×1080
  canvas is more than the text's area.
- **0.30: yes for the page; the worker never reads the file**
  (2026-12-22, D76; `measurements/2026-12-22/spike-0.30/`). On ws5,
  through the `browser` service: with two words turned off in
  `config.js`, a reload of the open tab gave the page the new flags,
  and the dashboard lost its templates section. The image's nginx
  serves `config.js` with `Cache-Control: no-store`, so nothing else is
  needed; a tab not reloaded keeps its flags. The web worker imports
  only `render.js`, and the page sends it no flags, so its
  `app.config/flags` is Penpot's defaults whatever the file says
  (`enable-mcp` was missing there before any change). Three flags are
  read in the worker's code: `google-fonts-provider`, `render-wasm-dpr`
  and `render-wasm-info`. The production image is the same; the fix
  would be Penpot's.
- **0.23: yes for a database of its own and for a proven copy; no
  lockout, older code rewrites the file instead** (2026-12-22, D77;
  `measurements/2026-12-22/spike-0.23/`). On ws5, `PENPOT_DATABASE_URI`
  and `PENPOT_OBJECTS_STORAGE_S3_BUCKET` set in `_env.local` were all it
  took: the backend applied its 181 migrations to an empty `penpot_ws5`,
  left a `devenv_meta` table alone, and `setup_s3_bucket` made the
  bucket. A seed cut down from `ref/pdv`'s, over the backend's nREPL,
  made an owner, a team and an agent user whose token works from the
  host and from the container; a second run changed nothing but the
  token. A file set to version 68 opened from develop with no error and
  was stored again at 67: `get-file` migrates, and saves, before
  `check-version!` runs. A file with an unknown named migration opened
  too, and kept the name. `db verify`'s read-only open left version 68
  in place, and a file broken on purpose failed on two runs in a row
  with its schema path. The copy: `pg_dump` into a new database while
  the storage clean-up ran on the source, then `aws s3 sync`, then the
  check of every live storage row's object; it passed, and failed with
  exit 3 when an object was removed between the dump and the bucket
  copy. The backend ran on the copy and served the image byte for byte;
  a migration made to fail stopped it, and the migration transaction left
  the copy as it was. The source came back unchanged. At today's shared
  size (31 MB of dump) `pg_dump` takes 0.4 s.
- **0.22: yes, with the store linked on the host, not mounted**
  (2026-12-23, D79; `measurements/2026-12-23/spike-0.22/`). With the
  shared store on a mount of its own, pnpm copied `node_modules`
  (585 MB for the frontend alone): hard links do not cross mount points,
  even two bind mounts of one file system. One mount above the store and
  the checkouts linked, at 52 MB, but would show every workspace to
  every container. A store made on the host by linking another store's
  `v11/files/` took 0.4 s, and the container's install linked from it
  with nothing downloaded, at the same 52 MB. `index.db` must be copied,
  not linked: installs rewrite it, and a package added in the copy then
  stayed out of the source store. ws1, ws2, ws3 and ws5's stores repeat
  about 4.3 GiB of the main checkout's.

**Before phase 3**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.4 | Can the `:storybook` build start and stop inside the running shadow-cljs server? | from the frontend nREPL, call the watch and stop functions for `:storybook` while `:main` compiles and after | storybook keeps a compiler of its own, started only with the storybook service |
| 0.14 | Does a frontend compiled once work with no watcher behind it? | from an empty `resources/public`: `build:wasm`, `build:app:assets`, `build:app:libs` and `shadow-cljs compile main worker`; stop every frontend process, load the application through nginx, open a file | `static` runs the watcher with a small heap and no storybook build |
| 0.15 | Does a local frontend work against a deployed backend? | edit a copy of the nginx file by hand to forward to `hourly.penpot.dev`, reload with `sudo nginx -s reload`; log in with a password, open and edit a file, watch the websocket, upload an image and see it through `@handle_redirect`; check which cookies reach the upstream. Then the same forward from an included file replaced the way `select-worktree` replaces its own, with the `Host` header and TLS server name set inside it (section 8, Open). **Answered:** yes — `pdv ws start --services frontend,backend:remote --backend-uri URL` (pdv-next #10); live against hourly 2026-12-15. Cookie isolation settled by a browser profile per workspace (D65); the included-file rewrite moved to phase 5 (D66). | the mode is dropped |
| 0.16 | Does a runtime rebuilt by the plugins watcher reach the running application? | start the watcher, change the runtime, look for the change in the browser | the `plugins` service also triggers the frontend's library build |
| 0.32 | How quickly can a served checkout's frontend follow a change with no watcher running? | in workdir mode, two worktrees with kept caches: change one ClojureScript file and one SCSS file, then time until `pdv serve`'s checkout shows it, (a) with `shadow-cljs compile main worker` and the assets build from that checkout, (b) with a watcher started on demand and stopped after a minute idle; note peak memory and the time of a first build from an empty cache | serving another checkout stays for review only, with one build when it is selected; frontend work in another checkout keeps a watcher, or a workspace |
| 0.34 | Can a worktree be used by git on the host and in the container? | in workdir mode: worktrees made with `git worktree add --relative-paths` on each side, then `git status`, a commit and `git worktree list` from the other side, and from `~/penpot`, the checkout's second mount; with the image's git and with git 2.48 or later | worktrees stay on one side: made in the container, git on the host does not see them |

**Before phase 4B**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.30 | Does a change to `penpotFlags` in `config.js` take effect with a reload? | change the line, reload: the application and its worker follow | a flag that needs more than a reload is documented with what it needs |

**Before phase 4C**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.23 | Does an empty database with its own bucket work, and does a newer file version really lock out older code? Can a copy of the current data be proven complete? | create a database and bucket by hand, start a backend on them, seed a user and token with `ref/pdv`'s `seed.clj`. Save a file from a branch with a newer version and open it from `develop`, then open it read-only the way `ref/pdv`'s `seed verify` does (section 5.14, `db verify`). For the copy: `pg_dump` and a bucket copy while the storage clean-up runs on the source; list the objects the dump's storage rows reference and check each exists in the copy; start the target branch on the copy and open a file with media; make the check fail on purpose, and a migration fail, and see that the old copy stays in use | `own` only; the lockout comes off the list of reasons |

**Before phase 4D**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.22 | Can pnpm hard-link from one shared store into every workspace? | one store and two workspaces under a single mount; compare disk use | share the store only |

**Before phase 4E**

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.33 | Can browse, run by an agent in the container, drive Penpot in the developer's browser? | browse installed in a running workspace, its relay port published on loopback by hand, the browser paired: open the workspace's URI through the self-signed certificate, log in by handing the tab over, open a file, draw a shape, take a screenshot; then a second workspace paired with the same browser | browse only for agents on the host; the container's agents use the `browser` service |
| 0.24 | Does a headless Chromium in the container render Penpot, and what does it cost? | start it by hand with a debugging port, open a file, take a screenshot, read its memory | run it under the virtual display already in the image, or keep the browser on the host |
| 0.25 | Can the debugging port be reached and watched from outside the container? | the nginx forward by hand; `chrome://inspect` on the published port | screenshots only |
| 0.26 | Is the Playwright report usable when served from the devenv nginx under a sub-path? | run a failing test with the HTML reporter, serve the folder, open the trace | serve it from its own port |

Spikes 0.17 to 0.21 belong to the MCP gateway (`new-devenv-gateway.md`).

**Checked by no spike**

- The 4–8 GB estimate for an extra workspace. Phase 4D's own check
  measures it.
- `ref/pdv` was read in full and is not run here before spike 0.13. Its
  15.6 → 4.7 GiB figure is its author's, and so are the problems of
  section 4 not marked "seen here": the container on a removed network,
  the failing render-wasm build, the clojure-lsp reports.
- This machine runs rootful Docker, so nothing about the rootless
  behaviour was observed here; spike 0.12 runs on the colleague's
  machine.

## Appendix A: backend workers on ws1+

**What the worker does.** A backend started with `enable-backend-worker`
runs, besides the HTTP server:

- a **dispatcher** that claims rows from the shared Postgres `task` table,
- **runners** that execute them (`sendmail`, `delete-object`, `file-gc`,
  webhooks, audit events, …),
- a **cron** scheduler for the periodic clean-ups (`session-gc`,
  `objects-gc`, `storage-gc-*`, `tasks-gc`, `file-gc-scheduler`, …).

**History.** Why the documents contradict the code:

| Date | Commit | Change |
|---|---|---|
| 2026-06-03 | `16dc83616a` | Parallel instances added. `manage.sh` injects `PENPOT_BACKEND_WORKER=false` for ws1+: workers on ws0 only. |
| 2026-06-04 | `945c44c505` | That injection is replaced by `PENPOT_TENANT=devenv-wsN` per workspace. |
| 2026-06-05 | `e2f96a6ba0` | The variable is dropped from `defaults.env` and the compose file. |

The `_env` comment and the documents describe the first design.

**How it works now.** Tasks are scoped by tenant:

- `wrk/submit!` tags every task with `queue = "<tenant>:<queue>"`
  (`backend/src/app/worker.clj`).
- The dispatcher claims only tasks whose queue starts with its own tenant
  (`backend/src/app/worker/dispatcher.clj`).
- Each workspace has its own tenant and its own Valkey database.

So each workspace runs its own tasks with its own code. The live `task`
table confirms it: every row is tagged `devenv-ws0:default` or
`devenv-ws0:webhooks`.

**Consequence.** Workers must stay on in every workspace. With the worker
off on ws1, its tasks would be tagged `devenv-ws1:…` and no other backend
would claim them: no emails, no webhooks, no deferred deletes.

**What is still shared.** Cron is not tenant-scoped: the `scheduled_task`
table has one row per task name, and every running workspace fires it. A
row lock keeps two workspaces from running a task at the same moment, but
they can run it one after the other.

- Duplicate runs are harmless: the tasks are idempotent clean-ups, and the
  two that are not (`telemetry`, `audit-log-archive`) are disabled in the
  devenv.
- The nightly clean-ups run against the shared database with the code of
  whichever workspace fires them. No new risk — that branch's RPC handlers
  already write to the same database — but worth knowing when a branch
  changes GC code.
- Tasks of a stopped workspace wait until it runs again.

**Done** (item 1.10, in Penpot's `3733e5c4a2` of 2026-11-23): the
`_env` comment, `docs/technical-guide/developer/devenv.md` ("Shared
state and workers"), `mem:devenv/core` and `mem:prod-infra/core` now
say workers run in every workspace and jobs are dispatched by tenant.
`PENPOT_BACKEND_WORKER` stays as a manual switch, described as what it
is. The same change records that the workspaces share one Valkey
server with a logical database each, and that Pub/Sub channels, which
a logical database does not scope, are kept apart by a tenant prefix.

## Appendix B: commands used for the measurements

```bash
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}'

# Per-process memory inside a workspace
docker exec penpot-devenv-ws0-main ps -eo pid,rss,pcpu,etime,args --sort=-rss

# JVM heap limits and current heap, run as the penpot user
docker exec penpot-devenv-ws0-main sudo -u penpot /opt/jdk/bin/jcmd <pid> VM.flags
docker exec penpot-devenv-ws0-main sudo -u penpot /opt/jdk/bin/jcmd <pid> GC.heap_info

# Build timings from the frontend window
docker exec penpot-devenv-ws0-main sudo -u penpot \
  tmux capture-pane -p -t penpot:0 -S -3000

# Disk per directory in a workspace, and per home volume
du -s -BM ~/.penpot/penpot_workspaces/ws1/*/ | sort -rn
docker system df -v
```

The full-workspace figures in section 3.1 come from this sampler, run
against a container while it starts. It is the starting point for phase 1's
baseline script (item 1.1).

```bash
#!/usr/bin/env bash
# Samples memory per service group inside one devenv container.
# Usage: sample-ws.sh <container> <out.csv> <samples> <interval-seconds>

C="$1"; OUT="$2"; N="${3:-60}"; EVERY="${4:-10}"

echo "time,cgroup_mb,fe_shadow,exp_shadow,backend,storybook,fe_tools,exp_node,mcp,serena,wasm_build,other" > "$OUT"

for _ in $(seq 1 "$N"); do
    # Memory charged to the whole container.
    cg=$(docker exec "$C" cat /sys/fs/cgroup/memory.current 2>/dev/null)
    # Resident memory of every process, summed per service group.
    row=$(docker exec "$C" ps -ww -eo rss,args 2>/dev/null | awk '
        NR == 1 { next }
        {
            if      ($0 ~ /shadow\.cljs\.devtools\.cli watch main worker/) g = "fe_shadow"
            else if ($0 ~ /shadow\.cljs\.devtools\.cli watch main/)        g = "exp_shadow"
            else if ($0 ~ /-m app\.main/)                                  g = "backend"
            else if ($0 ~ /storybook|watch-storybook\.js/)                 g = "storybook"
            else if ($0 ~ /scripts\/watch\.js|build-libs\.js|esbuild/)     g = "fe_tools"
            else if ($0 ~ /node target\/app\.js/)                          g = "exp_node"
            else if ($0 ~ /mcp\/packages|node dist\/index\.js/)            g = "mcp"
            else if ($0 ~ /serena|clojure-lsp|rust-analyzer|tsserver|typescript-language-server/) g = "serena"
            else if ($0 ~ /rustc|clang|cargo|emcc|wasm-ld/)                g = "wasm_build"
            else g = "other"
            mb[g] += $1 / 1024
        }
        END {
            printf "%d,%d,%d,%d,%d,%d,%d,%d,%d,%d", mb["fe_shadow"], mb["exp_shadow"], mb["backend"], mb["storybook"], mb["fe_tools"], mb["exp_node"], mb["mcp"], mb["serena"], mb["wasm_build"], mb["other"]
        }')
    echo "$(date +%H:%M:%S),$(( ${cg:-0} / 1048576 )),$row" >> "$OUT"
    sleep "$EVERY"
done
```
