# New devenv, first release: selective startup

Execution plan for phase 2 of `new-devenv.md` (section 7). The design
behind each task is in that document; section numbers below refer to
it.

## Outcome

A developer runs `./manage.sh run-devenv --services frontend,backend`,
opens a file in the editor against the local backend, and the services
left out use no memory and no CPU: no exporter process, no storybook
server, no `:storybook` compile. `./manage.sh run-devenv` with no
`--services` gives the same workspace as today, checked by the parity
harness.

Beside it, each shipping when its own checks pass: heap limits for every
JVM (track B) and an opt-in warm start (track C).

**Out of scope**: `svc`, profiles, `--with` and `--without`, a
configuration file, modes (`static`, `run`, `remote`), any port of
`manage.sh`. All of them are later phases.

## Before it starts

| Prerequisite | Why | Check |
|---|---|---|
| Phase 1 landed: the parity harness (item 1.14) with its recording, and the baseline script (item 1.1) | every task is judged by the harness; tracks B and C by the baseline | the harness passes on `develop` offline and live, rootful and rootless |
| The heap thresholds agreed (phase 1) | track B's acceptance numbers | written in section 9, spike 0.2 |
| The image release out: the start stub and its version label (item 1.26a), `entrypoint.sh` and `bashrc` adding to `JAVA_OPTS` (item 1.2a) | A1, A2 and B1 rely on them | `docker inspect -f '{{index .Config.Labels "penpot.devenv.start-version"}}' penpotapp/devenv:latest` prints `1` |
| Spikes 0.2 and 0.3 answered (track B), 0.5 (track C) | the values and the go/no-go | written answers in section 9 |
| Spike 0.31 answered, and item 1.30 landed if it says yes: the backend on G1 | a backend heap limit makes heap pressure routine, and Shenandoah may lose keyword identity under it (problem 53) | `grep -c Shenandoah backend/scripts/_env` prints `0`, or the spike's written answer says it is not needed |

The harness is called `scripts/devenv-parity` below; item 1.14 sets the
real name.

## The contract the tracks share

Agreed and merged first (task 0), so no track edits another's lines.
The watch scripts and the start script read these variables; each has a
default in the script that reads it, so an unset variable means today's
behaviour.

| Variable | Read by | Values | Unset means |
|---|---|---|---|
| `PENPOT_DEVENV_SERVICES` | `start-workspace.sh`, `frontend/scripts/watch` | comma list of `frontend`, `storybook`, `exporter`, `backend`, `mcp`, `serena` | today's windows: frontend, storybook, exporter, backend, plus mcp and serena with `--agentic` |
| `PENPOT_DEVENV_BACKEND_HEAP` | `backend/scripts/_env` | a JVM size | the default from spike 0.2 |
| `PENPOT_DEVENV_FRONTEND_HEAP` | `frontend/scripts/watch` | a JVM size | the default from spike 0.2 |
| `PENPOT_DEVENV_EXPORTER_HEAP` | `exporter/scripts/watch` | a JVM size | the default from spike 0.2 |
| `PENPOT_DEVENV_TEST_HEAP` | `scripts/ci` | a JVM size | `1536m` |
| `PENPOT_DEVENV_CLEAN_CACHE` | the frontend and exporter watch scripts | `always`, `auto`, `never` | `always` |

## Tasks

Sizes: XS under an hour, S half a day, M a day or two. Every task's pull
request passes `scripts/devenv-parity` offline; tasks marked *live* also
pass it live, on a rootful and a rootless machine.

### Task 0 — The contract (XS)

- **Files**: `docker/devenv/files/start-workspace.sh` (new; a header
  comment listing the variables), `docs/technical-guide/developer/devenv.md`
  (a short "Start-up variables" section).
- **Acceptance**
  - The table above is in the docs page and in the header comment,
    word for word.
  - No behaviour changes: the file has the header only, and nothing
    calls it yet.
- **Verify**
  ```bash
  scripts/devenv-parity
  ```

### Track A — The start path

Owns: `manage.sh` (start functions and argument parsing),
`docker/devenv/files/start-workspace.sh`, `frontend/scripts/watch`
except its `JAVA_OPTS` and cache lines, `exporter/scripts/watch` except
the same, `frontend/package.json`'s `watch:app:main`, the
`scripts/setup` calls.

#### A1 — The branch's start script (M, *live*)

Item 1.8, first half. The image's `/home/start-tmux.sh` is the stub of
item 1.26a: it runs `~/penpot/docker/devenv/files/start-workspace.sh`
when that file carries the line `# devenv-start-version: 1`, and its
own legacy start otherwise.

- **Files**: `docker/devenv/files/start-workspace.sh`.
- **Does**: everything `start-tmux.sh` does today (session, setup,
  windows, `attach_or_exit`), with each window opened only when its
  service is in `PENPOT_DEVENV_SERVICES`, or always when the variable is
  unset. `mcp` in the list opens the MCP window and puts `enable-mcp` in
  `PENPOT_FLAGS`; `enable-mcp` in `PENPOT_FLAGS` adds `mcp` to the list,
  as today. The exporter window keeps its two panes.
- **Acceptance**
  - With the variable unset, the windows, their names and their
    commands are today's: the harness passes live.
  - With `PENPOT_DEVENV_SERVICES=frontend,backend`, the session has the
    windows `frontend watch` and `backend` only.
  - With `exporter` alone, the exporter window has its two panes.
- **Verify** (after A2 lands, through `manage.sh`; before, by setting
  the variable in `docker exec -e`)
  ```bash
  scripts/devenv-parity --live --ws 1
  ./manage.sh run-devenv --ws 1 --services frontend,backend
  docker exec -u penpot penpot-devenv-ws1-main tmux list-windows -t penpot -F '#W'
  # expected: frontend watch, backend
  ```

#### A2 — `--services` and the version check (S, *live*)

Item 1.8, second half, and item 1.26b.

- **Files**: `manage.sh` (`run-devenv` argument parsing, the instance
  start function near the `docker exec -d … /home/start-tmux.sh` call,
  the usage text).
- **Does**: parses `--services LIST`; rejects an unknown name with the
  list of known ones; `--agentic` adds `mcp,serena`; passes the list as
  `-e PENPOT_DEVENV_SERVICES=…` with the other `tmux_env` entries. Before
  `compose up`, when a list was given: reads the image's
  `penpot.devenv.start-version` label and checks that
  `docker/devenv/files/start-workspace.sh` exists in the workspace with
  a supported version line; if either fails, stops with a message that
  names `./manage.sh pull-devenv` or the branch, and creates nothing.
  Also accepts `--clean` and `--no-clean` and passes
  `PENPOT_DEVENV_CLEAN_CACHE` (always, never), for track C. Forwards
  every `PENPOT_DEVENV_*` variable, and `JAVA_OPTS`, set in the caller's
  environment to the start script. Today `-e KEY=VAL` reaches only the
  attach step (`manage.sh`, `run-devenv`), so a variable set for the
  start had no way in.
- **Acceptance**
  - `--services frontend,backend` reaches the container as
    `PENPOT_DEVENV_SERVICES=frontend,backend`.
  - An unknown name exits non-zero, before any container exists.
  - With an image older than the release (no label), `--services` exits
    non-zero with the `pull-devenv` message and no container is created;
    a plain `run-devenv` on the same image works as today.
  - `PENPOT_DEVENV_CLEAN_CACHE=auto ./manage.sh run-devenv` reaches the
    container's start script.
- **Verify**
  ```bash
  ./manage.sh run-devenv --ws 1 --services frontend,nope; echo "exit=$?"
  docker ps -a --filter name=penpot-devenv-ws1 --format '{{.Names}}'   # expected: nothing new

  DEVENV_TAG=<tag before the image release> ./manage.sh run-devenv --ws 1 --services frontend,backend; echo "exit=$?"
  docker ps -a --filter name=penpot-devenv-ws1 --format '{{.Names}}'   # expected: nothing
  DEVENV_TAG=<tag before the image release> ./manage.sh run-devenv --ws 1   # works as today
  ```

#### A3 — The storybook build follows the list (S, *live*)

Item 1.4.

- **Files**: `frontend/package.json` (`watch:app:main`),
  `frontend/scripts/watch`.
- **Does**: `watch:app:main` builds `main worker`, plus `storybook` when
  `frontend/scripts/watch` says so: it adds the build when
  `PENPOT_DEVENV_SERVICES` is unset or names `storybook`.
- **Acceptance**
  - Started with `--services frontend,backend`: the frontend window shows
    `:main` and `:worker` builds and no `:storybook` build.
  - Started with no `--services`: the stories render at the storybook
    URL, as today.
- **Verify**
  ```bash
  ./manage.sh run-devenv --ws 1 --services frontend,backend
  docker exec -u penpot penpot-devenv-ws1-main \
    tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -oE '\[:(main|worker|storybook)\] Build completed' | sort -u
  # expected: [:main] and [:worker] only
  ```

#### A4 — Install once (S, *live*)

Item 1.25. Today `start-tmux.sh` runs `frontend/scripts/setup` and
`exporter/scripts/setup` (`pnpm install`, Playwright's Chromium) before
any window opens, and `frontend/scripts/watch` runs `pnpm install` again
in each window that uses it.

- **Files**: `frontend/scripts/watch`,
  `docker/devenv/files/start-workspace.sh`.
- **Does**: removes `pnpm install` from `frontend/scripts/watch`. The
  start script runs each module's setup only when a selected service
  needs it: `frontend/scripts/setup` for `frontend` or `storybook`,
  `exporter/scripts/setup` for `exporter`, `mcp/scripts/setup` for
  `mcp`.
- **Acceptance**
  - A default start runs `pnpm install` once per module.
  - Restarting the frontend window by hand (`C-c`, then
    `./scripts/watch app`) runs no install.
  - `--services backend` runs no frontend or exporter setup.
- **Verify**
  ```bash
  ./manage.sh run-devenv --ws 1
  docker exec -u penpot penpot-devenv-ws1-main \
    tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -c 'pnpm install'   # expected: 0
  ```

#### A5 — Rootless Docker (M, *live*, rootless machine)

Item 1.17, as pdv's `acl` does it (section 5.16, "Rootless Docker").

- **Files**: `manage.sh` (a new function called before the instance
  starts, and after the copy of a wsN).
- **Does**: measures the container user's host uid with a one-shot
  container; when it is not the host user's, grants it read and write,
  and default ACLs for both users, on every entry the host user owns in
  the workspace, without following symbolic links. Needs `setfacl` on the
  host and says so when it is missing. Does nothing on rootful Docker.
- **Acceptance**
  - On a rootless machine, `run-devenv --services frontend,backend` in
    ws0, in a copied wsN and in a slot linked to a worktree needs no
    manual step, and the watchers start without `EACCES`.
  - On a rootful machine, no ACL is written (`getfacl` shows none on a
    sample file).
- **Verify**
  ```bash
  ./manage.sh run-devenv --ws 1 --services frontend,backend
  docker exec -u penpot penpot-devenv-ws1-main \
    tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -c EACCES   # expected: 0
  getfacl -p ~/.penpot/penpot_workspaces/ws1/frontend/package.json
  ```

#### A6 — Documents (S)

- **Files**: `docs/technical-guide/developer/devenv.md`,
  `.serena/memories/devenv/core.md`, `manage.sh` usage text.
- **Acceptance**: `--services`, the version message and the variables
  are described; no document mentions a flag that does not exist.
- **Verify**: `./manage.sh run-devenv --help` lists `--services`,
  `--clean` and `--no-clean`.

### Track B — Heap limits

Owns: the `JAVA_OPTS` lines of `backend/scripts/_env`,
`frontend/scripts/watch`, `exporter/scripts/watch`, and `scripts/ci`'s
test JVM options. Can ship before or after track A.

#### B1 — Limits, with the caller's winning (M, *live*)

Item 1.2b. Values from spike 0.2.

- **Files**: `backend/scripts/_env` (line 86), `frontend/scripts/watch`,
  `exporter/scripts/watch`, `scripts/ci`.
- **Does**: each script puts its default limit first and whatever
  `JAVA_OPTS` already holds after it:
  `JAVA_OPTS="-Xmx${PENPOT_DEVENV_BACKEND_HEAP:-<default>} $JAVA_OPTS"`.
  The JVM takes the last `-Xmx`, so a caller's limit wins.
- **Acceptance**
  - Every devenv JVM shows the configured maximum; none shows a quarter
    of the host's memory.
  - With `JAVA_OPTS="-Xmx2g"` set for the session, the backend and both
    shadow-cljs JVMs show 2 GiB.
  - The agreed thresholds hold on the reference machine: peak memory,
    cold start until the editor opens a file, a real export; the
    frontend, backend and common tests pass with no
    `OutOfMemoryError` in any log.
- **Verify**
  ```bash
  ./manage.sh run-devenv --ws 1
  docker exec -u penpot penpot-devenv-ws1-main bash -c \
    'for p in $(pgrep -f "app.main|shadow.cljs.devtools.cli"); do
       echo "$p $(/opt/jdk/bin/jcmd $p VM.flags | grep -o "MaxHeapSize=[0-9]*")"; done'

  ./manage.sh stop-devenv --ws 1
  JAVA_OPTS=-Xmx2g ./manage.sh run-devenv --ws 1      # forwarded by A2
  # same command: expected MaxHeapSize=2147483648 for each
  ```

#### B2 — Memory given back (S, *live*)

Item 1.3. The collector and flags from spike 0.3.

- **Files**: `frontend/scripts/watch`, `exporter/scripts/watch`.
- **Acceptance**: ten minutes after the cold compile, each shadow-cljs
  JVM's committed heap is within 1.5 times its used heap.
- **Verify**
  ```bash
  docker exec -u penpot penpot-devenv-ws1-main bash -c \
    'for p in $(pgrep -f shadow.cljs.devtools.cli); do /opt/jdk/bin/jcmd $p GC.heap_info | head -3; done'
  ```

### Track C — Warm start, opt-in

Owns: the `clear:*` and `watch:app` scripts of `frontend/package.json`
and `exporter/package.json`, and the cache lines of the two watch
scripts. Ships only if spike 0.5 says the kept cache is safe; the
default stays `always`.

#### C1 — `clean_cache` (M, *live*)

Item 1.7.

- **Files**: `frontend/package.json`, `exporter/package.json`,
  `frontend/scripts/watch`, `exporter/scripts/watch`, `.gitignore`
  (`.devenv/run/`).
- **Does**: `watch:app` no longer clears by itself; the watch script
  clears or not from `PENPOT_DEVENV_CLEAN_CACHE`. `auto` compares a stamp
  in `.devenv/run/` (a hash of `frontend/deps.edn`, `common/deps.edn`,
  `frontend/shadow-cljs.edn`, `pnpm-lock.yaml`; for the renderer
  `render-wasm/_build_env`, `render-wasm/Cargo.lock`, the Rust version
  and build mode) and clears when it differs. The stamp is written to a
  temporary name and renamed.
- **Acceptance**
  - Default: a restart recompiles everything, as today.
  - `auto`, nothing changed: a second start compiles a handful of files
    and the editor opens a file in under a minute; also after a branch
    switch that changes none of the stamped files.
  - `auto`, after a change to `deps.edn` or the lockfile: cold again.
- **Verify**
  ```bash
  PENPOT_DEVENV_CLEAN_CACHE=auto ./manage.sh run-devenv --ws 1      # forwarded by A2
  docker exec -u penpot penpot-devenv-ws1-main \
    tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -E '\[:main\] Build completed'
  # second start: the "(N files, M compiled" figure is small
  ```

## Order and parallel work

```
task 0 ──► A1 ──► A2 ──► A3, A4 (either order) ──► A6
                  └────► A5 (any time after A2, on the rootless machine)
task 0 ──► B1 ──► B2
task 0 ──► C1 (after spike 0.5)
```

B1 and C1 can be written before A2 lands, but their "set from outside"
checks need A2's forwarding of the caller's variables.

Three streams at most: A, B and C. A owns the start path, B the heap
lines, C the cache lines; where they share a file (the two watch
scripts), each edits only its own lines, which task 0 names.

## Done when

The phase 2 table of `new-devenv.md`, section 7. In short: the harness
passes with no `--services`; `--services frontend,backend` opens the
editor with no exporter process and no `:storybook` build; a mixed
image and branch is refused before launch; installs run once; rootless
works on the changed paths; and, for B and C, their own rows.

## Migration and rollback

- **Nothing to do for someone who does not use `--services`.** The
  default start is the recorded one.
- **Image.** `--services` needs the image release; an older image
  refuses it with the `pull-devenv` message and keeps working without
  it.
- **Volumes.** None created or changed in this phase.
- **Heap limits (B).** A developer who hits an `OutOfMemoryError` raises
  the limit for themselves with `PENPOT_DEVENV_<SERVICE>_HEAP`, or with
  an `-Xmx` in `JAVA_OPTS`, which wins over the default. Reverting B1
  restores the unlimited heaps.
- **Warm start (C).** Opt-in; `--clean` or `PENPOT_DEVENV_CLEAN_CACHE=always`
  returns to today's behaviour for one start.
- **Going back.** Each task is one pull request, and reverting it
  restores the previous behaviour; the harness recording of phase 1 is
  the reference either way.
- **pdv.** Its `--services`, storybook and heap workarounds stay until
  its maintainer has verified these on `develop`.
