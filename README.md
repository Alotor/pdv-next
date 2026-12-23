# pdv-next

The repository of the new Penpot devenv, a command called **pdv**,
written in Python. It holds the plans and pdv's code, which stays here
(D39), with the devenv's changes to Penpot's watch scripts: pdv runs
copies of its own (D53). The image is the one Penpot file the plan still
changes (D48).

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
memory and no CPU. Every devenv command of `manage.sh` has its pdv
command. pdv also sizes the JVMs, installs the frontend's dependencies
once per start and keeps the compile caches, so a restart with nothing
changed opens the editor in 74 s instead of about 165 s.

Phase 3, services on demand, is closed (D69):

```
pdv svc ensure storybook     # starts the frontend and storybook, waits until both answer
pdv svc status               # every service: stopped, starting, ready or failed
pdv ws list                  # every workspace, with its services
pdv status                   # the machine at a glance, from any directory
```

Phase 4B adds shipped profiles and the developer's file:

```
pdv profiles list
pdv config --ws 1             # resolved settings and where each came from
pdv ws start --profile frontend
pdv ws start --profile agent --with serena --without mcp
pdv ws start --mount ~/notes  # also mounts ~/notes at ~/mnt/notes in the container
```

Phase 4C gives a workspace a database of its own:

```
pdv ws start --ws 2 --db own        # penpot_ws2 and bucket penpot-ws2, made empty and seeded
pdv ws start --ws 2 --db ws2_scratch   # a clean one beside it; --db own goes back
pdv db status                       # every database, its size, and who records it
pdv db verify --ws 2                # every file opened read-only with the branch's code; exit 3 on a failure
pdv db reset --ws 2                 # empty it and seed it again (asks first)
pdv db drop ws2_scratch             # remove one no workspace records, with its bucket (asks first)
pdv db psql --ws 2 -- -c 'select 1' # Penpot's scripts/psql on the workspace's database
```

The seed makes `owner@ws2.devenv` with a team and an agent user,
`agent@ws2.devenv` (password `123123`), whose access token is in the
checkout's `.devenv/agent.json` once the backend answers. A workspace on
its own database has users of its own: open it with `pdv browser --ws 2`,
since one browser profile shares its login with every workspace (D65).

Phase 4D links the copies back to the main checkout and shows the disk:

```
pdv ws start --ws new --branch origin/fix-x   # a new copy on wsN/fix-x, without your uncommitted files
git fetch ws3                                 # in the main checkout: ws3's wsN/… commits, on ws3/<branch>
pdv du                                        # each workspace by category, its home volume, the databases
pdv clean wasm-old logs --ws 3                # remove what a start rebuilds, after saying how much
pdv dedupe --all                              # share older copies' pnpm stores with the main checkout's
```

Each copy pdv makes is a git remote `wsN` of the main checkout, marked as
pdv's (`remote.wsN.pdv`); a linked slot gets none. A new copy's pnpm store
is hard-linked to the main checkout's on the host, so it costs tens of MB
instead of 1.2 GB and downloads nothing the main store has (spike 0.22).

In `~/.config/pdv/config.toml`:

```toml
[defaults]
profile = "frontend"          # plain `pdv ws start` uses this
# services = ["frontend:static", "backend"]   # or a list of its own, instead of a profile
flags = ["enable-login-with-ldap"]
backend_uri = "https://hourly.penpot.dev"   # what `backend:remote` uses without --backend-uri

[profile.shell]
services = []                 # your own profile; `pdv profiles list` shows it

[profile.hourly]
services = ["frontend", "backend:remote"]
backend_uri = "https://hourly.penpot.dev"   # `pdv ws start --profile hourly`

[container]
workdir = "~/work"            # like --workdir (ws0)
opencode_config = "~/oc"      # like --opencode-config
memory = "7g"                 # container ceiling (needs --recreate to change)
bind = "127.0.0.1"            # publish ports on loopback only
mounts = ["~/notes", "~/data:/data:ro"]   # HOST[:CONTAINER][:ro], like --mount; ~/mnt/<name> by default

[agents]
default_profile = "backend"   # the profile `pdv agent --ws new` starts with (default: agent)

# database = "own" in [defaults], a profile or [ws.N], like --db (default: shared)

[ws.1]
profile = "agent"             # overrides [defaults] for that workspace
flags = ["disable-login-with-ldap"]   # joined after [defaults] / profile
frontend.shadow_heap = "2g"   # per-workspace heap override
container.mounts = ["~/ws1-data"]     # joined after [container] mounts; a profile may set them too

[ws.3]
services = ["frontend:static", "backend:remote"]   # against [defaults] backend_uri

[frontend]
shadow_heap = "1152m"
clean_cache = "auto"          # always | auto | never

[backend]
heap = "1g"

[tests]
heap = "1536m"                # -Xmx of every test JVM
max_parallel = 2              # test JVMs at once in a container
```

A table or key pdv does not know is an error that names the file and the key.
`pdv ws start` writes the resolved flags into `config.js` and heaps / flags
into `.devenv/config.env`. A later `pdv svc start`, `restart` or `ensure`
from the host reads the file again and names what changed: a new heap or
flag reaches the service it starts, without a new `ws start`
(D76). The backend gets the flags after `_env`'s own, so a
`disable-backend-asserts` turns its asserts off. A changed `config.js`
needs a reload of open tabs, which pdv says; the web worker never reads
`config.js`, so `google-fonts-provider`, `render-wasm-dpr` and
`render-wasm-info` keep Penpot's defaults there (spike 0.30). The
container's own settings (`memory`, `bind`, `mounts`) apply at `ws start`,
and with `--recreate` once it exists.

## Layout

| Path | What it is |
|---|---|
| `plans/` | The research, design and execution plans |
| `ref/pdv/` | Submodule: [alvorithm/pdv](https://github.com/alvorithm/pdv), a colleague's wrapper around `manage.sh`, the starting point of the design; the plans call it `ref/pdv`. Reference only. |
| `ref/penpot/` | Submodule: Penpot on `develop`, for the code the devenv starts (`manage.sh`, `docker/devenv/`, `scripts/`). pdv changes none of it (D53); the image's newer git, for worktrees, is on Penpot's branch `devenv-git-backports`. |
| `devenv/` | pdv's code, tests and launcher ([`devenv/README.md`](devenv/README.md)) |
| `pdv` | Runs `devenv/`'s code without installing: `./pdv --repo ~/src/penpot help` |
| `scripts/` | pdv's scripts: the baseline script `devenv-baseline` and the parity harness `devenv-parity` |
| `measurements/` | Baseline measurements, one folder per date |

New code goes at the top level or in a subfolder.

## The plans

Start with `plans/new-devenv.md`. It is the source of truth; the other
files are split out of it and refer to its section numbers.

| File | What it holds |
|---|---|
| [`new-devenv.md`](plans/new-devenv.md) | Measurements, problems, design, user journeys, roadmap of phases 0 to 4, decisions and open questions, spikes |
| [`new-devenv-release-1.md`](plans/new-devenv-release-1.md) | Execution plan for phase 2, the first release |
| [`new-devenv-test.md`](plans/new-devenv-test.md) | Execution plan for phase 4A's `test` command (items 4A.1, 4A.2) |
| [`new-devenv-agents.md`](plans/new-devenv-agents.md) | Execution plan for the rest of phase 4A: new slots, starts for an agent, the agents' skill, `jobs`, `report` |
| [`new-devenv-browser.md`](plans/new-devenv-browser.md) | Execution plan for phase 4E's browse items: browse for agents in the container, `pdv browser` (items 4E.1, 4E.5) |
| [`new-devenv-browser-service.md`](plans/new-devenv-browser-service.md) | Execution plan for the rest of phase 4E: the headless `browser` service, its screenshot, `pdv test e2e` with its report (items 4E.2 to 4E.4) |
| [`new-devenv-config.md`](plans/new-devenv-config.md) | Execution plan for the rest of phase 4B: tables checked, settings re-read at a service start, the configured flags after `_env`'s, extra mounts (item 4B.7) |
| [`new-devenv-db.md`](plans/new-devenv-db.md) | Execution plan for phase 4C: `--db own` or a name, the seed and `agent.json`, the `db` commands, tools that follow the database |
| [`new-devenv-disk.md`](plans/new-devenv-disk.md) | Execution plan for phase 4D: a git remote per copy, `--branch`, the pnpm store linked on the host, `dedupe`, `du` and `clean` |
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

## Using pdv

pdv needs Python 3.11 or newer and Docker; it uses no Python packages.
It acts on a Penpot checkout of yours, which needs nothing added: the
code runs from this repository's `devenv/`.

### Running it

Without installing, from this repository:

```
./pdv --repo ~/src/penpot help
```

To run `pdv` from anywhere, install it. `devenv/install` links
`~/.local/bin/pdv` (or `$PDV_BIN_DIR/pdv`) to this repository's
launcher, so changes to the code apply with no reinstall:

```
devenv/install
```

### Which checkout and which workspace

pdv acts on the first checkout it finds:

1. `--repo PATH`, given before the command (`pdv --repo ~/src/penpot ws start`);
2. `PENPOT_REPO`;
3. the checkout of the current directory, from any of its subdirectories;
4. `repo` in the `[pdv]` table of `~/.config/pdv/config.toml`.

The workspace is `--ws N`, from 0 to 5. Without it, a workspace copy
(`~/.penpot/penpot_workspaces/wsN`, or a `wsN` slot linked to a
worktree) acts on its own `wsN`, and the main checkout on ws0:

```
cd ~/.penpot/penpot_workspaces/ws2
pdv ws start            # ws2
pdv ws attach           # ws2
```

Another checkout, such as a fork or a second clone, is ws0 too until
it gets a workspace of its own. `pdv ws link` gives it one: it links the
first free slot (or `N`) to the checkout, and pdv run there then acts on
that workspace, with its own container, ports and volumes. The checkout
is mounted as it is; pdv never copies or syncs over it.

```
cd ~/src/penpot-fork
pdv ws link             # [ws2] linked to ~/src/penpot-fork
pdv ws start            # ws2, on the fork
pdv ws unlink           # once stopped: the slot is free, the fork untouched
```

The copies live in `PENPOT_WORKSPACES_DIR`, the variable `manage.sh`
reads too, so both find the same copies. Unset, it is
`~/.penpot/penpot_workspaces` when that exists, and
`$XDG_DATA_HOME/penpot-devenv/workspaces` otherwise.

### Worktrees

A light task does not need a workspace of its own: a review, a small
fix, another branch's interface tried on your own data, an agent's task.
`pdv wt` makes a worktree for it inside the workspace's checkout, at
`.worktrees/NAME`: `DIR/penpot/.worktrees/NAME` for ws0, `ws1/.worktrees/NAME`
for ws1's copy. It shares that workspace's container, backend and
database, and costs no memory until it builds (D55, D57).

```
pdv wt new pr-1234 --pr 1234   # pull request 1234 as branch pr/1234
pdv wt new fix-tooltip -b fix/tooltip
pdv wt list                    # branch, size, served, uncommitted changes
pdv wt rm pr-1234              # the branch stays
```

Run them from the workspace's checkout, or a worktree of it. The
worktrees are made with relative paths, so git reads them from the host
and from the container (`~/penpot/.worktrees/NAME`), and a worktree made
in the container with plain `git worktree add .worktrees/NAME` works on
the host too. Relative paths need git 2.48 or later on both sides: the
released image has trixie's 2.47. Until the image installs git from
trixie-backports (the change is on Penpot's `devenv-git-backports`
branch), build one from that branch (`pdv image build --tag local`, then
`DEVENV_TAG=local`); `pdv wt new` refuses otherwise, and removing the
last worktree makes the repository readable by older git again.

A new worktree gets the checkout's frontend compile cache, `config.js`
and, when `render-wasm/` is the same, the renderer's output. Its
`.pnpm-store` links to the checkout's own store, so its packages are
hard links. `pdv wt new` makes git ignore `.worktrees/` through
`.git/info/exclude` when the branch does not, so a new workspace copy
leaves the worktrees behind; `pdv ws start --sync` is refused while a
copy has worktrees.

`pdv serve NAME` builds a worktree's frontend once and serves it at the
workspace's address; `--watcher` moves the frontend watch to it, for
editing; `pdv serve penpot` goes back:

```
pdv serve pr-1234                # review: about a minute the first time
pdv serve fix-tooltip --watcher  # edit: each change served in seconds
pdv serve penpot
```

A branch that changes the backend, the schema or the API needs a
workspace: a worktree runs its workspace's backend.

### Commands

| Command | What it does |
|---|---|
| `pdv ws start [--ws N \| --ws new] [--yes]` | Brings a workspace up: the image if missing, the shared infra and the test database when it runs a local backend, the container and its tmux session. Returns once the session starts, and prints the URLs. A running workspace is left as it is. It also copies pdv into the checkout's `.devenv/pdv/` and links it as the container's `pdv` (D64). `--ws new` takes the lowest slot never used (no folder, container or home volume), under `slots.lock`, after it says what the start costs and you confirm; with no terminal it starts nothing, and `--yes` answers for a script. Every start says in one line when its estimated memory is more than the host has available, and starts anyway (section 5.8, D30). |
| `pdv status [--json]` | The machine at a glance, from any directory, with no checkout needed: the shared infra, then every workspace with its state, branch and checkout. A running one also shows its address, its memory and its services by state. Exit 1 when a workspace or a service has failed (D70). |
| `pdv ws list [--json]` | Every workspace: each container, running or not, with the service rows of `pdv svc status` for the running ones, and each slot without a container as `stopped`, since `pdv ws stop` removes it. A container that exited with an error is `failed` and shows the tail of its log. |
| `pdv ws status [--ws N] [--json]` | One workspace as `ws list` shows each: the container's state and its services; when it runs, also Penpot's address and browse's relay with its state (`pdv browser`). Exit 0 when it runs with no failed service, 1 otherwise. |
| `pdv ws link [N]` | Gives the checkout pdv runs from (a fork, another clone) a workspace of its own: links the first free slot, or wsN. `ws list` shows the checkout of a linked workspace. |
| `pdv ws unlink [--ws N]` | Removes that link once the workspace is stopped; the checkout is untouched. |
| `pdv ws stop [--ws N]` | Stops a workspace and removes its container, also a stopped one; volumes are kept. The stop that leaves no running workspace with a local backend (or a test JVM) also stops the shared infra. It forgets the options the container was started with. |
| `pdv ws stop --all` | Every workspace, highest first, then the infra. |
| `pdv ws attach [--ws N]` | Attaches to the workspace's tmux session; waits up to 30 s for one still starting. |
| `pdv ws logs [--ws N]` | The container's log: the last 50 lines, then what it writes. `--tail N`, `--no-follow`. |
| `pdv ws exec [--ws N] -- COMMAND` | Runs a command in the container as `penpot`, with the image's `bashrc` (emsdk, the JDK, cargo, pnpm), in the checkout directory matching the current one. Its exit status is the command's. |
| `pdv ws drop [--ws N]`, `--all` | `ws stop`; for ws0 or `--all` it also removes the devenv image starts use (`DEVENV_TAG`'s), so the next start pulls it again; other tags, a local build among them, are kept. Volumes are kept. |
| `pdv svc status [--ws N] [--json]` | The workspace's services: `stopped` (no window), `starting`, `ready` (its readiness probe answers) or `failed` (its pane ended or went back to a shell). Each running one shows its mode, its memory, and the dependency files changed since it started, with what they need (a restart, an install); a backend that changed migrations says they apply to the shared database. A deployed backend shows its address. The header has the container's memory. |
| `pdv svc start [--ws N] NAME...` | Opens a window for each service that has none, with the commands the start script uses; returns at once. `frontend:static` and `frontend`, `exporter:run` and `exporter` switch a service between its modes, here and in `ensure` and `restart`. A backend or test JVM in a workspace without the shared infra starts it first, from the host, and creates the workspace's test database when it has none; inside the container, where pdv cannot start the infra, it says so when Postgres does not answer and names the command to run on the host. A workspace started with `backend:remote` refuses a local backend: its nginx points at the deployed one until `pdv ws start --recreate`. |
| `pdv svc ensure [--ws N] [--timeout SEC] NAME...` | Starts each service that is stopped, restarts one that failed, and waits until it is ready (default 300 s). Exit 0 ready, 3 build failed, 4 failed, 5 timeout, 130 Ctrl-C, which also stops the window; a failure prints the tail of the service's log. |
| `pdv svc stop [--ws N] NAME...` | Closes the services' windows. Stopping the frontend also stops storybook and frontend-tests; stopping one of those takes the build pdv added out of the frontend's running shadow-cljs server (a plain start's storybook build stays, as the server had it from its start). |
| `pdv svc restart [--ws N] [--clean] NAME...` | Stops the services and starts them again, with what the stop took down (storybook and frontend-tests with the frontend). `--clean` clears their compile caches first; storybook's cache is the frontend's, kept while the frontend runs. While `pdv serve --watcher` has moved the frontend watch, a frontend start goes there and storybook waits for `pdv serve penpot`. |
| `pdv svc logs [--ws N] [--since 5m] [-f] NAME` | The log of a service, from `.devenv/logs/NAME.log` in the checkout, each line with its time. Every window pdv opens has one. |
| `pdv svc fix-permissions [--ws N]` | Makes the build and cache paths writable by `penpot` again after a `docker exec` as root left them unwritable. |
| `pdv svc browser screenshot [--ws N] [URL] [--full-page] [--json]` | A PNG of the `browser` service's page, under the checkout's `.devenv/screenshots/`, and its path, address and title. With a URL (a path such as `/#/dashboard` is on the public URI), a new tab opens it, waits for its load and two seconds, and closes; without, the browser's open page. With the service down it exits 1 and names `pdv svc ensure browser` (D75). |
| `pdv serve [--ws N] [NAME] [--watcher]` | Makes nginx serve another checkout's frontend against the running backend: `penpot` (the workspace's), a worktree in its `.worktrees/`, or NAME under `~/workdir` or `~/workdir/worktrees`. It prepares and builds the checkout once first, with the renderer output, `config.js` and the compile cache copied from the workspace's checkout when they match; a checkout that does not build is not served. `--watcher` moves the frontend watch to it instead, until another checkout is served. With no NAME, what is served. Needs an image whose nginx can switch checkouts (`/etc/nginx/penpot-checkout.conf`). |
| `pdv agent CLIENT [--ws N \| --ws new] [--profile NAME] [--yes] [--bin EXE] [ARGS]` | Runs `claude`, `opencode`, `vscode` or `codex` on the host, in the workspace's checkout, wired to its MCP servers; the rest goes to the client. It writes the clients' MCP files from the workspace's ports, and starts the mcp and serena services when they are not ready. A workspace that is down is started first, with the `agent` profile and serena (`--profile` names another), and `--ws new` takes a new slot; both say what the start costs and ask, as `ws start --ws new` does. Each client gets pdv's skill (`pdv help agents`, D68, D71): Claude through `--plugin-dir`, opencode among the `instructions` of the configuration pdv hands it (`.devenv/run/opencode.json`), Codex as `-c developer_instructions`; VS Code gets a note. |
| `pdv test [--ws N] MODULE [--focus ID]... [--isolated \| --warm] [--wait] [--json]`, `pdv test e2e [--ws N] [--project P] [--grep G] [--json] [-- ARGS]` | Runs the tests of `backend`, `frontend`, `common` or `exporter` in the container, reusing what runs there. A focused backend run goes to a warm test JVM (Penpot's `backend/scripts/test-repl`), which first reloads what changed, so runs after the first take seconds; the whole backend suite runs under `scripts/run-isolated`, with a private PostgreSQL and Valkey (`--warm` and `--isolated` swap them). The frontend and the exporter compile their `:test` build on their running watcher's shadow-cljs server, or in a JVM of their own when it is down; `common` always uses its own. From a worktree it tests the worktree. One run at a time per checkout, at most `[tests] max_parallel` test JVMs per container; a busy run exits 3 unless `--wait`. Exits 0 passed, 1 failed, 2 the build or reload failed, 3 busy. `--json` adds counts and the compiler used. `e2e` runs the frontend's Playwright suite (`--project default` unless named) against the compiled frontend, ensuring the frontend in the mode it runs in, static when down; it prints each failed test with the host paths of its expected, actual and diff images, video and trace, and the HTML report's address, `http://localhost:<public HTTP port>/playwright-report/` (13450 for ws1), plain HTTP so the trace viewer works in any browser (D74, D75). |
| `pdv jobs [--ws N] [COUNT] [--json]` | The newest rows of the job table for the workspace's tenant (15 by default): when each was created, its name, status, retries and error. Through the container's `psql`, so it runs from the host and inside the container alike, on the workspace's own database when it has one; a workspace on a deployed backend is refused, its jobs being there. |
| `pdv db status [--json]`, `pdv db reset [--ws N] [--yes]`, `pdv db drop NAME [--yes]`, `pdv db verify [--ws N] [--json]`, `pdv db psql [--ws N] [-- ARGS]` | The databases of the workspaces (D78). `status` lists the shared Postgres's databases, the test ones left out, with their size, the workspaces that record each (running or not) and whether pdv made it; the unused ones pdv made are named last. `reset` drops the workspace's own database and empties its bucket, then the backend makes it again and the seed runs; it refuses the shared database. `drop` removes a database and its bucket, and refuses `penpot`, one a workspace records, one with open connections and one pdv did not make. Both ask, unless `--yes`. `verify` opens every file of the workspace's database read-only, over the backend's nREPL, and checks it against the file schema: one line per file, exit 3 when one fails. `psql` runs Penpot's `scripts/psql` on it. |
| `pdv du [--ws N \| --all] [--json]` | What each workspace takes on disk: its checkout by category (`pnpm-store`, `node_modules`, `wasm`, `caches`, `build`, `logs`, `worktrees`, `tmp`, `git`, `other`), its home volume, the shared volumes and the databases. One `du` run counts every file once, so a store file a copy shares with the main checkout counts in ws0's row (D80). |
| `pdv clean CATEGORY... (--ws N \| --all) [--yes]` | Removes what a start rebuilds or downloads again: `wasm-old` (the renderer's build folders besides `frontend/` and `exporter/`), `wasm`, `caches` (shadow-cljs, `.cpcache`, the `.lsp` and `.clj-kondo` caches), `node_modules`, `logs` (rotated logs and the backend's rolled ones), `downloads` (the home volume's cargo registry, Playwright browsers, pnpm, npm and Maven caches). It lists the folders and sizes and asks first. `wasm`, `caches`, `node_modules` and `downloads` need the workspace stopped; `.git`, `tmp/`, worktrees and any path with a tracked file are never removed. A one-shot container removes them, as root, so files the container's user wrote go too. |
| `pdv dedupe (--ws N \| --all) [--dry-run]` | Replaces the files of a copy's pnpm store that the main checkout's store holds by hard links to them, then relinks its `node_modules` to the same files, found by their content hash, so each is on disk once. A new copy gets this when pdv makes it; `--all` takes the copies pdv made, and a linked slot is done only when named (D79, D80). |
| `pdv report [--ws N]` | The checklist for a devenv bug report, with the workspace's container, tenant, database, branch and commit filled in; with the workspace down, placeholders. Always exits 0. |
| `pdv browser [--ws N] [--chrome EXE]` | Opens Chrome with a folder of pdv's own for the workspace (`browser/wsN` beside the workspaces), for an agent in the container to drive through [browse](https://github.com/anomalyco/browse) (D72, D73). The first time it installs browse at a pinned version in the container, adds it to the agents installed there (`browse install -a`; an opencode folder mounted from the host is left alone), opens the extension's Chrome Web Store page for one click on **Add to Chrome**, and pairs the extension by link. Later runs open the workspace's Penpot in that window. The window trusts the certificate the workspace serves, and only that one. The relay's port, `19990 + N`, is published on loopback by every start; a container from before needs `pdv ws start --recreate`. |
| `pdv help agents` | pdv's guidance for coding agents, as Markdown: the skills `pdv agent` hands to each client (pdv's commands, and `pr-tests`, a pull request's user tests in the browser), for an agent started another way. |
| `pdv wt new NAME [REF] [-b BRANCH] [--pr N]` | Makes a worktree at `<checkout>/.worktrees/NAME` with relative paths, after checking git 2.48 on the host and in the workspace's container or image; links the checkout's pnpm store and copies the checkout's compile cache, `config.js` and renderer output in. |
| `pdv wt list [--json]` | The worktrees: branch, the disk each adds beyond the shared pnpm store, whether the workspace's nginx serves it, uncommitted changes; links the pnpm store of those made with plain git. |
| `pdv wt rm NAME [--force]` | Removes a worktree, git-ignored files included; refused with uncommitted changes unless `--force`, and while it is served or the frontend watch runs in it. The branch stays. |
| `pdv image pull` | Fetches the devenv image, and names the workspaces whose containers still run an older one. |
| `pdv image build [--tag TAG] [--push]` | Builds the devenv image from `docker/devenv/`; `--push` builds both platforms and pushes it. |
| `pdv profiles list [--json]` | The shipped service profiles for `ws start --profile` (`full`, `frontend`, `backend`, `agent`), with services and a rough memory estimate; `backend` runs `frontend:static`. |
| `pdv config [--ws N] [--json]` | The resolved settings for a workspace and where each came from (`~/.config/pdv/config.toml`), the extra mounts and `[agents] default_profile` included. |
| `pdv help [COMMAND]` | The help of pdv or of any command. |

From `manage.sh`, each devenv command has its pdv one; the release
builds stay in `manage.sh`:

| `manage.sh` | pdv |
|---|---|
| `run-devenv` | `pdv ws start` |
| `run-devenv-agentic` | `pdv ws start --agentic` |
| `create-devenv` | none: `pdv ws start` creates what is missing |
| `attach-devenv` | `pdv ws attach` |
| `stop-devenv` | `pdv ws stop` |
| `drop-devenv` | `pdv ws drop` |
| `log-devenv` | `pdv ws logs` |
| `start-coding-agent CLIENT` | `pdv agent CLIENT` |
| `pull-devenv` | `pdv image pull` |
| `build-devenv` | `pdv image build` |
| `select-worktree NAME`, inside the container | `pdv serve NAME`, from either side, with the build first |
| `version`, `build-*-bundle`, `build-*-docker-image` | stay in `manage.sh` |

`pdv ws start` also takes:

| Flag | What it does |
|---|---|
| `--sync` | copies the live repository into wsN before starting; not on ws0, nor on a running workspace |
| `--branch REF` | a copy pdv makes (a new slot, `--ws new` or `--sync`) starts on `wsN/NAME` at REF, a commit the main checkout has (`origin/x` gives `wsN/x`, a bare commit `wsN/<sha7>`), without the main checkout's uncommitted files; not kept for later starts. `pdv agent` takes it too |
| `--attach` | attaches to the session once it is up |
| `--services LIST` | starts only these services: a comma list of the services below, or `''` for none; `front` and `back` stand for `frontend` and `backend`, here and in `pdv svc`. Storybook and frontend-tests bring the frontend, and add their builds to its running shadow-cljs server when they start. pdv opens the windows itself, as `pdv svc start` does, each running its folder's setup before the service (D52, D53). `PENPOT_DEVENV_SERVICES` in the environment selects the same way. A service may carry its mode: `frontend:static` builds the frontend once and serves it with no watch, `exporter:run` runs the exporter with no watch (below); a profile's or `config.toml`'s list takes the same words. A start with a selection also opens the `status` window |
| `--no-services` | starts no service: the container and a shell, as `--services ''` |
| `--profile NAME` | starts the services of a shipped profile (`pdv profiles list`); not combined with `--services` |
| `--with LIST`, `--without LIST` | add or drop services from `--profile` (comma-separated) |
| `--backend-uri URL` | uses a deployed backend, such as `https://hourly.penpot.dev`: the container's nginx sends the API to URL, and neither the backend nor the shared infra starts. Cookies are scoped by host, not port, so open such a workspace in a browser profile of its own (D65). Needs a selection without a local `backend`; `backend:remote` in `--services` says so (`--services frontend,backend:remote`). Without the flag, `backend:remote` takes `backend_uri` from `config.toml`: `[ws.N]`, then the profile in use, then `[defaults]`; a list in `config.toml` or a profile may name `backend:remote` too |
| `--agentic` | adds the mcp and serena services and writes the MCP configs; needs `frontend/resources/public/js/config.js` |
| `--serena-context CTX` | Serena's context (default `desktop-app`) |
| `--opencode-config DIR` | mounts DIR as the container's opencode configuration |
| `--workdir DIR` | ws0 only: mounts DIR at `~/workdir`; DIR/penpot must be the checkout pdv acts on |
| `--mount HOST[:CONTAINER][:ro]` | also mounts a host directory, at `~/mnt/<name>` unless CONTAINER says where (relative to `/home/penpot`); repeatable, joined after `mounts` in `config.toml`; not on or under `~/penpot`, `~/workdir` or `~/.config/opencode`. Applied when the container is created: a running one whose mounts differ is told to use `--recreate` (D63) |
| `--db shared\|own\|NAME` | the backend's database and bucket: `shared` (`penpot`, the default), `own` (`penpot_wsN`), or a name (3 to 40 of `a-z`, `0-9`, `_`), made empty on the first start by pdv's backend start, then seeded into `.devenv/agent.json`. `database` in `config.toml` does the same. On a running workspace it moves the backend there and restarts it (D78) |
| `--gpu` | gives the container the host's NVIDIA GPU |
| `--git-user-name`, `--git-user-email` | git identity inside the container (default: the host's) |
| `-e KEY=VAL` | a variable for the session; repeatable |
| `--fresh` | takes only this start's options, none of those the container was started with |
| `--recreate` | removes the container first, running or not; volumes are kept, and so are the options it was started with (`--services`, `--no-services`, `--profile`, `--with`, `--without`, `--agentic`, `--backend-uri`, `--workdir`, `--opencode-config`, `--gpu`, `--mount`, `--db`, `--serena-context`, `-e`) unless given again |
| `--clean`, `--no-clean` | clears the compile caches (the frontend's and the exporter's shadow-cljs caches, the renderer's build), or keeps them, for the windows this start opens; a later `svc start`, `restart` or `ensure` goes back to the session's mode. Without either, pdv keeps them unless a dependency file changed |

The services are:

| Service | Window | What runs |
|---|---|---|
| `frontend` | `frontend watch` | the shadow-cljs watch of the app and the worker; a plain start also builds storybook from the start, as develop's watch does |
| `frontend:static` | `frontend static` | the frontend built once (renderer when missing, assets, `shadow-cljs compile main worker`, libraries), which nginx then serves; no frontend process is left, and the service is ready when the build is done. A plain `frontend` (`svc start`, `ensure`, or storybook's need) brings the watch back; `svc restart frontend` keeps the mode it runs in. Storybook and frontend-tests need the watch |
| `storybook` | `frontend storybook` | the `:storybook` build, added to the frontend's running shadow-cljs server (no second JVM), and the storybook server; needs `frontend` |
| `exporter` | `exporter` | the exporter's watch, and the exporter once compiled |
| `exporter:run` | `exporter run` | the exporter compiled once, then node alone: no shadow-cljs JVM. A plain `exporter` brings the watch back. A branch whose exporter start differs from develop's is refused before the running exporter stops |
| `backend` | `backend` | the backend, through `backend/scripts/start-dev` |
| `mcp` | `mcp` | Penpot's MCP server |
| `serena` | `serena` | Serena, with `--serena-context` |
| `media-processor` | `media-processor` | the media processor in development mode |
| `wasm` | `wasm` | the renderer's watch, `render-wasm/watch frontend` |
| `plugins` | `plugins` | the plugins runtime's watch |
| `frontend-tests` | `frontend-tests` | the `:test` build, added to the frontend's running shadow-cljs server, and its tests, run again whenever it compiles; needs `frontend` |
| `testjvm` | `testjvm` | the warm backend test JVM, on nREPL port 6067, the one `backend/scripts/test-repl` uses, with `enable-backend-asserts` and `[tests] heap`; ready when its port answers. `pdv test backend --focus` starts it when it is down. A JVM `test-repl` started by itself does not show; starting the service replaces it |
| `browser` | `browser` | a headless Chrome (the image's Chrome for Testing) for agents nobody watches: on `127.0.0.1:9222` in the container, where Penpot's Playwright MCP entry looks, and published on the host's loopback at `9223 + 10000·N` for `chrome://inspect` (D74, D75). It draws Penpot in software, opens the public URI (Caddy also serves that port inside while it runs), trusts the workspace's certificate by its key, and keeps its profile in the home volume. 0.5 GiB idle, about 2 GiB with a Penpot file open; ready when `/json/version` answers |

pdv writes these in a checkout's `.devenv/`, beside the files Penpot
commits there, and ignores each in `.devenv/.gitignore`:

| Entry | What it is |
|---|---|
| `bin/` | pdv's scripts, which the service windows run, and `pdv`, the command inside the container (`/usr/local/bin/pdv` links to it) |
| `pdv/` | the copy of pdv's code `bin/pdv` runs: the host's, as of the last start (D64) |
| `config.env` | the settings the last start resolved: flags, heaps, caches, the workspace's name, a deployed backend |
| `logs/` | one log per service, timestamped: `pdv svc logs NAME` |
| `locks/` | the locks that keep two starts of one service apart |
| `run/` | stamps: each service's dependency files at its start, which `pdv svc status` compares, and the compile caches' inputs; the last `pdv test e2e`'s HTML report (`playwright-report/`, which nginx serves at `/playwright-report/`) and its JSON (`playwright.json`) |
| `screenshots/` | the pictures of `pdv svc browser screenshot` |

In tmux, prefix S opens the `status` window (`pdv svc status`, refreshed
while it is shown) and prefix A the service menu: pick a service, then
start, stop, restart, ensure or its logs.

A start without `--services` opens today's windows: the first four,
and mcp and serena with `--agentic`. The others start only when
named, with `--services` or `pdv svc start`.

Any `PENPOT_DEVENV_*` variable set in your shell reaches the session
too. pdv's own watch scripts read them, installed at each start in the
checkout's `.devenv/bin/`; they run while the branch's watch recipe is
develop's, and a branch whose recipe differs runs its own
`./scripts/watch` without them, which pdv says in one line (D53). The
start-up variables are:

| Variable | What it sets |
|---|---|
| `PENPOT_DEVENV_SERVICES` | the services, as `--services` does |
| `PENPOT_DEVENV_FRONTEND_HEAP`, `PENPOT_DEVENV_EXPORTER_HEAP` | the `-Xmx` of the two shadow-cljs JVMs, such as `2g`; empty, no limit. pdv sets `1152m` when your shell does not set them |
| `PENPOT_DEVENV_BACKEND_HEAP` | the `-Xmx` of the backend; pdv sets 2g (D67), and an empty value means none |
| `PENPOT_DEVENV_BACKEND_JVM_OPTS` | more options for the backend JVM, in `JDK_JAVA_OPTIONS`, so an option `_env` also sets wins. pdv sets none |
| `PENPOT_DEVENV_TEST_HEAP` | the `-Xmx` of every JVM `pdv test` starts, the warm one included, and of `pdv ws exec -- scripts/ci …`, in `JDK_JAVA_OPTIONS`; pdv sets `1536m` |
| `PENPOT_DEVENV_TEST_MAX_PARALLEL` | how many test JVMs `pdv test` runs at once in a container, `[tests] max_parallel`; 2 when unset |
| `PENPOT_DEVENV_CLEAN_CACHE` | `always`, `auto` or `never`: whether the watches clear their compile caches at start. pdv sets `auto`: kept unless a dependency file changed since the last clear (stamps in `.devenv/run/`); `./manage.sh run-devenv` clears every time |
| `PENPOT_DEVENV_WATCH_INSTALL` | `false` makes the frontend watch skip its `pnpm install`; pdv sets `false`, since the start has just installed. After a dependency change, run `./scripts/setup` in `frontend/` |
| `PENPOT_DEVENV_FRONTEND_JVM_OPTS`, `PENPOT_DEVENV_EXPORTER_JVM_OPTS` | more options for the two shadow-cljs JVMs, such as a collector; pdv sets Shenandoah on the exporter's, which then gives its idle heap back |
| `PENPOT_DEVENV_WASM_BUILD` | the renderer's build, the same three values in both scripts: `true` builds it, `auto` builds it only when its output is missing, `false` never builds it. The frontend watch defaults to `true`, as develop; `pdv serve`'s build defaults to `auto`, and copies the output from the workspace's checkout when `render-wasm/` is the same. pdv sets none |

pdv passes these to `ws start`, `ws exec` and `test`. `./manage.sh run-devenv`
reads none of them, and starts as before. A new session also loads
`~/.tmux.conf.local` from the container's home, for your own tmux
settings.

A mistyped command or flag stops with the closest name
and exit status 2, and acts on nothing.

A wsN with no copy yet gets one: `.git` and the working files, with
uncommitted and untracked ones, never git-ignored files, so a copy
starts cold (D30). The copy goes on the branch `wsN/<branch>`. A slot
linked to a worktree is never synced.

When the checkout has `docker/devenv/docker-compose.nrepl.yml`, the
backend's nREPL is published on `127.0.0.1`, port 6064 for ws0 and
6064 + 10000·N for wsN.

A workspace whose container is still there, stopped or recreated with
`--recreate`, starts with the options it was started with, each one
unless given again; a start that names its services by any of
`--services`, `--no-services`, `--profile`, `--with` or `--without`
takes none of the kept selection, nor a kept `--backend-uri`, which goes
with it. `--fresh` takes none of them at all. A line names the kept
options before anything else is checked. pdv keeps them in
`~/.local/state/pdv/<container>.json`, with the container's id, so
another container of that name (`manage.sh`'s) does not inherit them.
`pdv ws stop` removes the container and forgets them; the next start
takes only its own options.

`ws start` also repairs what would stop a start:

- a container whose network was removed is recreated, volumes kept;
- a missing `frontend/resources/public/js/config.js` is written from
  `PENPOT_FLAGS` (with `enable-mcp` under `--agentic`); an existing one
  is left alone, except that a start with the mcp service adds
  `enable-mcp` to its flags line, keeping the words it has; `flags` in
  `config.toml` make pdv manage the line, with a `.bak` of the old file;
- the shared infra is never recreated while it runs, so the other
  workspaces keep their database connections; only a service that
  cannot start again, because its mounted files or its network are gone,
  is recreated;
- one line says when the container runs an older image than the local
  one, or the local image is behind the registry (checked at most every
  12 hours);
- on rootless Docker, the container's `penpot` is given write access to
  the mounted tree with ACLs, before the container starts (item 1.17).
  It needs `setfacl` on the host. On rootful Docker nothing is written.
  The rootless path is not checked yet: it needs a rootless machine, in
  phase 5 (D40, D67).

pdv and `manage.sh` give the same containers, so either can stop or
attach to what the other started.

### Not written yet

- **The image.** One image with every phase's changes is built and
  released at the end of the plan (D48). pdv opens the windows itself,
  as `pdv svc start` does, before and after it (D52, D53).
  The shared cache volume (D45) waits for that image.
- **The rootless checks** (D40) run in phase 5, on a rootless machine (D67).
- **`manage.sh` pointing to pdv** (item 3.9), and Penpot's own devenv
  documents with it, come in phase 5, after the image (D62, D66).

Inside the container `pdv` is on the `PATH` (D64): `pdv svc`, `pdv
serve`, `pdv wt`, `pdv test`, `pdv jobs` and `pdv report` work there, on the container's own workspace (named
from `.devenv/config.env`; `--ws` is ignored, with a note), and `pdv
ws`, `pdv image` and `pdv agent` refuse, since they need the host's
Docker.

## Contributing

`AGENTS.md` has the working rules for people and agents: how decisions
are recorded, how changes in `ref/pdv` enter the plan, and the terms the
plans use.
