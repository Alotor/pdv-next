# New devenv: designs kept for later

Designs split out of `new-devenv.md`. None is on its roadmap. Each is
kept here, as it was written, so it can become a proposal of its own
when someone needs it. Section numbers refer to `new-devenv.md` unless
they are in this file, and milestone names (M3, M4, …) are those of the
earlier single plan.

| Design | Why it waits | Pick it up when |
|---|---|---|
| Remote control: `--remote`, `tunnel`, `pdv ws list --all` (section 1) | a shorter way to type `ssh host 'pdv …'` and `ssh -L`, which work without it | someone works on a remote machine daily |
| Status widget: bar script and web dashboard (section 2) | `pdv ws list` and `pdv svc status` answer the same questions on demand | `pdv ws list` is not enough to keep an eye on several workspaces |
| Scratch checkouts and the 64-database Valkey (section 3) | the incident behind it, worktrees under `ws1/tmp/` breaking Serena, is fixed by item 1.12 | Serena's fix proves insufficient, or agents keep building checkouts inside workspaces |
| Branch-change automation: status loop, `on_change`, `pdv svc apply` (section 4) | replaced by the warning `pdv svc status` gives on demand (section 5.6) | the warning is not enough |
| Extras (section 5) | conveniences over something that already works | someone wants one |
| Seed sets: a database filled from a repository of `.penpot` files (section 6) | the fixtures live in a private repository; the default seed and `db clone` cover users, tokens and realistic data | a public set of fixtures exists, or several developers need the same data |

## 1. Remote control

*Extra, as a whole.* Everything in this section is a shorter way to
type `ssh host 'pdv …'` and `ssh -L`, which work without it.
The one part that is not an extra is the `bind` setting, which ships
with the configuration in M2.

**The case for it.** From the meeting with Andrey Antukh on
2026-12-11. For heavy parallel work, with several agents and
workspaces at once, the laptop is the limit: two workspaces compiling
at the same time already use it up. Andrey's answer is a rented
or dedicated server, 64 GB for roughly 50 to 100 € a month, which
costs less over three years than a bigger laptop and has more cores.
He already works that way for his own projects: one opencode client
connected to opencode servers on several machines, local and remote,
with the sessions of each in one place, also from his phone. browse
(`new-devenv.md`, section 5.13) completes it: an agent on the remote
machine drives the developer's browser on the laptop, with the
developer's logins. A local pdv that controls a remote one is the same
idea for the devenv, and it is what this section designs.

**Transport: SSH.** The CLI is the whole interface, so remote control is
running the same command on the other machine.

```toml
[remote.devbox]
host = "alotor@devbox"
path = "/home/alotor/penpot"
```

```
pdv --remote devbox run --ws 1 --profile agent
pdv --remote devbox svc ensure storybook --ws 1
pdv --remote devbox ps --json
pdv --remote devbox attach --ws 1
```

`--remote NAME` runs `ssh HOST 'pdv --repo PATH …'`, with a
terminal for `attach` and for `approve` and `deny`. Every command works, JSON passes through,
and authentication and encryption are SSH's. `pdv ws list --all` also asks each
configured remote over one shared connection per host, so the widget
lists local and remote workspaces together.

No HTTP API: it would add a network service with its own authentication
to a tool that controls containers.

**Reaching the services: tunnels.** Penpot in the devenv expects to be
opened at `https://localhost:<port>`: the public URI, the Caddy site name
and the certificate are all for `localhost`.

```
pdv --remote devbox tunnel --ws 1
```

opens `ssh -N -L` for that workspace's ports (app, storybook, MCP, Serena,
browser debugging, browse's relay) and prints the URLs. With the relay
forwarded, the browse extension on the laptop connects to
`localhost` and an agent on the remote drives the laptop's browser.
browse does not encrypt that link itself, so it goes through the
tunnel, or through Tailscale or WireGuard, never the open network.
`https://localhost:13449` then
works locally as for a local workspace. An agent on the laptop reaches
the workspace through the gateway, which opens the tunnel when it binds.
Limit: a remote workspace and a local one with the same number
want the same local ports, so they cannot both be open. Use different
numbers.

**Requirements.** The remote needs what any host needs: Docker and
Python 3.11 or newer for pdv.

**Code.** The remote has its own checkout as its ws0. Code arrives by git
or by working on the remote directly. The CLI does not sync source between
machines.

**Port binding.** `[container] bind = "127.0.0.1"` restricts every
published port to loopback. The default stays all interfaces, as today.
On a remote host, loopback plus tunnels means nothing is open but SSH.

### Journey: working on a remote machine

A stronger machine does the heavy work; the laptop keeps the editor and
the browser. The `--remote` and `tunnel` commands are extras (section
5.12): the same steps work typed as `ssh`.

```toml
[remote.devbox]
host = "alotor@devbox"
path = "/home/alotor/penpot"
```

1. `pdv --remote devbox run --ws 3 --profile agent`. On
   the remote, `bind = "127.0.0.1"` keeps its ports closed to the network.
2. `pdv --remote devbox tunnel --ws 3`. The application opens at
   `https://localhost:33449` on the laptop. An agent on the laptop
   binds to that workspace through the gateway; an agent on the remote
   drives the laptop's browser through browse's forwarded relay.
3. Visual tests there:
   `pdv --remote devbox test e2e --project default`. A failure
   prints a report URL that opens through the tunnel, with image diffs,
   the video and the step-by-step trace.
4. `pdv ws list --all` puts the remote's workspaces in the same bar as the local
   ones.

Cost on the laptop: none beyond the browser. From: M7.

## 2. Status widget

The design had a status loop writing `.devenv/state.json` in every
container, read by a bar script and a dashboard. The roadmap computes
status on demand instead (section 5.5), so a widget would poll
`pdv ws list --json`.

**Widget.** A thin UI over `pdv ws list --json`; actions call `pdv svc`.

| Option | Notes |
|---|---|
| Bar script (first) | `pdv ws list --format waybar` prints what a waybar custom module expects (text, tooltip, class); clicks call `pdv svc`, and a click on a request opens its confirmation in a terminal (section 5.8). The same "script prints text" pattern covers SwiftBar/xbar on macOS and Argos on GNOME, one small formatter each. |
| Web dashboard (extra) | `pdv dashboard` serves one page on localhost from a small built-in web server. Works on every OS and through a tunnel; has room for logs, screenshots and test reports. It shows requests but does not answer them: an agent could call its address. |
| Native tray app | Needs a GUI toolkit and one build per desktop. Not planned. |

## 3. Scratch checkouts

**Scratch: a disposable checkout.** For "run the tests of another commit
without disturbing my working tree". The journey at the end of this section shows it in use.

```
pdv scratch create <commit-or-branch> [--modules backend,common]
pdv test backend --in <id> [--focus NS]
pdv scratch list
pdv scratch rm <id>
pdv scratch flush [--older-than 2d]
```

- **What it is:** a plain export of the commit
  (`git archive <ref> [paths]`). It has no `.git`, no container, no ports
  and no services; tests run in the workspace's container.
- **Where it lives: outside the repository.** On the host under
  `~/.penpot/penpot_scratch/wsN/<id>`, mounted in the container at
  `/home/penpot/scratch/<id>`. Anything placed inside the workspace is
  found by the tools that scan it, gitignored or not: that is what broke
  Serena in ws1 (section 3.1). Outside the project root, a scratch is
  invisible to the language servers, to linters and to searches.
  `scratch path <id>` prints the path for the side that asks.
- **Why an export and not a git worktree:** a worktree records absolute
  paths, and the same directory has different paths on the host and in the
  container. A worktree created on one side is broken on the other, and
  agents work on both. An export has no such link. The cost: no commits
  from inside a scratch. Work that should be kept belongs in a workspace,
  or in a `pdv wt` worktree in workdir mode, whose relative paths hold on
  both sides (D53). A scratch stays the lighter choice for a test run in
  any workspace: 15 MB for backend and common, against a full checkout.
- **Minimum code:** `--modules` exports only the listed modules plus what
  they depend on (backend → common; frontend → common, render-wasm,
  plugins runtime). Backend plus common is about 15 MB; the full tree is
  312 MB.
- **Dependencies** come from the shared caches (section 5.11): seconds
  for backend and common. A frontend scratch still installs its
  `node_modules` (about 600 MB) unless the shared pnpm store can
  hard-link them, and it reuses the workspace's wasm build when its
  `render-wasm` tree is identical.
- **Isolation:** each scratch has its own test database, named from its
  id, and its own Valkey number, handed out when it is created and
  freed by `scratch rm`. Valkey has 16 numbers by default and the
  workspaces hold twelve (0–5 at run time, 6–11 for their tests), which
  would leave four for every scratch on the machine. So the infra's
  Valkey starts with `--databases 64`, and `scratch create` stops with
  a message when no number is free.
- **Cleanup:** nothing expires by itself. `scratch rm` removes one;
  `scratch flush` removes all, or with `--older-than` only old ones.
  `scratch list` and `du` show size and age.

Its milestone item and checks:

| # | Change |
|---|---|
| 4.3 | `scratch create / list / rm / flush / path`, outside the repository (a new mount); `test --in`; the infra's Valkey started with `--databases 64` |

| What | How to check |
|---|---|
| A scratch is small, separate and invisible | `scratch create HEAD~1 --modules backend,common` makes a directory outside the repository of about 15 MB; `test backend --in <id>` uses its own database; the workspace's language servers and linters list no file from it; it works when created from the host and from the container |
| `flush` clears them | `scratch flush` removes every scratch of the workspace with its test databases, and frees their Valkey numbers; six scratches at once each get a number of their own |

If it is picked up: the Valkey numbers are shared by every workspace on
the machine, so the allocator needs a host-wide registry under
`~/.penpot/` with a `flock` lock, not per-workspace state.

### Journey: testing other commits without leaving your branch

You are on `feature-x` in ws0 with half-finished edits. The frontend
watcher is warm and the REPL holds state you set up by hand. A backend
test fails, and the questions that follow are all about *other* commits.
A scratch answers each one without touching the working tree.

**One scratch: is the failure mine?**

```
pdv scratch create develop --modules backend,common
pdv test backend --in s1 --focus backend-tests.rpc-file-test
```

1. The first command exports `develop` (backend and common only, about
   15 MB) outside the repository and prints its id, here `s1`. It takes
   seconds: the dependencies are already in the shared caches.
2. The second runs the test there, in the workspace's container, against
   a test database that belongs to `s1`.
3. It passes on `develop`, so the failure is yours. Nothing moved
   meanwhile: no stash, no branch switch, no recompile, the REPL and the
   editor's open files are as they were.

**Several scratches: which commit broke it?**

The branch has twelve commits. Three scratches cut the search to a
quarter in one round:

```
pdv scratch create feature-x~9 --modules backend,common   # s2
pdv scratch create feature-x~6 --modules backend,common   # s3
pdv scratch create feature-x~3 --modules backend,common   # s4
pdv test backend --in s2 --focus backend-tests.rpc-file-test
pdv test backend --in s3 --focus backend-tests.rpc-file-test
pdv test backend --in s4 --focus backend-tests.rpc-file-test
```

4. Each scratch has its own test database and Valkey number, so the three
   runs cannot disturb each other or the tests of the working tree.
5. By default they queue: one test JVM at a time per container. With
   `max_parallel = 3` under `[tests]` they run at once, each JVM held to
   the test heap limit, so three runs cost at most three times 1.5 GiB
   and not three times a quarter of the machine.
6. `s2` and `s3` pass, `s4` fails: the commit is one of three. A second
   round, or reading three diffs, finds it.

**A scratch as a place to try something**

7. The fix has to go to the release branch too. Before cherry-picking,
   try it there:

   ```
   pdv scratch create staging-2.19.x --modules backend,common   # s5
   git diff develop...feature-x -- backend common \
     | patch -p1 -d "$(pdv scratch path s5)"
   pdv test backend --in s5
   ```

   A scratch is a plain directory, so it can be edited. It has no git,
   so nothing done in it is kept: once the answer is yes, the real
   cherry-pick happens in a workspace.

**The agent in ws1 does the same**

8. It needs "before" and "after" for its own change:
   `scratch create HEAD~1`, `test backend --in <id>`, compare with the
   run in its workspace. It does this instead of `git worktree add
   tmp/…`, which is what it does today.

**At the end**

9. `pdv scratch list` shows the five with commit, size and age.
   `pdv scratch flush` removes them and their test databases.

Against what happens today, with the figures measured in ws1 (section
3.4):

| | Today | With scratches |
|---|---|---|
| Your working tree | stash, switch branch, run, switch back, pop; or a second clone | untouched |
| Watchers and REPL | recompile on the way out and again on the way back | nothing notices |
| Size of each extra copy | 0.3–1.8 GB, an agent's worktree with its own `node_modules` | about 15 MB for backend and common |
| Test data | every copy shares one test database | one per scratch |
| Language servers and searches | index the copies; in ws1 that stopped Serena | never see them |
| Cleanup | none; the copy of 5 November was still there six days later | listed with size and age, removed with one command |

Cost: a test run in a scratch starts its own JVM, so it pays the JVM
start that the warm test JVM of the workspace avoids, and holds up to
1.5 GiB while it runs. A scratch that includes the frontend is heavier:
it installs its own `node_modules` (about 600 MB) unless the shared pnpm
store can link them, and it reuses the workspace's wasm build only when
the renderer's code is the same. From: M4; M1 for the shared caches that
make creating one take seconds.

## 4. Branch-change automation

**Detection.** The status loop compares the current commit and branch
with the last ones it saw. That catches every way HEAD moves — switch,
pull, rebase, reset — from the host or the container. It waits until the
tree is settled: no rebase, merge or cherry-pick in progress and HEAD
unchanged for a few seconds (the checks `assert-clean-git-state` does
today). Without the wait, an interactive rebase would act once per commit.

Git hooks (`post-checkout`, `post-merge`) are the alternative. They must
be installed in every clone, they miss `reset`, and they run on whichever
side called git.

**Rules.** The loop lists the files that differ between the old and new
commit and matches them against the registry:

| Changed | Action |
|---|---|
| ClojureScript, SCSS, templates, translations | none: the watchers pick them up |
| the same, when the frontend is in `static` mode | recompile the frontend once |
| `frontend/deps.edn`, `common/deps.edn`, `shadow-cljs.edn` | restart frontend |
| a module's `package.json` or `pnpm-lock.yaml` | `pnpm install`, then restart that module's service |
| `backend/**`, `common/src/**` (Clojure), `backend/scripts/_env` | restart backend |
| `backend/deps.edn` | also restart `testjvm` |
| `render-wasm/**` | rebuild the wasm, unless the `wasm` service is running |
| `plugins/libs/plugins-runtime/**` | rebuild the runtime once, unless the `plugins` service is running |
| exporter dependencies | restart exporter |
| `docker/devenv/**` | warn only: the container or image needs rebuilding |

The rebuilds and installs in this table are one-offs (section 5.4), so
each has a log, a result and an alert like any other. Only running
daemons are restarted. The loop also watches the
modification time of the few trigger files, so editing `deps.edn` by hand
raises the same action.

**Policy**, per service:

| `on_change` | Behaviour |
|---|---|
| `off` | as today |
| `notify` (default) | the action appears under `pending` in the status and as an alert; `pdv svc apply` runs it |
| `apply` | the action runs automatically |

`[defaults]` sets it for all services; a service section overrides it; a
workspace section overrides both:

```toml
[defaults]
on_change = "notify"

# Restart the backend by itself when a branch change touches it.
[backend]
on_change = "apply"

[ws.1]
frontend.on_change = "apply"
```

- `apply` acts only when the change affects that service. A switch between
  two branches with identical backend code restarts nothing.
- It waits for the settled tree, so a rebase restarts once, at the end.
- Each automatic action is recorded in the status and the service log
  ("restarted: main → fix-x, 14 backend files changed").

Limit: this handles processes, not data. A branch that adds a database
migration applies it to the shared database, and switching back does not
undo it. When the diff touches the migrations and the workspace uses the
shared database, the notice says so and points at `database = "clone"`
(section 5.14).

Two problems to solve first if it is picked up: the trigger files are
only dependency and environment files (`deps.edn`, `package.json`,
`pnpm-lock.yaml`, `_env`), never source trees, or every save restarts
the backend and breaks REPL-driven work; and git inside the container
fails in a workspace slot linked to a git worktree (section 5.11), so
the detection must handle an unreadable `.git` without errors.

## 5. Extras

- **Idle stop.** `pdv svc ensure storybook --ttl 30m` stops the service when
  nothing asked for it in that time. It also suits `testjvm`, which
  otherwise runs until stopped.
- **`wasm = "prebuilt"`.** For workspaces that do not touch
  `render-wasm`: copy the built artifacts from ws0 when the
  `render-wasm` tree is identical. Saves 5 GB and the 65 s build.
- **Switching backends in a running workspace.** `pdv svc ensure backend`
  starts the local backend, and the shared infra if it is down, and
  points nginx at it; `pdv svc stop backend` points it back at the deployed
  one. The session does not carry over: each backend has its own users.
  Without it, the same switch is a restart with another service list.
- **`db snapshot NAME` and `db restore NAME`.** Save and restore named
  states of a workspace's own database.
- **`pdv ws list --all`**: also lists the workspaces of every configured remote
  (section 1).

## 6. Seed sets

*From `ref/pdv`'s seed profiles (`new-devenv.md`, section 5.16). Called seed
sets here, because a profile in the devenv is a set of services.*

A seed set fills a database the devenv created, `own` or a named one,
with realistic data. It is one file in a fixture repository that lists:

- `users`: email, full name, an optional password, and `agent: true`
  for the account that gets an access token;
- `teams`: members and their roles;
- `bundles`: `.penpot` files to import, each a path in the fixture
  repository or a pinned source such as
  `git+https://github.com/<owner>/<repo>@<rev>#<path>`, with a team and
  a project;
- `generators`: programs in the repository that create files no export
  can carry;
- `keep_going`: try every item, record each failure, and exit 3 for a
  database that is seeded and usable;
- `force_db_reset`: see below.

`ref/pdv` writes the sets in YAML, which Babashka reads natively.
`pdv` is Python with the standard library only (D20), which reads TOML
and JSON but not YAML, so the sets here use one of those, and a set
written for `ref/pdv` is converted once.

**How it works**

- `--seed NAME`, or a `seed` key in the configuration, names the set.
  It never applies to `shared`.
- The default seed's engine (`new-devenv.md`, section 5.14) imports each
  item with Penpot's own commands and records it with its hash, so a
  second run imports nothing.
- **A changed set warns.** An input hash covers the set's text, every
  staged file and every remote source. When it differs from the one the
  last seed recorded, `pdv svc status` and `db status` say so and name
  `db reset`. Nothing is dropped (principle 6).
- **`force_db_reset: true` asks for the rebuild.** A changed set then
  drops the database, empties the bucket, recreates both and seeds
  again before the backend starts, as `ref/pdv` does for every profile. The
  key is how the developer asks, for sets whose database holds nothing
  but the seed: an agent's fixtures, a test run. A rebuild and not a
  merge, because an import assigns new file ids and a merge would leave
  both copies. The key, like `keep_going`, stays out of the hash.
- **`bundle save`** exports a project, libraries included, into the
  fixture repository and prints the `git add` and `git commit` commands.
  It never commits.
- **Remote sources** resolve through GitHub's trees API, 60 calls an
  hour without `GITHUB_TOKEN`: one call per repository and revision.
- **Heap.** Some hub files need a 2 GiB backend to import. That is the
  `heap` of `[backend]` in the configuration, not a key of the set.

**Why it waits.** `ref/pdv`'s fixture repository is private, so Penpot cannot
depend on it, and the default seed already gives a person and an agent
their accounts. `db clone` will give realistic data for a migration.
This becomes a proposal once a public set of fixtures exists, or several
developers need the same data in their workspaces.
