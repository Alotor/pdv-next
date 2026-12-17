# New devenv, phase 4A: the `test` command

Execution plan for items 4A.1 and 4A.2 of `new-devenv.md` (section 7,
phase 4A). The design is section 5.7, *Tests*; section numbers below
refer to `new-devenv.md`. The decision is D59 in `decisions.md`.

## Outcome

A developer or an agent runs `pdv test <module> [--focus ID]` from the
host or from inside the container, for `backend`, `frontend`, `common`
or `exporter`, and gets the tests' result and an exit status that says
what happened. No run starts a JVM the workspace already has:

- `test backend --focus NS` runs in a warm test JVM, which reloads the
  namespaces that changed since the last run: the second run starts in
  seconds.
- `test frontend` and `test exporter` compile their `:test` build on the
  module's running shadow-cljs server when its watcher is up.
- `test backend` with no focus runs the whole suite under Penpot's
  `scripts/run-isolated`, with its own PostgreSQL and Valkey.
- Runs do not pile up: one per checkout, and at most `max_parallel` test
  JVMs per container.

## What it builds on

Everything below is Penpot's and is used as it is (D53: pdv changes
nothing in it).

| Piece | What it gives |
|---|---|
| `backend/scripts/test-repl` | the warm JVM on nREPL port 6067, started on demand, with `enable-backend-asserts`; `test`, `eval`, `start`, `stop`, `status`; a lock (`/tmp/penpot-test-repl-6067.lock`) that every caller of the JVM takes |
| `backend/dev/user.clj` | `user/run-tests!`, which throws when a test fails, so the nREPL client exits 1 |
| `scripts/run-isolated` | a run with private PostgreSQL and Valkey (problem 58), what `scripts/ci --test --isolated backend` uses |
| `scripts/nrepl-eval.mjs` | the nREPL client: evaluates code on a port, exits non-zero on an error |
| the three `:test` builds | `frontend`, `common`, `exporter`; each runner takes `--focus NS` or `--focus NS/var` and exits 1 on a failure |
| `clojure -M:dev:test` | kaocha, for `backend` (whole suite) and `common`'s Clojure tests; takes `--focus` |

`test-repl` loads every namespace when its JVM starts and never again,
so a second run after an edit would test the old code. pdv sends the
refresh and the run as one evaluation, inside `test-repl`'s lock:
`(clojure.tools.namespace.repl/refresh)` then `(user/run-tests! …)`.
A refresh that fails is a compile error (exit 2), not a test failure.

## The command

```
pdv test [--ws N] MODULE [--focus ID ...] [--isolated | --warm] [--wait] [--json] [--postgres-version N]
```

| Module | Compiles with | Runs |
|---|---|---|
| `backend --focus` | the warm JVM (`test-repl`) | in it, after the refresh |
| `backend` | — | `scripts/run-isolated run -- clojure -M:dev:test`, in a JVM of its own |
| `frontend` | its running shadow-cljs server (nREPL 3447, `shadow.cljs.devtools.api/compile :test`) when the frontend watch runs in this checkout; otherwise `clojure -M:dev:shadow-cljs compile test` | `node target/tests/test.js [--focus]` |
| `exporter` | its running server, over the port in `exporter/.shadow-cljs/nrepl.port`, when the exporter watches; otherwise a JVM of its own; `build:wasm` first when the renderer's output is missing | `node target/tests/test.js [--focus]`, with `PENPOT_SECRET_KEY` as `package.json` sets it |
| `common` | always a JVM of its own | `clojure -M:dev:test [--focus]`, then the `:test` build and `node target/tests/test.js [--focus]`, as `scripts/ci` does |

- `--isolated` runs a focused backend run under `run-isolated` too;
  `--warm` runs a whole backend suite in the warm JVM. The defaults are
  section 5.7's.
- Before a compile, the module's `target/tests/test.js` is removed, so
  a compile that did not happen cannot pass on stale output.
- A JVM `test` starts gets `-Xmx` from `[tests] heap`
  (`PENPOT_DEVENV_TEST_HEAP`), through `JDK_JAVA_OPTIONS`, as `ws exec`
  does for `scripts/ci`.
- `PENPOT_FLAGS` gets `enable-backend-asserts` for every backend run.
- It runs where `pdv svc` runs: from the host through `docker exec` as
  `penpot`, inside the container locally. In a worktree it tests the
  worktree (section 5.11): the module's directory under the checkout pdv
  was run from, with that checkout's own servers only.

**Exit statuses**

| Status | Meaning |
|---|---|
| 0 | every test passed |
| 1 | a test failed, or the focus matched no test |
| 2 | the build or the reload failed, or the JVM could not start |
| 3 | busy: another run holds the checkout's lock, or every slot is taken (without `--wait`) |
| 64 | bad usage |
| 130 | interrupted |

**Locks.** A run holds `.devenv/locks/test.lock` in its checkout
(`flock`, inherited by nothing it starts in the background), and a JVM
it starts holds one of `max_parallel` slot files in
`/tmp/penpot-devenv/test-slots/` in the container. A busy answer names
the holder: its pid, module and how long it has run. `--wait` waits
instead. A killed run frees both. The warm JVM is not counted: it is
one per container and `test-repl`'s own lock serializes it.

`[tests] max_parallel` joins `[tests] heap` in `config.toml`
(`PENPOT_DEVENV_TEST_MAX_PARALLEL`, default 2).

**Output.** The runner's own output, as it comes. With `--json`, one
object at the end: module, focus, status, the counts the runner printed
(`tests`, `pass`, `fail`, `error`), seconds, and the compiler (`warm`,
`server` or `jvm`).

## Tasks

| # | Task | Done when |
|---|---|---|
| T1 | `pdv test` with the dispatch above, the exit statuses and the heap; unit tests with the fake runner | each module's command lines and statuses are tested; the help page exists |
| T2 | The warm backend path: one evaluation with the refresh, inside `test-repl`'s lock | live: a second focused run after an edit tests the edited code; a refresh error exits 2 |
| T3 | The frontend and exporter on their running servers | live: during `test frontend` with the watcher up, the number of Java processes does not change |
| T4 | Locks and slots, `--wait`, `max_parallel` | unit tests for busy, wait and a killed holder; live: two runs at once get one "busy" |
| T5 | `--json` | the object's keys are tested |
| T6 | The warm JVM as the `testjvm` service: a tmux window running the JVM `test-repl` would start, with its arguments, so `test-repl` uses it and `test-repl stop` stops it; ready when port 6067 answers; `pdv test` ensures it for a warm run in the workspace's checkout | `svc status` lists it; `svc stop testjvm` leaves no JVM; `svc ensure` replaces one `test-repl` started by itself |
| T7 | Docs: README rows, the agent guidance of section 5.7 in `pdv agent`'s instructions; `scripts/devenv-system` gains a `tests` step | the suite's step passes on ws5 |

## Checks (section 7, phase 4A)

| What | How |
|---|---|
| Backend tests reuse a warm JVM | `test backend --focus <ns>` twice: the second starts running within a few seconds; a failing test exits 1 with a readable result; a failing `assert` in backend code fails the test |
| Edits are seen | change a backend namespace between two focused runs: the second runs the new code |
| Full backend runs are isolated | `test backend` while a transaction is held open in the workspace's test database: the suite passes; afterwards no private PostgreSQL or Valkey is left |
| Frontend tests start no JVM | during `test frontend`, with the watcher up, the number of Java processes does not change |
| Each module's tests are its own | for `frontend`, `common` and `exporter`, with `target/tests` removed and one test made to fail: `test <module>` compiles, fails and names the test |
| Runs do not pile up | a second `test` in the same checkout gets "busy" (exit 3); the test JVMs never pass `max_parallel`; a killed run leaves no lock |

## Left for later

- `scripts/ci` calling `pdv test` (section 5.7): a Penpot change, once
  `pdv` is in the container (section 8, open).
- `ref/pdv`'s `testjvm` extras beyond the reload: the per-run deadline,
  `cancel`, the restart check when `deps.edn` changes, the idle exit. The
  stale-dependency warning (item 3.6) covers the restart for every
  service.
- `test e2e` (section 5.13, phase 4E).
