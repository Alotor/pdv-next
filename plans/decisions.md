# Decision log

One entry per decision, newest last, with the reasons and the options
left out. It records why; the current state of the devenv design is the
*Decided* table in section 8 of `new-devenv.md`, which a design decision
also updates.

Decisions taken before this log started are in that table, with their
reasons in the sections it points to.

An entry is never edited to change what was decided. A decision that
replaces it is a new entry, and the old one gets a line
`Superseded by D<n>.`

Entry format:

```
## D<n>. <the decision, as a short sentence>

Date: YYYY-MM-DD. Where: <files and sections it changed>.

<What was decided.>

**Why.** <The reasons.>

**Left out.** <The alternatives, and why each was not taken.>
```

## D1. A working repository, pdv-next, until the work moves into Penpot

Date: 2026-11-19. Where: this repository, `AGENTS.md`.

The plans and the new code live in `pdv-next`. Penpot and
pdv are submodules under `ref/`, for reference only. The new code sits
at the top level, or in a subfolder, without copying Penpot's layout.
The result goes into Penpot as pull requests, and this repository is
left behind.

**Why.** One place for the plans and the code while they change
together, without a branch in Penpot before there is something to
review.

**Left out.** Mirroring Penpot's paths (`scripts/devenv/`, `manage.sh`)
so the move is a copy: not needed yet.

## D2. The project is called pdv; the repository pdv-next

Date: 2026-11-19. Where: the repository folder, `AGENTS.md`.

**Why.** pdv is the name the work already has. The repository needs
another name because `ref/pdv` is the colleague's repository.

**Left out.** `poc-pdv` (this is more than a proof of concept), `pdv-seed`,
`pdv-lab`, `pdv-hub`. New project names (`kiln`, `oven`, `tapa`, `olla`)
were dropped in favour of keeping pdv.

## D4. pdv's changes are proposals, judged by the plan's principles

Date: 2026-11-19. Where: `new-devenv.md`, sections 5.16 and 8.

A change in `ref/pdv` enters the plan when it is a net improvement.
When it contradicts the plan, the principles of section 5.1 decide which
side wins, and the entry says which principle. The plan read pdv at
`65c10e3` and then at `0ca38d7`.

**Why.** pdv is the starting point (section 5.16), but it serves one
developer's daily work; the plan serves everyone's default.

## D5. Databases: per workspace by default, with a name when one is not enough

Date: 2026-11-19. Where: `new-devenv.md`, sections 5.14, 5.17, 6.9, phase
4C, section 8.

`shared` stays the default. `own` is `penpot_wsN`, empty and seeded.
`--db NAME` uses or creates a database of that name, for a clean
database beside `own`. `db clone --ws N --as NAME`, after 4C, copies the
data the workspace uses now, for testing a migration on realistic data
with the original untouched.

**Why.** The workspace is the plan's unit (principle 1 keeps `shared`
the default). A name lets scratch work and migration tests have their
own data without a new workspace, and lets pdv pass its own names.

**Left out.** pdv's default of a database per worktree, named after the
worktree directory: two directories with the same name would share one,
and it changes the default for everyone.

## D6. No database is dropped without being asked

Date: 2026-11-19. Where: `new-devenv.md`, section 5.14, phase 4C.

A database outlives `stop-devenv` and a switch to another one. `db status`
and `du` list the unused ones; only `db drop` removes one, and only
`db reset` empties one.

**Why.** Principle 6.

**Left out.** pdv's sweep, which drops the database and bucket of a
worktree that is gone.

## D7. A changed seed set warns; `force_db_reset` asks for the rebuild

Date: 2026-11-19. Where: `new-devenv-later.md`, section 6;
`new-devenv.md`, section 8.

When a seed set's input hash differs from the last seed, `svc status`
and `db status` say so and name `db reset`. A set with
`force_db_reset: true` is rebuilt before the backend starts.

**Why.** Principle 6 by default; the key is the developer's ask, for
sets whose database holds nothing but the seed.

**Left out.** pdv's rebuild on every change, which loses whatever was
created after the seed.

## D8. The default seed runs over the backend's nREPL, from pdv's engine

Date: 2026-11-19. Where: `new-devenv.md`, section 5.14, item 4C.2.

An owner with a team and an agent user with a token, created by a
helper evaluated over nREPL (port 6064), starting from pdv's
`share/seed.clj`. The agent's credentials go to `.devenv/agent.json`,
mode `0600`, ignored by git.

**Why.** pdv's engine works today. `.devenv/` already holds the
per-workspace files for agents.

**Left out.** A token command in `backend/scripts/manage.py`, which needs
the PREPL server and `python3-tabulate`. Port 6063, the JSON command
REPL, which cannot evaluate forms. pdv's `.pdv-agent.json` at the root
of the tree.

## D9. `db verify` opens every file with the branch's code

Date: 2026-11-19. Where: `new-devenv.md`, section 5.14, item 4C.5, spike
0.23, journey 6.9.

**Why.** It tests what a migration does to stored files, read-only and
repeatable, and answers spike 0.23's lockout question. From pdv's `seed
verify`, widened from the seeded files to every file.

## D10. Seed sets wait, under that name

Date: 2026-11-19. Where: `new-devenv-later.md`, section 6.

pdv's seed profiles (users, teams, bundles, generators from a fixture
repository) are kept for later, and called seed sets.

**Why.** The fixture repository is private, so Penpot cannot depend on
it; the default seed and `db clone` cover accounts and realistic data.
"Profile" already means a set of services in the plan.

## D11. The heap stays in the configuration, not in seed data

Date: 2026-11-19. Where: `new-devenv.md`, section 5.9, spike 0.2.

**Why.** One place for a setting. pdv's evidence, 2 GiB to import large
hub files, goes into spike 0.2.

**Left out.** pdv's `backend_heap` key in a profile.

## D12. The plan takes pdv's seeding in Clojure and Babashka, not its bash

Date: 2026-11-19. Where: `new-devenv.md`, sections 5.16 and 8.

**Why.** Principle 8: nothing built in bash to be ported later. The
driver being Babashka counts towards Babashka in the open language
question.

**Left out.** `lib/pdv-seed.sh`.

## D13. Three of pdv's new workarounds become phase 0 fixes

Date: 2026-11-19. Where: `new-devenv.md`, problems 50 to 52, items 1.27
to 1.29, sections 5.4 and 5.5.

The admin console off in the devenv backend; `stop-devenv` removing
stopped containers; `ensure-infra-up` never recreating running infra.
`ps` reports exit 0 and 143 as stopped.

**Why.** Each fixes a real failure, conflicts with no principle, and
lets pdv drop a workaround.

**Left out.** pdv's `disable-admin-console` in a generated `config.js`,
needed only by branches older than penpot#13061. Baking Postgres's
configuration into an image, which can come with a later image release
if `--no-recreate` is not enough.

## D14. The warm test JVM is built on Penpot's `test-repl`

Date: 2026-12-10. Where: `new-devenv.md`, sections 5.7, 5.16 and 8,
item 4A.2.

The `testjvm` service runs Penpot's `backend/scripts/test-repl`, merged
with pull request #12808. pdv's `testjvm` contributes to it, one pull
request each: kaocha with the repository's `tests.edn`, its exit
statuses, the check that names a JVM needing a restart, and an exit
after two hours without a call.

**Why.** `test-repl` has shipped, and the `clj_test` and `clj_eval`
tools already call it; a second test JVM would mean two locks and two
ways to run the same tests. pdv's additions are what `test-repl` lacks
for an agent: a focused run that selects tests as CI does, and exit
statuses that say what went wrong.

**Left out.** pdv's harness as a replacement for `test-repl`: it would
change the tools Penpot has just shipped. An open-ended JVM with no
idle exit, as the plan had: a forgotten one holds 2 GiB.

## D15. Full and cold backend test runs are isolated

Date: 2026-12-10. Where: `new-devenv.md`, problem 58, sections 5.7
and 8, item 4A.1.

`test backend` without `--focus`, and any cold run, goes through
Penpot's `scripts/run-isolated`: a private PostgreSQL and Valkey,
removed after the run. Focused runs stay in `testjvm`, on the
workspace's test database, under `test-repl`'s lock.

**Why.** The audit consumers read only below the oldest transaction
open in the whole cluster, so a run on a shared cluster fails whenever
another workspace has one open. No lock per database prevents it.
Penpot's own testing notes now tell agents to run isolated, and pdv's
`testjvm cold` does the same.

**Left out.** Isolating focused runs too: each would pay for a new
cluster and lose the warm JVM. Keeping only the lock per checkout: it
does not prevent the failure.

## D16. `jobs` and `report` are phase 4A commands

Date: 2026-12-10. Where: `new-devenv.md`, sections 5.14, 5.16, 5.17
and 8, items 4A.5 and 4A.6.

`jobs [count]` lists the newest rows of the workspace's job table for
its tenant; `report` prints the bug-report checklist with the
workspace's container, tenant and commands filled in.

**Why.** The open question was whether they existed; pdv now has both,
as `jobs` and `bug-report`. Both are small, and both answer questions
that otherwise need a `psql` line and knowledge of the tenant.

**Left out.** Leaving them in pdv only: they depend on nothing
specific to pdv, and every contributor reports devenv bugs.

## D17. The backend moves to G1, after a spike

Date: 2026-12-10. Where: `new-devenv.md`, problem 53, sections 5.9 and
8, item 1.30, spike 0.31; `new-devenv-release-1.md`, prerequisites.

`_env` drops Shenandoah, so the devenv backend runs G1, as the release
image does, once spike 0.31 reproduces the keyword loss. The backend's
heap limit ships after it.

**Why.** pdv's author reports that Shenandoah breaks keyword identity
under heap pressure, with errors that look like data errors. The
plan's heap limit would make that pressure routine. G1 is what
production runs, so the devenv gets closer to it.

**Left out.** Moving without the spike: the report is one person's,
and the change touches every backend developer. pdv's override in
`_JAVA_OPTIONS`: a workaround, not a fix.

## D18. Editors reach the container through Penpot, not pdv's bridges

Date: 2026-12-10. Where: `new-devenv.md`, problems 54 to 57 and 59,
sections 5.4, 5.12, 5.16 and 8, items 1.31 to 1.33.

Three more of pdv's workarounds become Penpot changes: the backend's
nREPL published on loopback with cider-nrepl from the `:dev` alias
(1.32), clojure-lsp in the image (1.33), and a frontend release build
that leaves the directories and `config.js` in place (1.31). pdv's
bundle verdict goes into `svc status`, and its backend restart is the
model for `svc restart`.

**Why.** Each fixes a failure every contributor can meet, conflicts
with no principle, and lets pdv drop code: the host bridge and its
`python3`, the second nREPL server, the Serena fallback for
clojure-lsp, and the repairs after a build. The nREPL port goes on
loopback whatever `bind` says, as Penpot already does for opencode.

**Left out.** pdv's path translator for clojure-lsp, which stays
pdv's: a host editor still needs it to run the image's clojure-lsp,
but it is an editor integration, not a change to the devenv.
Publishing the nREPL on every interface: it evaluates any code.
