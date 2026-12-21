# New devenv, first release: pdv and selective startup

Execution plan for phase 2 of `new-devenv.md` (section 7). The design
behind each task is in that document; section numbers below refer to
it. The decisions behind the shape of this release are D19 to D22 in
`decisions.md`.

**Closed** (D62). Phase 2 is closed without the image: the start stub
and its label (1.26a), `bashrc` adding to `JAVA_OPTS` (1.2a), and the
checks that need the new image move to phase 5, the cleanup, with the
rest of the image release (`new-devenv.md`, section 7). The rootless
checks this plan gives to phase 3 (D40) moved to phase 5 too (D67).

## Outcome

A developer runs `pdv ws start --services frontend,backend`, opens a file in
the editor against the local backend, and the services left out use no
memory and no CPU: no exporter process, no storybook server, no
`:storybook` compile. `pdv ws start` with no flags, and `./manage.sh
run-devenv`, both give the recorded workspace, checked by the parity
harness.

pdv covers every devenv command of `manage.sh` from this release:
`ws start`, `ws stop`, `ws drop`, `ws attach`, `ws logs`, `ws exec`,
`agent`, `image pull`, `image build` and `help`. `manage.sh` itself is not changed (D22).

Beside it, each shipping when its own checks pass: heap limits for every
JVM (track B) and an opt-in warm start (track C).

**Where the work goes** (D39). pdv's tasks (track P) are done in pdv's
own repository, this one, and pdv is not moved into Penpot. Task 0,
tracks A, B and C, and the image release are pull requests to Penpot,
for Penpot's own files. Each change to a Penpot script sits behind a
variable whose default is today's behaviour, and pdv sets it (D43). The
first of them are on the branch
`alotor-pdv-changes` of `ref/penpot`, not pushed: items 1.26a, 1.2a and
1.24 of the image release, task 0 with A1, A3 and A4, and B1: each
heap variable caps its JVM only when set, and pdv sets the values of
spike 0.2 (D41, D42).

**Out of scope**: `pdv svc`, profiles, `--with` and `--without`, a
configuration file, modes (`static`, `run`, `remote`), `pdv serve`, and
the removal of `manage.sh`'s devenv commands. All of them are later
phases.

## Before it starts

| Prerequisite | Why | Check |
|---|---|---|
| Phase 1 landed: the parity harness (item 1.14) with its recording, and the baseline script (item 1.1) | every task is judged by the harness; tracks B and C by the baseline | the harness passes live on `develop`, rootful (rootless in phase 3, D40); its offline mode comes with the features it checks (D35) |
| The heap thresholds agreed (phase 1) | track B's acceptance numbers | written in section 9, spike 0.2 |
| The image release out: the start stub and its version label (item 1.26a), `bashrc` adding to `JAVA_OPTS` (item 1.2a) (at the end of the plan, D48; the checks run on a locally built image until then) | A1, P3 and B1 rely on them | `docker inspect -f '{{index .Config.Labels "penpot.devenv.start-version"}}' penpotapp/devenv:latest` prints `1` |
| Spikes 0.2 and 0.3 answered (track B), 0.5 (track C), 0.11 (track P) | the values, the go/no-go, and Python on every setup the team uses | written answers in section 9 |
| Spike 0.31 answered: keyword loss not reproduced; item 1.30 dropped | a backend heap limit makes heap pressure routine; problem 53 no longer gates the collector (D34) | section 9 of `new-devenv.md` has the 0.31 answer; `backend/scripts/_env` still names Shenandoah |
| Python 3.11 or newer on the host of whoever runs pdv | pdv is Python, standard library only (D20) | `python3 -c 'import sys, tomllib; print(sys.version)'` prints 3.11 or newer |

The harness is `scripts/devenv-parity` (item 1.14, D35). It takes the
command to test: `check --cmd pdv` runs `pdv ws start`, `check --cmd
manage` runs `./manage.sh run-devenv`, and both compare with the same
recording, `scripts/devenv-parity.d/plain.txt`, or `agentic.txt` with
`--agentic`.

## The contract the tracks share

Agreed and merged first (task 0), so no track edits another's lines.
The watch scripts and the start script read these variables; each has a
default in the script that reads it, so an unset variable means today's
behaviour. pdv sets them; `manage.sh` sets none, so its starts keep
today's behaviour.

| Variable | Read by | Values | Unset means |
|---|---|---|---|
| `PENPOT_DEVENV_SERVICES` | `start-workspace.sh`, `frontend/scripts/watch` | comma list of `frontend`, `storybook`, `exporter`, `backend`, `mcp`, `serena`; empty for no service at all; `storybook` brings `frontend` | today's windows: frontend, storybook, exporter, backend, plus mcp and serena with `--agentic` |
| `PENPOT_DEVENV_BACKEND_HEAP` | `backend/scripts/_env` | a JVM size | no limit; pdv sets none (D41) |
| `PENPOT_DEVENV_BACKEND_JVM_OPTS` | `backend/scripts/_env` | more JVM options, after the backend's own | none; pdv sets none |
| `PENPOT_DEVENV_FRONTEND_HEAP` | `frontend/scripts/watch` | a JVM size | no limit; pdv sets `1152m` (D42) |
| `PENPOT_DEVENV_EXPORTER_HEAP` | `exporter/scripts/watch` | a JVM size | no limit; pdv sets `1152m` (D42) |
| `PENPOT_DEVENV_TEST_HEAP` | `scripts/ci` | a JVM size | no limit; pdv sets `1536m` (D42) |
| `PENPOT_DEVENV_WATCH_INSTALL` | `frontend/scripts/watch` | `false` | the watch installs; pdv sets `false` (A4, D43) |
| `PENPOT_DEVENV_FRONTEND_JVM_OPTS` | `frontend/scripts/watch` | more JVM options | none; pdv sets none (D44) |
| `PENPOT_DEVENV_EXPORTER_JVM_OPTS` | `exporter/scripts/watch` | more JVM options | none; pdv sets Shenandoah (D44) |
| `PENPOT_DEVENV_CLEAN_CACHE` | the frontend and exporter watch scripts | `always`, `auto`, `never` | `always`; pdv sets `auto` (D47) |

## Tasks

Sizes: XS under an hour, S half a day, M a day or two. Tasks marked
*live* pass `scripts/devenv-parity check`, with `--cmd pdv` once P2 has
landed and with `--cmd manage` always, on a rootful machine; the
rootless runs are phase 3's (D40). The harness's offline mode comes with the features it checks
(D35), and every task's pull request passes it from then on.

### Task 0 — The contract (XS)

- **Files**: `docker/devenv/files/start-workspace.sh` (new; a header
  comment listing the variables), `docs/technical-guide/developer/devenv.md`
  (a short "Start-up variables" section).
- **Acceptance**
  - The table above is in the docs page and in the header comment.
    On the branch `alotor-pdv-changes`, task 0 went in with A1, and the
    Penpot docs list only `PENPOT_DEVENV_SERVICES`: a variable gets its
    row when the script that reads it lands (B1, C1), so no document
    names a variable nothing reads.
  - No behaviour changes: the file has the header only, and nothing
    calls it yet.
- **Verify**
  ```bash
  scripts/devenv-parity check --cmd manage --ws 1
  ```

### Track P — The pdv command

Owns, in pdv's repository (D39): `devenv/` (the package, its tests and
the launcher's install script), pdv's documents, `pdv --help`. Reads the shared
files (`docker/devenv/defaults.env`, the compose files) and changes one
of them only through a new override file of its own.

#### P1 — The core (M)

Item 1.34. Done before D39: the launcher it describes runs the found
checkout's `devenv/` code; P6 makes it run pdv's own.

- **Files**: `devenv/` (new): the launcher and its install script,
  the checkout lookup, `instance` (`Instance(n)`: ports, names, paths,
  database numbers, pure), `compose` (the `docker compose` calls for the
  infra and an instance), unit tests beside them.
- **Does**: the install script writes the launcher to `~/.local/bin/pdv`.
  The launcher finds the checkout in this order: `--repo PATH`,
  `PENPOT_REPO`, the Penpot checkout of the current directory, the
  `repo` key of `~/.config/pdv/config.toml`; then runs that checkout's
  `pdv` code in `devenv/`. With a Python older than 3.11 it prints how to install
  3.11 and exits non-zero; with a checkout that has no `devenv/` it
  says so and exits non-zero. `Instance(n)` reads its bases from
  `defaults.env`, so the two cannot drift. No command is exposed yet
  beyond `pdv --help` and a hidden `pdv debug compose --ws N`, which
  prints the compose command lines the instance would run.
- **Acceptance**
  - The compose command lines and environment for ws0, ws1 and ws5 are
    the ones `manage.sh` produces: a test compares them with recorded
    output of `manage.sh` (captured once with a `docker` shim that
    prints its arguments).
  - Port arithmetic, names and the 16-bit overflow rule have unit tests.
  - Run from a directory outside any checkout with `--repo`, from one
    with `PENPOT_REPO`, and from a subdirectory of ws0: the same checkout
    is found. Run from inside `~/.penpot/penpot_workspaces/ws1`: the
    launcher runs the code in ws1's `devenv/`, not ws0's.
  - Python 3.10: one line naming the needed version, exit non-zero.
- **Verify**
  ```bash
  python3 -m unittest discover -s devenv
  devenv/install && cd /tmp && pdv --repo ~/src/penpot debug compose --ws 1
  cd ~/.penpot/penpot_workspaces/ws1/frontend && pdv debug compose --ws 1   # ws1's code: check the path it prints
  ```

#### P2 — The commands (M, *live*)

Item 1.35. The behaviour of items 1.11, 1.16, 1.20, 1.21, 1.28, 1.29
and the host side of 1.32 lives here, written once in pdv (D22).

- **Files**: `devenv/` (the commands and their argument parsing),
  `docker/devenv/docker-compose.nrepl.yml` (new; added only by pdv).
- **Does**: `ws start` with `--ws N`, `--repo PATH`, `--sync`, `--attach`,
  `--agentic`, `--serena-context`, `--opencode-config DIR`, `--workdir
  DIR`, `--git-user-name`, `--git-user-email`, `-e KEY=VAL`,
  `--recreate`, `--clean`, `--no-clean`; `ws stop` (`--ws N`,
  `--all`), `ws drop`, `ws attach`, `ws logs`, `ws exec --ws N -- <command>` (as `penpot`, with
  the environment of the image's `bashrc`), `agent <claude, opencode,
  vscode or codex>`, `image pull`, `image build`, and `help` (also `pdv` with no
  arguments). `ws start` creates what is missing; there is no `create`.
  It returns once the session exists and prints the workspace's URLs.
  A mistyped command, service or flag exits 2 with the closest match and
  acts on nothing. `ws start` forwards every `PENPOT_DEVENV_*`
  variable and `JAVA_OPTS` set in the caller's environment to the start
  script, and `--clean`/`--no-clean` as `PENPOT_DEVENV_CLEAN_CACHE`
  (`always`, `never`), for tracks B and C.
- **Acceptance**
  - `pdv ws start` with no flags passes the live harness, rootful
    (rootless in phase 3, D40).
  - `ws exec` (1.11): `pdv ws exec --ws 1 -- id -un` prints `penpot`, and
    `pdv ws exec --ws 1 -- emcc --version` works without a login shell.
  - Network (1.16): with the devenv network removed, `pdv ws start --ws 1`
    recreates the container and starts; its volumes are the same ones.
    `--recreate` does the same on demand.
  - Image notice (1.20): with a container older than the local image, or
    a local image behind the registry, `ws start` prints one line naming
    `pdv image pull` or `--recreate`, and goes on.
  - `config.js` (1.21): with `frontend/resources/public/js/config.js`
    missing, `ws start` writes it on the host from `PENPOT_FLAGS` before the
    container starts; an existing file is left as it is.
  - `ws stop` (1.28): `pdv ws stop --ws 1` and `--all` also remove containers
    that are already stopped; volumes are kept.
  - Infra (1.29): `ws start` on a second workspace while the infra runs
    leaves the Postgres container's id unchanged; Postgres is recreated
    only when a mount source of the running container is gone.
  - nREPL (1.32, host side): the backend's nREPL is published on
    `127.0.0.1`, offset per workspace like the other ports, through
    `docker-compose.nrepl.yml`; `./manage.sh run-devenv` does not add
    that file and its compose call is unchanged.
  - `agent claude --ws 1` launches the client against ws1 as
    `start-coding-agent` does.
  - `JAVA_OPTS=-Xmx2g pdv ws start --ws 1` reaches the container's start
    script.
- **Verify**
  ```bash
  scripts/devenv-parity check --cmd pdv --ws 1
  scripts/devenv-parity check --cmd manage --ws 1
  pdv ws exec --ws 1 -- id -un                                   # expected: penpot
  # every devenv container stopped with `docker stop` (kept, not removed), then:
  docker network rm penpot_shared && pdv ws start --ws 1           # ws1 recreated, volumes kept
  pdv ws stop --ws 1 && docker ps -a --filter name=penpot-devenv-ws1 --format '{{.Names}}'   # expected: nothing
  ```

#### P3 — `--services` and the version check (S, *live*)

Item 1.8, second half, and item 1.26b. Needs A1.

- **Files**: `devenv/` (`ws start`).
- **Does**: parses `--services LIST`; rejects an unknown name with the
  list of known ones; `--agentic` adds `mcp,serena`, and `storybook` adds
  `frontend`, whose watch compiles its build; passes the list as
  `PENPOT_DEVENV_SERVICES`. Before `compose up`, when a list was given:
  reads the image's `penpot.devenv.start-version` label and checks that
  `docker/devenv/files/start-workspace.sh` exists in the workspace with
  a supported version line; if either fails, stops with a message that
  names `pdv image pull` or the branch, and creates nothing.
- **Acceptance**
  - `--services frontend,backend` reaches the container as
    `PENPOT_DEVENV_SERVICES=frontend,backend`.
  - An unknown name exits non-zero, before any container exists.
  - `--services ''` reaches the container as an empty
    `PENPOT_DEVENV_SERVICES`, which is not the same as leaving it unset.
  - With an image older than the release (no label), `--services` exits
    non-zero with the `pdv image pull` message and no container is
    created; a plain `pdv ws start` on the same image works as today.
- **Verify**
  ```bash
  pdv ws start --ws 1 --services frontend,nope; echo "exit=$?"
  docker ps -a --filter name=penpot-devenv-ws1 --format '{{.Names}}'   # expected: nothing new

  DEVENV_TAG=<tag before the image release> pdv ws start --ws 1 --services frontend,backend; echo "exit=$?"
  docker ps -a --filter name=penpot-devenv-ws1 --format '{{.Names}}'   # expected: nothing
  DEVENV_TAG=<tag before the image release> pdv ws start --ws 1             # works as today
  ```

#### P4 — Rootless Docker (M, *live*)

Item 1.17, as `ref/pdv`'s `acl` does it (section 5.16, "Rootless
Docker"). After P2. The code ships in this release; phase 2 checks the
rootful row, and the rootless rows are checked in phase 3 (D40).

- **Files**: `devenv/` (a step of `ws start` before the instance starts,
  and after the copy of a wsN).
- **Does**: measures the container user's host uid with a one-shot
  container; when it is not the host user's, grants it read and write,
  and default ACLs for both users, on every entry the host user owns in
  the workspace, without following symbolic links. Needs `setfacl` on the
  host and says so when it is missing. Does nothing on rootful Docker.
- **Acceptance**
  - Phase 3: on a rootless machine, `pdv ws start --services frontend,backend` in
    ws0, in a copied wsN and in a slot linked to a worktree needs no
    manual step, and the watchers start without `EACCES`.
  - On a rootful machine, no ACL is written (`getfacl` shows none on a
    sample file).
- **Verify**
  ```bash
  pdv ws start --ws 1 --services frontend,backend
  pdv ws exec --ws 1 -- tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -c EACCES   # expected: 0
  getfacl -p ~/.penpot/penpot_workspaces/ws1/frontend/package.json
  ```

#### P5 — Documents (S)

- **Files**: in pdv's repository, `README.md` and `devenv/README.md`,
  `pdv --help` and each command's `--help`. In Penpot, only what its
  own scripts read: the "Start-up variables" section of
  `docs/technical-guide/developer/devenv.md` and the start-up line of
  `.serena/memories/devenv/core.md` (both on `alotor-pdv-changes`),
  and a pointer to pdv if Penpot wants one.
- **Acceptance**: installing the launcher, the checkout lookup, each
  command, `--services`, the version message and the variables are
  described; a table maps each `manage.sh` devenv command to its `pdv`
  one; the `manage.sh` pages are left as they are. No document mentions
  a flag that does not exist.
- **Verify**: `pdv ws start --help` lists `--services`, `--clean` and
  `--no-clean`; `pdv --help` lists every command of P2.

#### P6 — pdv's own code, against any checkout (S)

D39. After P1.

- **Files**: `devenv/launcher`, `devenv/install`, the launcher's tests,
  `pdv` at this repository's root.
- **Does**: the launcher runs the code of the pdv repository it belongs
  to, the `devenv/` it sits in, against the checkout it finds. The
  install script links `~/.local/bin/pdv` to it instead of copying it,
  so the link finds that code. The lookup loses the step "the checkout
  the launcher lives in" (D31). `PDV_DEVENV_DIR` stays, for development.
- **Acceptance**
  - Installed from pdv's repository, `pdv --repo PATH` works on a
    Penpot checkout that has no `devenv/`, from any directory.
  - From inside `~/.penpot/penpot_workspaces/ws1`, `pdv` acts on ws1.
  - The unit tests cover the lookup without the removed step.
- **Verify**
  ```bash
  python3 -m unittest discover -s devenv
  devenv/install && cd /tmp && pdv --repo ~/src/penpot debug compose --ws 1
  cd ~/.penpot/penpot_workspaces/ws1/frontend && pdv debug compose --ws 1
  ```

### Track A — The start path, inside the container

Owns: `docker/devenv/files/start-workspace.sh`, `frontend/scripts/watch`
except its `JAVA_OPTS` and cache lines, `exporter/scripts/watch` except
the same, `frontend/package.json`'s `watch:app:main`, the `scripts/setup`
calls. These files serve `pdv` and `manage.sh` alike.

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
    commands are today's: the harness passes live, with `--cmd manage`.
  - With `PENPOT_DEVENV_SERVICES=frontend,backend`, the session has the
    windows `frontend watch` and `backend` only.
  - With `exporter` alone, the exporter window has its two panes.
  - With the variable set and empty, the session has one shell window
    and runs no setup and no service.
- **Verify** (after P3 lands, through `pdv ws start`; before, by setting the
  variable in `docker exec -e`)
  ```bash
  scripts/devenv-parity check --cmd manage --ws 1
  pdv ws start --ws 1 --services frontend,backend
  pdv ws exec --ws 1 -- tmux list-windows -t penpot -F '#W'
  # expected: frontend watch, backend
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
  pdv ws start --ws 1 --services frontend,backend
  pdv ws exec --ws 1 -- tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 \
    | grep -oE '\[:(main|worker|storybook)\] Build completed' | sort -u
  # expected: [:main] and [:worker] only
  ```

#### A4 — Install once (S, *live*)

Item 1.25. Today `start-tmux.sh` runs `frontend/scripts/setup` and
`exporter/scripts/setup` (`pnpm install`, Playwright's Chromium) before
any window opens, and `frontend/scripts/watch` runs `pnpm install` again
in each window that uses it.

- **Files**: `frontend/scripts/watch`,
  `docker/devenv/files/start-workspace.sh`.
- **Does**: `frontend/scripts/watch` skips its `pnpm install` when
  `PENPOT_DEVENV_WATCH_INSTALL` is `false`, which pdv sets; unset, it
  installs as today (D43). The start script runs each module's setup
  only when a selected service needs it: `frontend/scripts/setup` for `frontend` or `storybook`,
  `exporter/scripts/setup` for `exporter`, `mcp/scripts/setup` for
  `mcp`. Done on `alotor-pdv-changes` and in `devenv/pdv/settings.py`.
- **Acceptance**
  - A default start runs `pnpm install` once per module.
  - Restarting the frontend window by hand (`C-c`, then
    `./scripts/watch app`) runs no install.
  - A start by `./manage.sh run-devenv` still installs in the watch.
  - `--services backend` runs no frontend or exporter setup.
- **Verify**
  ```bash
  pdv ws start --ws 1
  pdv ws exec --ws 1 -- tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -c 'pnpm install'   # expected: 0
  ```

### Track B — Heap limits

Owns: the `JAVA_OPTS` lines of `backend/scripts/_env`,
`frontend/scripts/watch`, `exporter/scripts/watch`, and `scripts/ci`'s
test JVM options. Can ship before or after tracks A and P.

#### B1 — Limits, with the caller's winning (M, *live*)

Item 1.2b. Values from spike 0.2 (D41): 1152m for both shadow-cljs
JVMs, none for the backend, set by pdv (D42). Done: the scripts on
`alotor-pdv-changes`, the values in `devenv/pdv/settings.py`.

- **Files**: `backend/scripts/_env` (line 86), `frontend/scripts/watch`,
  `exporter/scripts/watch`, `scripts/ci`.
- **Does**: each script, when its variable is set, puts that limit
  first and whatever `JAVA_OPTS` already holds after it:
  `JAVA_OPTS="-Xmx$PENPOT_DEVENV_FRONTEND_HEAP $JAVA_OPTS"`. The JVM
  takes the last `-Xmx`, so a caller's limit wins. pdv's `ws start` and
  `ws exec` set the values unless the caller did (D42).
- **Acceptance**
  - Both shadow-cljs JVMs and a test run show the configured maximum;
    none shows a quarter of the host's memory. The backend shows its
    own only when `PENPOT_DEVENV_BACKEND_HEAP` sets one (D41). This holds
    for a start by `pdv ws start`; a start by `./manage.sh run-devenv`
    shows today's sizes on every JVM (D42).
  - With `JAVA_OPTS="-Xmx2g"` set for the session, both shadow-cljs JVMs
    show 2 GiB; the backend, whose `_env` replaces `JAVA_OPTS` as on
    develop, shows it with `PENPOT_DEVENV_BACKEND_JVM_OPTS=-Xmx2g`.
  - The agreed thresholds (D37, section 9 of `new-devenv.md`) hold on
    the reference machine: a cold start at most 15% slower (editor with
    a file open by 212 s), each limit saving at least 0.5 GiB of its
    JVM, and no `OutOfMemoryError` or `GC overhead limit exceeded` over
    the cold compile, a real export, the frontend, backend and common
    tests and a large hub import. Each default sits 50% above the
    smallest limit that passed.
- **Verify**
  ```bash
  pdv ws start --ws 1
  pdv ws exec --ws 1 -- bash -c \
    'for p in $(pgrep -f "app.main|shadow.cljs.devtools.cli"); do
       echo "$p $(/opt/jdk/bin/jcmd $p VM.flags | grep -o "MaxHeapSize=[0-9]*")"; done'

  pdv ws stop --ws 1
  JAVA_OPTS=-Xmx2g pdv ws start --ws 1      # forwarded by P2
  # same command: expected MaxHeapSize=2147483648 for each
  ```

#### B2 — Memory given back (S, *live*)

Item 1.3. The collector and flags from spike 0.3 (D44): Shenandoah for
the exporter's shadow-cljs JVM, set by pdv through
`PENPOT_DEVENV_EXPORTER_JVM_OPTS`; the frontend's stays on G1. Done on
`alotor-pdv-changes` and in `devenv/pdv/settings.py`.

- **Files**: `frontend/scripts/watch`, `exporter/scripts/watch`, each
  reading its `*_JVM_OPTS` variable only when set (D43).
- **Acceptance**: ten minutes after the cold compile, the exporter's
  shadow-cljs JVM's committed heap is within 1.5 times its used heap.
  A start by `./manage.sh run-devenv` keeps G1 on both.
- **Verify**
  ```bash
  pdv ws exec --ws 1 -- bash -c \
    'for p in $(pgrep -f shadow.cljs.devtools.cli); do /opt/jdk/bin/jcmd $p GC.heap_info | head -3; done'
  ```

### Track C — Warm start

Owns: the `clear:*` and `watch:app` scripts of `frontend/package.json`
and `exporter/package.json`, and the cache lines of the two watch
scripts. Spike 0.5 found the kept cache safe (D46); Penpot's default
stays `always` (D43), and pdv sets `auto` (D47).

#### C1 — `clean_cache` (M, *live*)

Item 1.7.

Done on `alotor-pdv-changes` and in `devenv/pdv/settings.py`, which sets
`auto` (D47).

- **Files**: `frontend/package.json`, `exporter/package.json`,
  `frontend/scripts/clear-caches`, `exporter/scripts/clear-caches`,
  `scripts/watch-cache`, `.gitignore` (`.devenv/run/`).
- **Does**: `watch:app` clears through `./scripts/clear-caches`, which
  asks `scripts/watch-cache` per cache, so any caller of `watch:app`
  clears as today when `PENPOT_DEVENV_CLEAN_CACHE` is unset (D43). `auto`
  compares a stamp in `.devenv/run/` and clears when it differs: for each
  shadow-cljs cache a hash of its module's `deps.edn` and
  `shadow-cljs.edn`, `common/deps.edn` and the lockfiles; for the
  renderer `render-wasm/_build_env` (which holds the Rust version),
  `render-wasm/Cargo.lock` and the build mode. A stamp is written, to a
  temporary name and renamed, only after its clear; `never` writes none.
- **Acceptance**
  - Default: a restart recompiles everything, as today, by `pdv ws start`
    and by `./manage.sh run-devenv`.
  - `auto`, nothing changed: a second start compiles a handful of files
    (5 of the frontend's 1293, 4 of the exporter's 374), and the editor
    opens a file in 74 s against about 165 s cold (spike 0.5; the
    backend's start, about 55 s, is most of it); a branch switch that
    changes none of the stamped files recompiles only what changed.
  - `auto`, after a change to `deps.edn` or the lockfile: cold again.
  - `--clean` clears for one start; a `./manage.sh run-devenv` start
    clears, and the harness passes for both.
- **Verify**
  ```bash
  PENPOT_DEVENV_CLEAN_CACHE=auto pdv ws start --ws 1      # forwarded by P2
  pdv ws exec --ws 1 -- tmux capture-pane -p -t 'penpot:frontend watch' -S -5000 | grep -E '\[:main\] Build completed'
  # second start: the "(N files, M compiled" figure is small
  ```

## Order and parallel work

```
task 0 ──► A1 ──► A3, A4 (either order)
P1 ──► P2 ──► P3 (needs A1) ──► P5
       │      └────► P4 (any time after P2; its rootless check in phase 3)
       └────► P6 (any time after P1)
task 0 ──► B1 ──► B2
task 0 ──► C1 (after spike 0.5)
```

P1 can start before task 0: it touches no shared file. B1 and C1 can be
written before P2 lands, but their "set from outside" checks need P2's
forwarding of `PENPOT_DEVENV_*` and `JAVA_OPTS`; until then they are
checked with `docker exec -e`.

Four streams at most: P, A, B and C. P owns pdv's repository, A the
container side of the start path, B the heap lines, C the cache lines.
Where A, B and C share a file (the two watch scripts), each edits only
its own lines, which task 0 names. No stream edits `manage.sh`.

## Done when

The phase 2 table of `new-devenv.md`, section 7. In short: the harness
passes with no `--services`, for `pdv ws start` and for `./manage.sh
run-devenv`; `pdv ws start --services frontend,backend` opens the editor with
no exporter process and no `:storybook` build; `pdv` runs from any
directory and from a workspace acts on that workspace, on checkouts
that have no `devenv/`; Andrey's
workdir setup works; each devenv command of
`manage.sh` has its `pdv` command, with the behaviour of items 1.11,
1.16, 1.20, 1.21, 1.28, 1.29 and 1.32's host side; a mixed image and
branch is refused before launch; installs run once; and, for B and C,
their own rows. All of it on rootful Docker; rootless is checked in
phase 3 (D40).

## Migration and rollback

- **`manage.sh` users: nothing to do.** `./manage.sh run-devenv` and the
  other commands keep working, unchanged; the harness checks it with
  every pull request. The image and branch changes they see are the
  ones every start gets: the heap limits, one install per module.
- **pdv users** clone pdv's repository and run its `devenv/install`
  once, with Python 3.11 on the host. pdv and `manage.sh` use the same containers, volumes, ports and
  infra, so a workspace started by one is stopped, attached or dropped by
  the other.
- **Image.** The image release comes at the end of the plan (D48).
  Until then pdv opens the selected services' windows itself, and
  after it the branch's script does (D49, D52); `pdv ws start` without it runs the
  image's start, as `manage.sh` does.
- **Volumes.** None created or changed in this phase.
- **Heap limits (B).** A developer who hits an `OutOfMemoryError` raises
  the limit for themselves with `PENPOT_DEVENV_<SERVICE>_HEAP`, or with
  an `-Xmx` in `JAVA_OPTS`, which wins over the default. Reverting B1
  restores the unlimited heaps.
- **Warm start (C).** On for pdv's starts (`auto`, D47), off for
  `manage.sh`; `--clean` or `PENPOT_DEVENV_CLEAN_CACHE=always` returns to
  today's behaviour for one start.
- **Going back.** Each task is one pull request, and reverting it
  restores the previous behaviour; the harness recording of phase 1 is
  the reference either way. Removing the launcher (`rm ~/.local/bin/pdv`)
  leaves `manage.sh` as the way in.
- **`ref/pdv`.** It keeps working, and keeps its command name. Its
  `--services`, storybook and heap workarounds stay until its maintainer
  has verified these on `develop`; a machine with both commands installs
  one under another name (D19).
