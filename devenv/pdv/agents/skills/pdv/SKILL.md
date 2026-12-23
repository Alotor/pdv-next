---
name: pdv
description: Work in a Penpot devenv workspace that pdv runs. Covers starting, stopping and checking a service (backend, frontend, exporter, storybook and the others), reading a service's log, running the tests of backend, frontend, common or exporter, running a command inside the container, making a worktree for a side task, serving another checkout's frontend, checking that background jobs ran, and filing a devenv bug. Use it before starting a JVM, a watcher or a test run of your own, before calling docker, and when a task needs the running Penpot.
---

# Working in a Penpot workspace that pdv runs

A workspace (`ws0`, `ws1`, …) is one devenv: a checkout, a container
`penpot-devenv-wsN-main`, its ports, and a tmux session with one window
per service. pdv runs the services; you ask pdv. `pdv <command> --help`
lists each command's options and exit statuses, so this skill holds
only what to reach for and what to avoid.

On the host, the commands act on the workspace of the checkout you run
them from; `--ws N` names another. Inside the container, `pdv svc`,
`pdv test`, `pdv wt`, `pdv serve`, `pdv jobs` and `pdv report` act on
that container's workspace, and the `ws` commands, `pdv status` and
`pdv agent` are refused: they need Docker, which only the host has.

## Never

- Start a JVM, a shadow-cljs watcher, `clojure -M…`, `pnpm run watch…`
  or a test runner of your own. The workspace already runs them, or pdv
  starts them on demand, and each extra JVM takes 1 to 8 GiB.
- Call `docker exec`, `docker compose` or `docker rm`. A bare `docker
  exec` runs as root and leaves files the `penpot` user cannot write;
  removing a container by hand loses what pdv records about it.
- Make a git worktree, clone or copy of the repository inside the
  checkout by hand. Use `pdv wt new`.
- Call `(app.main/restart)` in the backend. Restart the process.
- Stop or restart a service another session is using without saying so.

## Services

```sh
pdv svc status                 # every service: stopped, starting, ready or failed; --json for a script
pdv svc ensure backend         # start it when it is not running, and wait until it answers
pdv svc logs backend --since 10m
pdv svc restart frontend       # a full process restart; --clean also clears its compile cache
pdv svc stop storybook
```

`pdv svc ensure NAME` is the one call to make before you use a service.
It returns at once when the service is ready, and its exit status says
what happened: 0 ready, 3 the build failed (the log tail shows the
compile error; fix it and ensure again), 4 the service failed, 5 it
timed out. `pdv svc status` also names the dependency files changed
since a service started: restart it to take them.

A change a reload cannot reach (a new dependency, a config value read at
start, a component of `app.system`) needs `pdv svc restart backend`.

Penpot's flags and the heaps come from the developer's
`~/.config/pdv/config.toml`; `pdv config` shows them and where each came
from. A `config.js` line ending in `// pdv:managed` is pdv's: do not edit
it. The backend takes new flags at `pdv svc restart backend`; the page
takes them at a reload, after pdv says `config.js` changed.

## Tests

```sh
pdv test backend --focus backend-tests.rpc-team-test     # warm test JVM, reloads what changed
pdv test backend --focus backend-tests.rpc-team-test/test-create-team
pdv test frontend --focus frontend-tests.logic.groups-test
pdv test common
pdv test backend                                          # the whole suite, isolated: takes minutes
pdv test e2e --grep "text editor"                         # the frontend's Playwright suite
```

`pdv test` is the one way to run these modules' tests. It reuses
what runs: the warm test JVM for a focused backend run, the frontend's
running shadow-cljs server for the frontend's tests. Read the exit
status: 0 passed, 1 a test failed or none matched, 2 the build or the
reload failed, 3 busy (another run in this checkout; `--wait` waits).
`--json` adds the counts. `pdv test e2e` runs the frontend's Playwright
suite against the compiled frontend (`--project`, default `default`;
`--grep`; more after `--`); for each failed test it prints the paths of
its expected, actual and diff images, which you can open, and the HTML
report's address for the developer. The other modules of `scripts/ci` (`mcp`,
`plugins`, `library`, `render-wasm`, `media-processor`) run with `pdv
ws exec -- scripts/ci --test MODULE` from the host.

## A command in the container

```sh
pdv ws exec -- pnpm --dir frontend run lint:clj
pdv ws exec -- scripts/ci --test mcp
```

From the host, `pdv ws exec` runs the command as `penpot`, in the
directory that matches yours. Inside the container, run it directly.
When a build fails on a file it cannot write, `pdv svc fix-permissions`
repairs the build and cache folders.

## A side task in a worktree

```sh
pdv wt new fix-tooltip -b fix-tooltip      # <checkout>/.worktrees/fix-tooltip, on a new branch
pdv serve fix-tooltip                      # the workspace serves its frontend, built once
pdv serve fix-tooltip --watcher            # and rebuilds on change, with the workspace's watcher
pdv serve penpot                           # back to the workspace's own checkout
pdv wt rm fix-tooltip
```

A worktree shares the workspace's backend and database. Run `pdv test`
from inside the worktree to test its code. A task that changes the
backend, the database schema or the API needs a workspace of its own:
ask the developer for one (`pdv ws start --ws new`, on the host, with
`--branch REF` to start it on a branch).

In a workspace copy (ws1 and up), commit on the branch pdv made, named
`wsN/<branch>`, or on a new branch under `wsN/`: the developer fetches
those into the main checkout with `git fetch wsN`, and a branch with
another name stays behind.

## The database

A workspace uses the shared `penpot` database unless it has its own.
For a task that changes data (seeding, bulk edits, deletes, a branch
with a migration), ask for a workspace on its own database:
`pdv ws start --ws N --db own`, or `pdv agent CLIENT --ws new --db own`.
Its seed makes an agent user whose login and access token are in
`.devenv/agent.json`: use that token (`Authorization: Token …`) for the
API, `container_uri` from inside the container. `pdv db verify` opens
every file with this branch's code and names the ones that fail;
`pdv db psql -- -c '…'` queries the workspace's database. Never run
`pdv db reset` or `pdv db drop` without the developer's go-ahead.

## Background jobs

```sh
pdv jobs           # the newest rows of the job table for this workspace
pdv jobs 40
```

A save that seems to vanish leaves a `process-webhook-event` row that
reaches `completed` seconds later; a failed job carries its error.

## Penpot in the browser

The workspace's Chrome window is the developer's, set up by `pdv browser`
on the host; an agent in the container drives it with browse's tools.
`pdv ws status` (host) shows Penpot's address and whether a browser is
paired. Do not install or pair browse yourself: when no browser is
connected, ask the developer to run `pdv browser`. To test a pull request
as a user would, follow the `pr-tests` skill (also in `pdv help agents`).

When nobody watches, or no developer's browser is paired, the workspace
has a headless Chrome of its own: the `browser` service, off by default
(`pdv svc ensure browser`; it costs 0.5 to 2 GiB). In the container it
answers at `http://127.0.0.1:9222`, the endpoint Penpot's Playwright MCP
entry names; open Penpot at `$PENPOT_PUBLIC_URI` there.

```sh
pdv svc browser screenshot /                 # a page on the public URI, as a PNG; prints its path
pdv svc browser screenshot                   # the browser's open page
```

## Something is broken

- `pdv status` (host) shows every workspace and the shared infra.
- `pdv svc status` and `pdv svc logs NAME` show a service's state and
  why it failed.
- `pdv report` prints the checklist for a devenv bug report, with this
  workspace's names filled in. Paste it to the developer, or follow it.
- A full disk: `pdv du` (host) shows what each workspace takes. Suggest
  `pdv clean CATEGORY --ws N` to the developer rather than deleting
  build folders yourself.
