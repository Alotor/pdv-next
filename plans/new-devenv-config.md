# New devenv, phase 4B: the rest of the configuration

Execution plan for what is left of phase 4B in `new-devenv.md` (section
7, phase 4B). The design is section 5.3; the decisions are D23, D26,
D58, D60, D63 and D76 in `decisions.md`; spike 0.30 is the ground for
the flags (`measurements/2026-12-22/spike-0.30/`).

## Where 4B starts from

Most of 4B shipped as first cuts (the table in section 7): the
developer's file with `[defaults]`, `[profile.NAME]`, `[ws.N]`,
`[container]` and the heap sections; the four shipped profiles,
`--profile`, `--with` and `--without`; `pdv config`; the `flags` key
joined across layers, `config.js` taken over with its `.bak`, and
`config.env` written at `ws start`. Item 4B.6 is in pdv too: the
launcher finds the checkout from the current directory, and a wsN copy
is wsN (`test_context.py`). `[defaults] services`, the service list
without a profile, lands with this plan (C1).

What does not hold yet, against phase 4B's checks:

| Gap | Seen |
|---|---|
| A misspelt table is ignored | `[frontned]` and `[containr]` in the file: `pdv config` prints the defaults and exits 0 |
| A changed setting needs a new start | `config.env` is written only when `ws start` starts the session; `pdv svc restart backend` reuses the old heap and flags |
| The backend cannot turn off a base flag | `backend/scripts/_env` puts the incoming `PENPOT_FLAGS` before its 35 words, so `disable-backend-asserts` in a profile loses to `_env`'s `enable-backend-asserts` |
| `pdv svc ensure mcp` leaves `config.js` alone | only `ws start` adds `enable-mcp` to the line; the frontend in a running workspace never connects to the new MCP server |
| No reload hint | nothing says that open tabs keep their flags until reloaded (spike 0.30) |
| 4B.7 is not started | no `--mount`, no `mounts` key |
| `[agents] default_profile` | the profile `pdv agent` gives a new workspace is fixed to `agent` |

## Outcome

- A key or table pdv does not know, anywhere in the file, stops the
  command with the file and the name.
- `[defaults] services = ["frontend:static", "backend"]` makes plain
  `pdv ws start` start those two, as a profile would.
- Change a heap or the `flags` key, then `pdv svc restart backend` from
  the host: the backend runs with the new heap and flags, and `pdv svc
  restart frontend` rewrites `config.js` and says to reload open tabs.
- A profile's `disable-backend-asserts` turns the backend's asserts off.
- `pdv svc ensure mcp` in a running workspace adds `enable-mcp` to
  `config.js`, and says to reload.
- `pdv ws start --mount ~/notes` mounts `~/notes` at `~/mnt/notes`;
  `[container] mounts` does it for every workspace.
- `[agents] default_profile = "backend"` is the profile `pdv agent
  claude --ws new` starts with.

## Choices this plan makes (D76)

| Question | Choice | Why |
|---|---|---|
| What is a known table? | `pdv`, `defaults`, `profile`, `ws`, `container`, `frontend`, `backend`, `exporter`, `tests`, `agents`; any other is an error | the design's rule, "a misspelt key is an error, not a silent default", stops at the root today. `[pdv]` is the launcher's and is checked there |
| `[defaults] services` beside `profile`? | Either one; both is an error, as in `[ws.N]`. `[ws.N]` wins over both | the design's key table always had it; a developer who wants a list of their own should not have to name a profile for it |
| Are modes keys? | No: a mode is written in the service list (`frontend:static`), as `--services` and the shipped profiles take it. `[frontend] mode`, `[exporter] mode` and `[backend] mode` leave the key table | one place for what runs and how (D60). Two would let a list and a key disagree |
| The deployed backend's key? | `backend_uri` in `[defaults]`, a profile and `[ws.N]`, with `backend:remote` in the list, as shipped; `[backend] remote_uri` leaves the key table | it shipped that way with `--backend-uri`; the key table was not updated |
| When does a changed setting apply? | At the next start of the service, from the host: `svc start`, `restart` and `ensure` resolve the developer's file again for the workspace, with the start's recorded choices (profile, `--with`, `--without`, `-e`), rewrite `config.env`, and print the keys that changed. In the container, where the file is not visible, `config.env` is used as written | section 5.3 promised it: "a changed setting takes effect at the next start of that service". The container's settings (`memory`, `bind`, `mounts`) still need `ws start`, and `--recreate` for the ones Docker fixes at creation |
| How do configured flags beat `_env`'s base? | `backend-start` runs a copy of develop's `start-dev`, checked against `ref/penpot` like the exporter's start (D53): it sources `_env`, adds `PENPOT_DEVENV_FLAGS` (the resolved list) after `_env`'s words, then sources `_env.local`, and keeps each flag's last word alone, since the backend reads the list into a set, where order decides nothing. A branch whose `start-dev` differs runs its own, as today. `exporter-run` adds them the same way | Penpot reads flags left to right and the last wins; the order of section 5.3 puts the configuration after the devenv's base. `_env.local` is the developer's own file and keeps the last word, as today. No change to Penpot's scripts (D53) |
| What does `config.js` follow? | The resolved list, at every frontend start from the host (C2), and `enable-mcp` added at every start of the `mcp` service (D58); every rewrite prints `reload open tabs of <URI> for the new flags` | spike 0.30: the page reads the line once, at load, and `config.js` is served `no-store`, so a reload is enough |
| The worker's flags? | Documented as Penpot's: the worker does not read `config.js`, so `google-fonts-provider`, `render-wasm-dpr` and `render-wasm-info` stay at Penpot's defaults there | spike 0.30; the production image behaves the same. The fix is Penpot's |
| Mounts | As D63: `--mount HOST[:CONTAINER][:ro]`, repeatable, and `mounts` in `[container]`, `[profile.NAME].container` and `[ws.N].container`, joined in that order, the flag's last. A compose file pdv writes to the checkout's `.devenv/run/mounts.yml` and adds when the list is not empty. A running container whose mounts differ gets the `--recreate` note | D63; a generated file because the list has any length, in `.devenv/` because it is pdv's |
| `[agents] default_profile` | The profile `pdv agent` gives a workspace it starts, unless `--profile` names one; default `agent` | in section 5.3's key table; one constant today |

## Tasks

| # | Task | Where | Done when |
|---|---|---|---|
| C1 | The file: unknown tables refused; `[defaults] services` (landed with the plan); `[agents] default_profile` read and used by `pdv agent` | `config.py`, `commands/agent.py` | unit tests: a misspelt table, `[defaults]` with both keys, `[agents]` with an unknown profile, `pdv agent --ws new` with the key |
| C2 | Settings re-read at a service start from the host: resolve the file with the recorded start (`last_start`), rewrite `config.env` and, for the frontend, `config.js`; print the changed keys. Inside the container, unchanged | `services.py`, `config_env.py`, `commands/svc_*.py` | unit tests: a heap changed in the file reaches the window's environment on `svc restart`; the container side reads `config.env` only |
| C3 | Configured flags after the base: `PENPOT_DEVENV_FLAGS` in the session and `config.env`; `backend-start` runs pdv's copy of `start-dev` (`recipes.BACKEND_START`, compared with the branch's), the branch's own when it differs; `exporter-run` adds the words after `_env` | `pdv/scripts/backend-start`, `pdv/scripts/exporter-run`, `recipes.py`, `config.py` | the recipe test against `ref/penpot`; a test of the script with a stub `clojure` that prints `PENPOT_FLAGS`: a configured `disable-backend-asserts` comes after `_env`'s `enable-backend-asserts`, and `_env.local`'s words after both; live: `(contains? app.config/flags :backend-asserts)` is false over the backend's nREPL with `disable-backend-asserts` in `[ws.N]` |
| C4 | `config.js` in a running workspace: `svc start`, `ensure` and `restart` of `mcp` add `enable-mcp` (`config_js.add_words`); each rewrite prints the reload line | `services.py`, `config_js.py` | unit tests; live: after `pdv svc ensure mcp` and a reload, the page's flags have `mcp` |
| C5 | Mounts (4B.7, D63): the flag, the keys, their checks, `pdv config`'s list with each entry's source, the generated compose file, the `--recreate` note on a running container whose mounts differ, `last_start` keeping `--mount` | `config.py`, `commands/ws_start.py`, `compose.py`, `last_start.py`, `commands/config_show.py` | unit tests of every refusal in D63 and of the joined list; `devenv-parity check --cmd pdv --ws N` passes with nothing configured |
| C6 | Docs and the suite: both READMEs; section 5.3's key table (modes and `remote_uri` out, `services` and `default_profile` as shipped), phase 4B's status; the pdv skill's paragraph on `pdv config`; `scripts/devenv-system` gains a `config` step | | the suite's step passes on a free slot |

C5 changes `ws start`: the parity check passes before it is committed
(AGENTS.md).

The suite's `config` step runs with a configuration file of its own
(`XDG_CONFIG_HOME` in a temporary folder):

1. `[ws.N]` with `backend.heap = "1536m"` and
   `flags = ["disable-backend-asserts", "disable-onboarding"]`,
   `container.mounts` with a temporary folder, read-only.
2. `pdv config --ws N --json`: each value with its source.
3. `ws start --recreate --services frontend:static,backend`: the
   mount is in `docker inspect`, a write to it fails.
4. Over the backend's nREPL, `backend-asserts` is off; `jcmd` shows
   `-Xmx1536m`; `config.js` carries both words.
5. The file changed to `heap = "1g"`, then `pdv svc restart backend`:
   `jcmd` shows `-Xmx1g`.

## Checks (section 7, phase 4B)

| Check | Covered by | State |
|---|---|---|
| The keys match the flags | first cuts, unit tests | done |
| No config means no change | first cuts; C5's parity check | done; C5 keeps it |
| The file serves every checkout | the launcher's `[pdv] repo`, `test_context.py` | done |
| The config file drives the settings | C2, the suite's step 5 | done (2026-12-22) |
| Mistakes are caught | C1 | done |
| Flags follow the configuration | C3, C4, the suite's step 4 | done (2026-12-22) |
| A hand-written `config.js` survives | first cuts, unit tests | done |
| The shipped profiles run | `test_profiles.py` | done |
| The workspace follows the directory | 4B.6, `test_context.py` | done |
| Container settings apply | first cuts | done |
| Extra directories are mounted | C5, the suite's step 3 | done (2026-12-22) |
| A mount change is not lost | C5 | done: the `--recreate` note, live on ws5 |
| Mount mistakes are caught | C5 | done |

Found on the way: the backend reads `PENPOT_FLAGS` into a set, so
`backend-start` keeps each flag's last word alone (C3, D76). The
system suite runs pdv with an empty configuration of its own, since a
developer's `[defaults] services` changes what a plain start opens.

## Migration and rollback

- With no developer's file, nothing changes: no `PENPOT_DEVENV_FLAGS`,
  no mounts file, and `backend-start` passes no words of its own.
- A file with a table pdv did not read before now stops pdv. The error
  names it; renaming or removing it is the way back.
- C3 changes how the backend starts. A branch whose `start-dev` differs
  from develop's keeps its own start; `-e PENPOT_DEVENV_FLAGS=` gives
  today's order.

## Left for later

- `[serena] languages` and `lsp_heap`: clojure-lsp is a native binary
  with no limit set (section 3.1); the heap needs a measurement first.
- `[backend] db_pool`: no workspace has run out of connections; it
  waits for one that does, or for phase 4C's own databases.
- `[defaults] database`: phase 4C.
- The worker's flags: a pull request to Penpot that sends them in
  `:configure`, if someone needs a flag there.
