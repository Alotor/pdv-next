# New devenv, phase 4C: databases of their own

Execution plan for phase 4C in `new-devenv.md` (section 7, phase 4C).
The design is section 5.14, with the sessions of section 5.15. The
decisions are D9, D65, D77 and D78 in `decisions.md`. Spike 0.23 is the
ground for all of it (`measurements/2026-12-22/spike-0.23/`).

## Where 4C starts from

Every workspace uses the shared `penpot` database and bucket. Nothing in
pdv knows another one:

| Gap | Seen |
|---|---|
| No way to choose the database | `PENPOT_DATABASE_URI` and `PENPOT_OBJECTS_STORAGE_S3_BUCKET` come from `docker/devenv/defaults.env`, through the compose file, the same for every workspace; spike 0.23 needed a hand-written `_env.local` |
| Nobody to log in as | an empty database has no profile, and an agent has no token unless someone makes one by hand |
| Tools look at `penpot` | `pdv jobs` reads the container's `PENPOT_DATABASE_URI`; Penpot's `scripts/psql` opens `penpot` unless `PENPOT_DB_NAME` or `--db` says otherwise |
| No `db` command | creating, listing, emptying, checking and removing a database are all by hand, as in the spike |
| One session cookie | two workspaces in one browser profile share `localhost`'s `auth-token` (problem 48). With two databases that means two users, and each login undoes the other's |

What the spike settled (D77):
- The two variables are all the backend needs.
- `_env` does not set either of them, so a value given to the backend's
  process wins over the compose file's. `_env.local` still comes after.
- The backend applies its migrations to an empty database and leaves a
  `devenv_meta` table alone. `setup_s3_bucket` makes the bucket.
- The seed runs over the backend's nREPL, with Penpot's own functions.
- `db verify`'s read-only open writes nothing.

## Outcome

- `pdv ws start --ws 2 --db own` runs ws2's backend on `penpot_ws2` and
  bucket `penpot-ws2`, made empty on the first start.
- Once the backend answers, the seed has made `owner@ws2.devenv` with a
  team, and an agent user whose token is in `.devenv/agent.json`. The
  token works from the host and from the container.
- `database = "own"` in `[ws.2]`, a profile or `[defaults]` does the
  same with no flag.
- `--db ws2_scratch` gives a clean database beside it, and `--db own`
  goes back to the first, unchanged.
- `--db` on a running workspace moves it to that database and restarts
  its backend.
- `pdv db status`, `db reset`, `db drop NAME`, `db verify` and
  `db psql` cover the rest.
- `pdv jobs`, `pdv report`, `pdv svc status` and the container's
  `scripts/psql` follow the workspace's database.
- `pdv ws start` on a database of its own says to open the workspace with
  `pdv browser --ws N`, whose Chrome folder keeps its own cookies.

## Choices this plan makes (D78)

| Question | Choice | Why |
|---|---|---|
| How does the backend get the database? | pdv adds `PENPOT_DATABASE_URI`, `PENPOT_OBJECTS_STORAGE_S3_BUCKET` and `PENPOT_DB_NAME` to the workspace's tmux session (`set-environment -g`) and to `config.env`, from one recorded name, `PENPOT_DEVENV_DATABASE`. For `shared`, it sets nothing at all | Windows inherit the session's environment, and `_env` sets neither variable. So it reaches the backend on develop's `start-dev`, on a branch's own (`backend-start --branch`), and on `testjvm`'s neighbours unchanged. No recreate of the container, which a compose value would need. `_env.local` keeps the last word. Nothing set for `shared` keeps the parity harness's workspace as recorded |
| Where is the choice made? | `--db shared\|own\|NAME` on `pdv ws start` and on `pdv agent` (passed to the start it makes). A `database` key in `[defaults]`, `[profile.NAME]` and `[ws.N]`; the flag wins, then `[ws.N]`, then the profile, then `[defaults]`. `last_start` keeps `--db`. `pdv config` shows the value and its source | the layers of section 5.3 (D76 left `[defaults] database` for this phase). `last_start` lets `--recreate` and the refresh at a service start (D76) keep it |
| Names | `own` is `penpot_wsN`. A given name is `[a-z0-9_]`, 3 to 40 characters, starting with a letter and not ending in `_`. Refused: `penpot`, `postgres`, `template0`, `template1`, `penpot_nexus`, `penpot_test` and any `penpot_test_*`. The bucket is the name with `_` written `-` | section 5.14, plus the limits of an S3 bucket name (at least 3 characters, no `-` at either end) |
| Who creates the database? | `backend-start`, in the container, before the backend: when `PENPOT_DEVENV_DATABASE` is set and the database is missing, pdv's script `db-ensure` runs `CREATE DATABASE` and fills `devenv_meta` (`workspace`, `created_at`, `created_by` = `pdv`, `pdv_version`). The bucket stays `setup_s3_bucket`'s job | it then holds for every start: `ws start`, `pdv svc start` from either side, a restart after a crash. It uses the container's `psql` and credentials, as `pdv jobs` does, so rootless Docker needs nothing more |
| When does the seed run? | `backend-start` launches `db-seed` in the background before it execs the JVM. `db-seed` waits for `/readyz`, then evaluates pdv's `seed.clj` over the nREPL, and writes `.devenv/agent.json` (mode `0600`). It runs when `agent.json` is missing or names another database; `db reset` removes the file. Otherwise it exits at once. It retries the nREPL, which opens a moment after `/readyz` answers, and records `seeded_at` in `devenv_meta`. It logs to `.devenv/run/db-seed.log` | the seed needs the running backend, and nothing on the host waits for it. A token cannot be read back, so a workspace that comes to a database seeded elsewhere mints its own. A second run changes nothing but the token (spike 0.23) |
| The seed | `seed.clj`, from the spike: owner and agent profiles with onboarding done, password `123123`, the team `wsN` (or the database's name, `_` written `-`) with the agent as editor, and a token named after the workspace's tenant (`devenv-wsN`), replaced on each run, so two workspaces on one database keep theirs. As shipped it calls develop's functions directly; a branch where they differ fails the seed, which says so in `.devenv/run/db-seed.log` | `ref/pdv`'s seed is the model (section 5.14). The richer seed sets stay in `new-devenv-later.md` |
| `agent.json` | `{"uri", "container_uri": "https://localhost:3449", "email", "password", "token", "database"}`. `uri` is the host-facing address, the container's `PENPOT_PUBLIC_URI`, which every start already sets; `owner` and `team` come too | section 5.14; the same place as `.devenv/mcp/`, and ignored by git through `.devenv/` |
| `--db` on a running workspace | When the recorded database differs, `ws start` records the new one, updates the session and `config.env` as the refresh does (D76), and restarts the backend, printing `[wsN] database: shared -> penpot_ws2; restarting the backend`. The same for a change of the `database` key, at the next `svc start` or `restart` of the backend | switching is the point of `--db NAME`. A change that waits for a stop would be lost on a long-running workspace |
| `db status` | One row per database on the shared server: name, size, which workspaces record it (from each workspace's `config.env`, running or not), whether it is pdv's (`devenv_meta`), its creator and date. Test databases, templates and `postgres` are left out. `--json` | what `du` and the unused list of section 5.14 need |
| `db reset [--ws N]` | Refuses `shared`. Asks, unless `--yes`. Stops the backend, drops the database, empties the bucket, then starts the backend: `db-ensure` and the seed run as on a first start | "empty the workspace's current database and seed it again" (section 5.14). The drop needs no connections, hence the stop |
| `db drop NAME` | Asks, unless `--yes`. Refuses `penpot`, a database any workspace records, one with open connections (`pg_stat_activity`), and one without `devenv_meta` (not pdv's: made by hand, as `penpot_ws3_lazy_tokens` is). Removes the database and the bucket | nothing is dropped by accident (section 5.14, principle 6) |
| `db verify [--ws N]` | `verify.clj` from the spike, over the running backend's nREPL: one row per file (project, name, id, `passed` or `failed` with the schema paths), exit 3 when any file fails. The backend must be running; otherwise the error names `pdv svc ensure backend`. `--json` | D9. The backend's own code and connection are the branch's, so nothing is compiled twice |
| `scripts/psql` and `db psql` | `PENPOT_DB_NAME` in the session makes Penpot's own `scripts/psql` open the workspace's database, with no change to the script (D53). `pdv db psql [--ws N] [ARGS…]` runs it in the container from the host | item 4C.3 without a Penpot pull request: the script already reads the variable |
| Sessions (4C.4) | D65 holds: one browser profile per workspace, which `pdv browser --ws N` already gives (4E.5). `ws start` and `svc status` on a database of its own print `[wsN] has users of its own: open it with pdv browser --ws N; one browser profile shares its session with every workspace`. `wsN.localhost` waits, as D65 says, until profiles prove a burden | 4E.5 made the profile one command. A host name per workspace is an image change and changes every URL (D65) |
| `db clone` | Not in this plan | section 5.14: after `own` has shipped. Spike 0.23 tried its method (D77) |

## Tasks

| # | Task | Where | Done when |
|---|---|---|---|
| D1 | The choice: `--db` on `ws start` and `agent`, the `database` key in three layers, the name rules, `last_start`'s `db`, `pdv config`'s row. The session and `config.env` get the four variables when the database is not `shared`; the refresh treats `PENPOT_DATABASE_URI`, `PENPOT_OBJECTS_STORAGE_S3_BUCKET` and `PENPOT_DB_NAME` as refreshed keys and unsets them on a return to `shared` | `config.py`, `commands/ws_start.py`, `commands/agent.py`, `last_start.py`, `refresh.py`, `commands/config_show.py` | unit tests: each refused name; the layers' order; the variables for `own` and a name, none for `shared`; a switch back to `shared` unsets them; `devenv-parity check --cmd pdv --ws N` passes with nothing configured |
| D2 | Creation: `db-ensure` (create when missing, `devenv_meta`), called by `backend-start` on both of its paths | `pdv/scripts/db-ensure`, `pdv/scripts/backend-start`, `recipes.py` | a test of `backend-start` with a stub `psql` and `clojure`: `db-ensure` runs before the JVM only when `PENPOT_DEVENV_DATABASE` is set; the recipe test against `ref/penpot` still passes; live: a first `--db own` start gives `penpot_wsN` with 181 or more migrations and `devenv_meta` |
| D3 | The seed: `seed.clj`, `db-seed` (wait, seed when needed, write `agent.json`), launched by `backend-start` | `pdv/scripts/db-seed`, `pdv/scripts/seed.clj`, `pdv/scripts/backend-start` | unit tests of `db-seed`'s decision (seeded, `agent.json` missing, another database); live: the token in `agent.json` answers `get-profile` from the host and from the container; a backend restart leaves `agent.json` unchanged |
| D4 | A running workspace: `--db` that differs, and a changed `database` key at a backend start, update the record and restart the backend | `commands/ws_start.py`, `refresh.py`, `services.py` | unit tests; live: `--db ws5_scratch` then `--db own` on a running ws5: the first file made is in `penpot_ws5` again, the second database untouched |
| D5 | `pdv db status`, `reset`, `drop`, `verify`, `psql` | `commands/db_*.py`, `pdv/scripts/verify.clj`, `cli.py` | unit tests of every refusal, the confirmation and `--yes`, and the rows; live: `db verify` with a file spoiled on purpose exits 3 and names it, twice; `db drop` of a scratch database removes the database and the bucket |
| D6 | Tools follow: `jobs` and `report` read `PENPOT_DEVENV_DATABASE` (from `config.env`) before the container's `PENPOT_DATABASE_URI`; `report` names the database; `svc status`'s migration line points at `--db own` only for `shared`; the session note of 4C.4 in `ws start` and `svc status`; `ws drop` prints the databases the slot recorded, and keeps them | `commands/jobs.py`, `report.py`, `commands/svc_status.py`, `commands/ws_start.py`, `commands/ws_drop.py` | unit tests; live: after a save in a ws5 on its own database, `pdv jobs --ws 5` shows it |
| D7 | Docs, the skill and the suite: both READMEs; section 5.14 and phase 4C's status; the skill's paragraph on `--db own` and `agent.json` for an agent that changes data; `scripts/devenv-system` gains a `db` step | | the suite's step passes on a free slot |

D1 and D4 change `ws start`: the parity check passes before each is
committed (AGENTS.md).

The suite's `db` step, on its slot N, with its own empty configuration:

1. `ws start --ws N --db own --services backend`, waiting for `agent.json`:
   `get-profile` with its token gives the agent user.
2. `create-file` through the token; `pdv db verify --ws N` passes it.
3. `ws start --ws N --db pdv_suite_scratch`: the file is not there.
   `--db own` again: it is.
4. `pdv db status --json` lists both databases, with N against `own`.
   `db drop pdv_suite_scratch --yes` removes it.
5. `pdv db reset --ws N --yes`: the file is gone, `agent.json` has a new
   token that works.
6. `scripts/psql -c 'select current_database()'` through `pdv ws exec`
   gives `penpot_wsN`; `pdv db psql --ws N` gives the same.
7. Cleanup: `ws stop`, then `db drop penpot_wsN --yes` after `--db
   shared` has been recorded on the slot.

## Checks (section 7, phase 4C)

| Check | Covered by | State |
|---|---|---|
| An empty database is usable | D2, D3, the suite's step 1 | done (2026-12-22): the token answers from the host and the container |
| A named database sits beside `own` | D1, D4, the suite's steps 3 and 4 | done (2026-12-22) |
| `db verify` judges files | D5 | done (2026-12-22): a file broken on purpose failed twice with its schema path, exit 3 |
| `psql` reaches it | D1's `PENPOT_DB_NAME`, the suite's step 6 | done (2026-12-22): in tmux windows, through `pdv ws exec` and `pdv db psql` |
| Sessions do not collide | D6's note, with `pdv browser` for two workspaces, by hand | open: the note ships; the check by hand, logged in to two workspaces at once, waits for a session with the developer |
| Data is never dropped by accident | D5's refusals; `ws stop` and `ws drop` keep every database | done: unit tests of every refusal |
| Migrations stay where they ran | D2: a ws5 on `own` applies its migrations there; `penpot`'s `migrations` table unchanged (count before and after) | done (2026-12-22): `penpot_ws5` got 181, `penpot` kept its 185 |

## Migration and rollback

- With no `--db` and no `database` key, nothing changes: no variable is
  set, `db-ensure` and `db-seed` do not run, and the parity check
  covers it.
- A workspace on its own database goes back with `--db shared`. Its
  database stays, listed by `db status`, until `db drop`.
- An `_env.local` that sets the variables, as in the spike, still wins
  over pdv's.

## Left for later

- `db clone`: after `own` has shipped (section 5.14, D77).
- `wsN.localhost`: if profiles per workspace prove a burden (D65), in
  the image release.
- Seed sets from `.penpot` files (`new-devenv-later.md`, section 6).
- `du`'s database column waits for 4D's `du`; `db status` gives the
  sizes until then.
- `[backend] db_pool`: still without a need.
