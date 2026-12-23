# Decision log

One entry per decision, newest last, with the reasons and the options
left out. It records why; the current state of the devenv design is the
*Decided* table in section 8 of `new-devenv.md`, which a design decision
also updates.

Decisions taken before this log started are in that table, with their
reasons in the sections it points to.

**Names.** From D19 on, `pdv` is the new command this project builds,
and the colleague's tool is `ref/pdv`, after its place in this
repository. Entries D1 to D18 were written before the new command took
the name, so their "pdv" is `ref/pdv`.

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

Partly superseded by D39: pdv itself stays in this repository; only the
changes to Penpot's own files go into Penpot.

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
Superseded by D34.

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

## D19. pdv is a new command in Python, not a port of `manage.sh`

Date: 2026-12-11. Where: `new-devenv.md`, sections 1, 5.1, 5.2, 5.16,
5.17, 7 and 8; `new-devenv-release-1.md`; `AGENTS.md`.

The devenv gets a new command, `pdv`, written from the start in
Python. It is not a drop-in replacement: it keeps what the devenv does
(workspaces, the service list, agents inside and outside the container,
workdir mode) and drops what is there only for compatibility. It has a
command set of its own, shorter than `manage.sh`'s (section 5.17, with
a table from each `manage.sh` command to its `pdv` one). The release
builds (`build-*-bundle`, `build-*-docker-image`, `version`) stay in
`manage.sh`, because CI calls them and they do not belong to the
devenv.

`ref/pdv` keeps its name and its command until its maintainer retires
it. A machine that has both installs one under another name meanwhile.

**Why.** From the meeting with Andrey Antukh on 2026-12-11. `manage.sh`
carries a lot of legacy that no longer makes sense, and he would clean
it rather than keep every flow. A command written once in Python can be
tested, which the bash is not, and the plan's principle 8 already said
not to build in bash what would be ported later. The name is the one
the project already has (D2).

**Left out.** A drop-in replacement that keeps every `manage.sh`
command and flag: it carries the legacy into the new code. Porting
`manage.sh` one command at a time, the earlier plan (section 5.2, item
3.9): it keeps both until the end and decides late. The name
`manage.py`: the work is already called pdv.

## D20. pdv is written in Python, standard library only

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.2, 5.3 and 8
(the language leaves the *Open* list), item 3.1, spike 0.11.

Python 3.11 or newer, the standard library only, no package manager and
no lockfile. The configuration file is TOML, read with `tomllib`.

**Why.** Andrey preferred it firmly, and the reasons hold: Penpot
already has many Python scripts with tests (`scripts/test_*.py`), it is
the most common language among contributors outside the Clojure core,
and its tests run anywhere. Python 3.11 is already needed on the host
for agentic mode (problem 29).

**Left out.** Babashka: the team's language, with nREPL support built
in, but a binary that is not on most hosts and no TOML reader; the
small bencode client Python needs for nREPL calls is cheaper than that.
Python with `uv` and third-party packages: nothing needs a package
since the MCP gateway became a separate proposal.

## D21. The first release is pdv's

Date: 2026-12-11. Where: `new-devenv.md`, sections 1 and 7 (phase 2);
`new-devenv-release-1.md`.

Phase 2 ships pdv with the commands that replace `manage.sh`'s devenv
commands, and `--services` among them. The scripts inside the container
(the branch's `start-workspace.sh`, the watch scripts, `_env`) stay in
bash and are the same whatever starts them.

**Why.** The selection was to be built in bash in `manage.sh` and then
ported, which is the work twice that principle 8 rules out. With the
language decided (D20), nothing waits for phase 3.

**Left out.** `--services` in `manage.sh` first, as the release plan
had it: written once in bash, then again in Python.

## D22. `manage.sh` is frozen; its devenv commands go once pdv covers them

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.2, 5.16 and 7
(phase 0, phase 1, item 3.9).

`manage.sh` gets no new work. The phase 0 items that only touched it
become behaviour of pdv's commands in phase 2: `exec` (1.11), the
container recreated when its network is gone (1.16), the image notice
(1.20), `config.js` written on the host (1.21), `stop` of stopped
containers (1.28) and infra never recreated while running (1.29).
Changes to shared files (the image, the compose files, the branch's
scripts) still land in Penpot, and must not break `manage.sh
run-devenv` while it exists: the parity harness checks both commands
against the same recording. Once pdv covers every devenv command, the
`manage.sh` ones print where they went for one release, then are
removed; the rest of `manage.sh` stays.

**Why.** Fixing `manage.sh` while pdv replaces it is work done twice.
Its users lose nothing: what they have keeps working until pdv is there.

**Left out.** Fixing `manage.sh`'s bugs for its current users while pdv
grows: the fixes are in pdv from its first release, and the window is
short.

## D23. pdv runs from any directory, and carries workdir mode and the opencode configuration

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.2, 5.3, 5.11 and
5.17.

pdv finds the Penpot checkout as `ref/pdv` does: `--repo PATH`, then
`PENPOT_REPO`, then the Penpot checkout of the current directory, then
the `repo` key of the developer's file. The command on the `PATH` is a
small launcher that runs the pdv code of the checkout it found. The
developer's file moves out of the checkout, to
`~/.config/pdv/config.toml`. Workdir mode and the opencode
configuration directory become keys of that file (`[container]
workdir`, `[container] opencode_config`) as well as flags, so they apply
at every start without typing them.

**Why.** Andrey works from a folder that holds Penpot, his fork and
other projects, mounted as the workdir, with his opencode configuration
mounted at every start; those two he cannot lose. `manage.sh` has to be
run from the checkout's root. A file outside any checkout serves every
checkout and every workspace.

**Left out.** `devenv.local.toml` at the checkout's root: tied to one
checkout, and missing in a workspace copied before it existed. A pdv
installed on its own, outside Penpot: it would drift from the branch
whose scripts it starts.

Partly superseded by D39: the launcher runs pdv's own code, not the
code of the checkout it found.

## D24. Several checkouts share one container, with `pdv serve`

Completed by D54, which settles the served checkout's build, and by
D55, which gives worktrees commands of their own.

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.10, 5.11, 5.15, 6
(journeys 6.13 and 6.14), 7 (item 3.10) and 8, spike 0.32.

pdv adopts Penpot's `select-worktree` as `pdv serve NAME`: nginx serves
the frontend of a built checkout under the workdir, and the backend
stays the one running. Working on several checkouts in one container,
the way Andrey does, becomes a supported journey next to workspaces.
How each checkout's frontend gets built after a change, fast enough to
work this way without a watcher per checkout, is open, and spike 0.32
measures it.

**Why.** Andrey runs one container, one backend and one opencode server
for all his branches, and uses worktrees for each task. That works for
backend work; for frontend work only one checkout can be served and
watched at a time, and every extra watcher costs gigabytes. Serving
built output from each checkout, built on change, would cost no
memory between builds, if the builds are quick enough.

**Left out.** A watcher per checkout: the memory the plan is trying to
save. Several nginx instances in one container: a second port set per
checkout; kept as an option if spike 0.32 shows two checkouts must be
served at once.

## D25. Agents test pull requests in the developer's own browser, with browse

Date: 2026-12-11. Where: `new-devenv.md`, problem 23, sections 5.13, 6
(journey 6.13) and 7 (phase 4E, first of phase 4), spike 0.33.

[browse](https://github.com/anomalyco/browse) is the way an agent
drives a real browser: an MCP server next to the agent, and an
extension in the developer's browser that connects to it, also across
machines. An agent in the container runs browse there, with its relay
port published on loopback per workspace. The headless `browser`
service stays for agents that run with nobody watching. Agent-driven
user tests of a pull request become the first option of phase 4, and
browse's part needs no `svc`, so it can ship right after phase 2.

**Why.** Andrey's most valuable use of agents is a user-level test
suite run on each pull request in a real browser: it finds bugs that
review misses. browse uses the developer's own browser, with its logins
and password manager, hands a tab back when a person must act, and
works when the agent runs on another machine. That also answers problem
23 (an agent in the container cannot reach the host's browser) without
the MCP gateway.

**Left out.** Playwright MCP against a browser in the container alone:
no logins, nothing to watch, and a second browser per workspace.
Reaching the host's browser through the gateway: a larger proposal for
the same result.

## D26. Profiles stay, and a shell with nothing started is one of them

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.3 and 6.

Profiles stay as designed. A profile with no services gives a shell in
the container and starts nothing, which is how Andrey works; a
developer makes it their default in their own file.

**Why.** Andrey doubted profiles were worth it: he starts what he needs
by hand. pdv is for every kind of contributor, and the less technical
ones are better served by a named set than by a service list. Agents
also need one way to ask for a set of services, or they improvise.

**Left out.** No profiles, only service lists: fine for those who know
the services, hard for everyone else. A shell-only default for
everyone: it breaks principle 1, and the profile gives it to whoever
wants it.

## D27. pdv's code lives in `devenv/` at Penpot's root

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.2, 6.1, 7 and 8;
`new-devenv-release-1.md`.

`pdv`'s package, its tests and the launcher's install script live in a
top-level `devenv/` folder of the Penpot repository.

**Why.** `pdv` is the devenv's entry point, not one more script, and a
folder of its own at the root says so and is easy to find. Its name
matches what it is.

**Left out.** `scripts/pdv/`: `scripts/` holds standalone scripts and
their tests, and `pdv` is a package with a launcher. `docker/devenv/`:
it is the image's build context, and its files are copied into the
image, while `pdv` runs on the host from the checkout.

Superseded by D39.

## D28. Workspace commands under `pdv ws`, and help on every path

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.17 and 8, and
every command in the plans.

What acts on a workspace's container is under `pdv ws`: `ws start`
(was `pdv run`), `ws stop`, `ws drop`, `ws attach`, `ws logs`, `ws
exec`, `ws list` (was `pdv ps`). What acts on services stays under
`pdv svc`. `agent`, `serve`, `config`, `image` and the new `profiles
list` stay at the top level. There is no `pdv start` or `pdv stop`.
`pdv`, `pdv help` and `pdv help COMMAND` print the help. A mistyped
command, service, profile or flag exits 2 with the closest known name
and acts on nothing. The plans write `pdv svc` everywhere; no bare
`svc` command exists.

This renames the commands named in D19 and in D22 to D26.

**Why.** A simulated session typed `pdv stop storybook exporter` for
`pdv svc stop storybook exporter`: two commands one word apart, one of
them stopping a whole workspace. Grouping by what a command acts on
makes the two read differently, and refusing what it cannot parse
means a slip never stops more than was asked. Profiles are for users
who will not read a TOML file (D26), so they need a command that lists
them.

**Left out.**
- `pdv stop NAME…` as a shortcut for `pdv svc stop`: one command with
  two meanings.
- Top-level shortcuts beside the group (`pdv start`): they bring the
  clash back.
- `pdv config --profiles`: harder to find than a command of its own.
- A bare `svc` on the host or in the container: a generic name on the
  `PATH` for a few saved characters.

## D29. Service states, the status view, and stopping

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.4, 5.5, 5.17
and 8.

- States: `stopped`, `installing`, `starting`, `ready`, `failed`. A
  build that breaks after the first compile leaves the service `ready`
  with the failure in its build field.
- `pdv svc status` prints a table for people (header, one row per
  service, URLs) and JSON with `--json`. It exits 0 when nothing
  failed, starting services included, and 1 when a service failed or
  exited or the workspace is down. `pdv svc ensure` keeps 0, 2, 3, 4
  and 5.
- The build column shows how long the current compile has run beside
  the last compile of the same kind, recorded in
  `.devenv/run/builds.json` when the log is read.
- `pdv svc stop NAME` closes the window and also stops the services
  that need NAME, and says so.
- An install belongs to its module: stopping one of two services that
  wait on it leaves it running.

**Why.** The JSON example had no state for a service that runs but is
not ready, which is what a developer sees for the first three minutes.
The exit status lets a script tell "still starting" from "broken" from
"not running" without parsing. A stopped service that keeps a dead pane
reads as a crash to whoever is attached, and storybook left running
without the frontend it builds from serves stale output.

**Left out.**
- `starting` covering installs: the most common slow step would be
  invisible.
- A separate exit status for a workspace that is down: the message
  says it, and 1 already means "act on this".
- Refusing to stop a service others need, or stopping only the one
  named.
- A dead pane left after a stop.

## D30. Workspace copies start cold; starts warn on memory

Date: 2026-12-11. Where: `new-devenv.md`, sections 5.8, 5.11, 5.17
and 8.

A new or synced wsN gets `.git` and the working files, with uncommitted
and untracked ones, never git-ignored files. `pdv ws start` returns
once the tmux session exists and prints the URLs; `--wait` (phase 3)
waits for readiness with `pdv svc ensure`'s statuses. When the profile's
estimate and what already runs exceed the memory available, it prints
one line and starts anyway.

**Why.** Ignored files are caches, build output and `node_modules`:
copying them makes a copy faster to start but carries stale state and
files owned by another user, which the cache clear and rootless
Docker already trip on (section 5.7, item 1.17). A start
that blocks for a cold compile hides the URLs and the next step; the
wait belongs to the command built for it. A refusal on memory would
stop scripts on an estimate.

**Left out.** Copying the caches, by default or with a flag; waiting
for readiness by default; refusing a start that does not fit without
`--force`.

## D31. pdv also runs uninstalled, as `./pdv` at the checkout's root

Date: 2026-12-14. Where: `new-devenv.md`, section 5.2; `devenv/`.

Each checkout carries `./pdv`, a link to `devenv/launcher`, beside
`manage.sh`. The launcher's lookup gains a step between the current
directory and the `repo` key: the checkout the launcher lives in, which
an installed copy in `~/.local/bin` does not have. A copy found that
way makes its `wsN` the default workspace, as the current directory does.

**Why.** Trying `pdv` should not need an install, and `./manage.sh` has
taught everyone to run the devenv from the checkout's root. Run from the
root, the current directory already finds the checkout; the new step
makes `~/src/penpot/pdv` from any other directory act on that checkout
rather than on whatever the configuration names.

**Left out.** `./pdv` as the only way in: it would not work from a
subdirectory or from outside the checkout, which the launcher on the
`PATH` does. A `./pdv` that ignores `--repo` and `PENPOT_REPO`: one
lookup order for every way in is easier to explain.

Superseded by D39.

## D32. The workspace default follows the checkout, however it was found

Date: 2026-12-14. Where: `new-devenv.md`, sections 5.2 and 5.17;
`devenv/pdv/context.py`.

When the checkout `pdv` acts on is the copy `wsN`, or the checkout a
`wsN` slot links to, `wsN` is the default workspace, whether the
checkout came from the current directory, `./pdv`, `--repo` or
`PENPOT_REPO`. `pdv ws start --ws 0` from such a checkout is refused.
The slot linked to a worktree, planned for phase 4B, comes with it.

**Why.** The default only from the current directory left a trap:
`pdv --repo ~/.penpot/penpot_workspaces/ws2 ws start` defaulted to ws0
and would have mounted ws2's copy as ws0, since ws0 mounts the checkout
`pdv` runs from. Following the checkout gives one rule for every way in,
and the refusal closes the same trap for an explicit `--ws 0`. Matching
a linked slot costs one directory listing.

**Left out.** Refusing `--ws 0` in every command: stopping or attaching
to ws0 from a copy mounts nothing. Keeping the default to the current
directory: the trap above.

## D33. Do not commit the Claude Code skills link

Date: 2026-12-14. Where: `new-devenv.md`, phase 0 item 1.23, problem
44, section 8.

The repository does not track `.claude/skills`. Each developer keeps
their own link (or other Claude layout) locally. Item 1.23 is dropped;
pull request #13766 was closed without merging. Do not reopen this as a
devenv or Penpot change later.

**Why.** The team agreed that Claude setup stays personal: committing
the symlink would force one layout on everyone who prefers another.

**Left out.** Committing `.claude/skills` → `.agents/skills` with a
narrower `.gitignore` (the phase 0 proposal). Seeding the link from
`pdv` the way `manage.sh` does for copied workspaces: out of scope once
the shared link is rejected; `manage.sh`'s existing seed for wsN copies
stays as it is until item 3.9.

## D34. The devenv backend keeps Shenandoah; item 1.30 is dropped

Date: 2026-12-14. Where: `new-devenv.md`, problem 53, sections 5.9 and
8, item 1.30, spike 0.31; `new-devenv-release-1.md`, prerequisites;
`plan-vs-pdv.md`. Supersedes D17.

Spike 0.31 did not reproduce the Shenandoah keyword-identity loss on
the current devenv JDK (Zulu 27.28, OpenJDK 27+35). `_env` keeps
Shenandoah in its generational mode with Compact Object Headers. Item
1.30 is dropped. The backend's heap limit (item 1.2) no longer waits
on a collector change. `ref/pdv` may keep its G1 override.

**Why.** D17 required a successful reproduction before changing every
developer's backend collector. Synthetic stresses, concurrent keyword
churn, near-OOM cycles on the live backend at `-Xmx768m`, and
ArrayMap lookups all kept `(identical? :family-id (keyword "family-id"))`
and `(:family-id row)` working. OpenJDK fixed several
Shenandoah + Compact Object Headers issues through 2025–2026; the
report may have been a JVM bug that no longer shows on this line, or a
workload we did not hit. Without a repro, the cost of moving everyone
to G1 is not justified by problem 53 alone. Aligning with release
remains optional later if someone wants it for parity, not as a
keyword fix.

**Left out.** Moving to G1 anyway for release parity (D17's secondary
reason): deferred; reopen only with a new decision. Waiting longer for
a larger hub import before answering the spike: the spike's written
methods already failed to show the loss.

## D35. The parity harness is a Python script with recordings, live only for now

Date: 2026-12-14. Where: `scripts/devenv-parity`,
`scripts/devenv-parity.d/`; item 1.14, section 5.16.

`scripts/devenv-parity` starts one workspace with `./manage.sh
run-devenv` or `pdv ws start` (`--cmd`), captures the container (state,
image, network, published ports, mounts, environment names, tmux
windows) and compares it with a recording: `plain.txt`, and `agentic.txt`
for `--agentic`. `record` writes a recording from `manage.sh`. The
capture replaces the mounted checkout with `{workspace}`, the home
directory with `{home}`, the workspace number with `{n}`, and subtracts
the port offset, so one recording serves every machine and every slot.

**Why.** Section 5.16 asks for a recording instead of the same
checkout's `manage.sh`, since phase 2 changes `manage.sh`'s files. Written
in Python like pdv and the baseline script; what it takes from
`ref/pdv`'s `test/parity.sh` (at `e58008e`) is what it captures and how
it waits for the windows. Environment names are added to `ref/pdv`'s
capture: a variable added or lost shows, while values, which differ per
slot and machine, are left out. A mismatched window count no longer waits
for the timeout: once the count holds still for 30 seconds, the diff
shows it.

**Left out, for now.** The offline mode: its checks are of `ref/pdv`'s
window plan, service selection, caches and heap, which pdv gains in
phase 2, and they come back with those features. `ref/pdv`'s checks of its
database naming, as section 5.16 says. The rootless run is spike 0.12's.


## D36. Compose calls go to the daemon the caller chose

Date: 2026-12-14. Where: `devenv/pdv/compose.py`; section 5.16
("Rootless Docker"), spike 0.12.

pdv's compose calls keep `manage.sh`'s exact environment (HOME, PATH,
PWD and the per-call variables) and add the caller's `DOCKER_HOST`,
`DOCKER_CONTEXT`, `DOCKER_CONFIG`, `DOCKER_CERT_PATH` and
`DOCKER_TLS_VERIFY` when they are set.

**Why.** `manage.sh` runs compose under `env -i`, which drops
`DOCKER_HOST`, while its plain `docker` calls keep it. With a rootless
daemon chosen through `DOCKER_HOST`, the infra and the container come up
on the default daemon and the rest of the start looks for them on the
other one: spike 0.12 saw `ref/pdv` fail that way. A docker context
works, because it lives under `$HOME`. These variables choose where the
containers run, not what they are, so the recordings and the parity
harness are unaffected.

**Left out.** Passing the caller's whole environment: compose's variable
substitution would pick up stray values, which `env -i` exists to stop.
A fix in `manage.sh`, which is frozen (D22).

## D37. The heap limits' acceptance thresholds

Date: 2026-12-14. Where: section 5.9, spike 0.2 (section 9); phase 2's
track B.

A set of heap limits becomes the default only when, measured as the
mean of three cold starts on the reference machine with
`scripts/devenv-baseline`:

- the editor has the file open at most 15% later than the baseline
  (212 s against 184 s), and the backend's readiness and each frontend
  build are at most 15% later (79 s; 191 s);
- each limited JVM's RSS, at peak or at rest, is at least 0.5 GiB lower;
  a limit that saves less is left out;
- `jcmd <pid> VM.flags` shows the configured `MaxHeapSize`;
- no log has an `OutOfMemoryError` or `GC overhead limit exceeded` over
  the cold compile of all three builds, a real export, the frontend,
  backend and common tests, and an import of a large file from the
  Penpot hub.

The shipped default is then at least 50% above the smallest limit that
passed all of that work.

**Why.** Each margin is outside the baseline's noise (5% in time, 1–2%
in memory, spike 0.1). The choice leans towards a devenv that does not
fail over a smaller one: a first start up to half a minute slower is
accepted, since cold starts are few, and the generous headroom keeps
codebase growth and unusual data from reaching the limit, at the cost
of part of the saving.

**Left out.** 10% slower (202 s), the first proposal: closer to the
noise, so a good limit could fail by chance. 25% headroom: a larger
saving, but less room before an out-of-memory error. A GC-time
threshold: the memory errors and the start time already show a heap
that is too small.


## D38. The harness expects pdv's published nREPL on top of the recording

Date: 2026-12-15. Where: `scripts/devenv-parity`; items 1.14 and 1.32,
task P2 of `new-devenv-release-1.md`.

`pdv ws start` adds `docker/devenv/docker-compose.nrepl.yml` to its
compose calls when the checkout has it, which `./manage.sh run-devenv`
never does (item 1.32's host side). So pdv's workspace has one port and
one variable that the recording, made from `manage.sh`, has not:
`6064/tcp -> 127.0.0.1:6064` and `PENPOT_NREPL_HOST`. `devenv-parity
check --cmd pdv` adds those two lines to the recording before comparing,
when the checkout has the file; `--cmd manage` compares with the
recording as it is.

**Why.** Both commands stay judged against one recording, which keeps
`manage.sh`'s workspace as the reference, and the only difference
allowed is written in the harness, next to the reason. Every other line
still has to match, so a port or variable pdv added or lost by mistake
still fails.

**Left out.** A second recording for pdv: two files to keep in step, and
a pdv-only drift would be recorded instead of caught. Leaving the nREPL
out of `ws start` until `manage.sh` is gone: item 1.32 is the editor
access the plan gives in phase 2 (D18).

## D39. pdv stays in its own repository; Penpot gets only its own files

Date: 2026-12-15. Where: `new-devenv.md`, sections 5.2, 6.1, 7 and 8;
`new-devenv-release-1.md`; `AGENTS.md`, `README.md`,
`devenv/README.md`.

pdv's code, its tests, its launcher and install script stay in this
repository, and so do the parity harness and the baseline script that
judge it. Penpot gets pull requests only for its own files: the image
and its start stub, the branch's `start-workspace.sh`, the watch
scripts, `_env`, `scripts/ci`, and the documentation of what those read.
The first of them are on the branch `alotor-pdv-changes` of
`ref/penpot`: items 1.26a, 1.2a, 1.8's container half, 1.4 and 1.25.

What follows from it:

- One pdv serves every checkout and every branch. A branch no longer
  carries the pdv that matches its scripts, so pdv checks for what it
  needs from the checkout and the image (the nREPL file, the start
  version of task P3) and names what is missing; a branch without them
  gets today's start.
- The launcher runs the code of the pdv repository it belongs to, against
  the checkout it finds (task P6). `./pdv` at this repository's root is
  the uninstalled way in, with `--repo`; Penpot gets no `./pdv`, and the
  lookup loses the step "the checkout the launcher lives in".
- Item 1.36, `bashrc` putting the branch's `pdv` on the container's
  `PATH`, is dropped: no branch has it. How pdv runs inside the
  container, which `pdv svc` needs from phase 3, is open (section 8).
- pdv's documentation lives here. Penpot's documents describe the
  variables its scripts read, and may point to pdv.

**Why.** Penpot reviews changes to its own files, each small and of use
to `manage.sh` and `ref/pdv` as well. pdv changes, and is tried, without
a Penpot pull request for each change, and it works on any branch,
older review branches included, as far as their scripts allow. The drift
D23 feared, between pdv and the branch whose scripts it starts, is
caught by those checks instead of avoided by shipping both together.
Moving pdv into Penpot later would be a new decision.

**Left out.** pdv in Penpot under `devenv/` (D27), with `./pdv` at each
checkout's root (D31): each branch would carry a pdv matching its
scripts, but every pdv change would be a Penpot pull request, and a
branch older than pdv would have none.

## D40. The rootless checks move to phase 3

Date: 2026-12-15. Where: `new-devenv.md`, sections 5.16, 7 and 8;
`new-devenv-release-1.md`; `README.md`.

Phase 2 is checked on rootful Docker only. The rootless runs it asked
for go to phase 3: the live harness of every *live* task, `pdv ws
start` with and without `--services` in ws0, in a copied wsN and in a
worktree slot, and P4's acceptance on a rootless daemon. From phase 3
on, every phase is checked on both again.

What follows from it:

- P4's code ships in the first release as written: the grant of
  `ref/pdv`'s `acl`, which spike 0.12 found to be all rootless Docker
  needs. Of its acceptance, phase 2 checks the rootful half, that no
  ACL is written.
- A rootless user may hit a failure in the first release that a check
  would have caught. pdv's README says the rootless path is not yet
  checked, and `manage.sh` with `ref/pdv` keeps working for them.

**Why.** Setting up a rootless daemon beside the rootful one is slow,
and every *live* task would run on it twice. The grant has spike 0.12
behind it, and a failure there is fixed without touching anything
else.

**Left out.** Checking rootless in phase 2 as planned: it holds the
release for a path that already has evidence it works.

## D41. The heap defaults: 1152m for the shadow-cljs JVMs, none for the backend

Partly superseded by D42: the values stand, and pdv sets them; Penpot's
scripts have no defaults.

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.9, 7, 8 and 9;
`new-devenv-release-1.md`, B1; `README.md`. Measured in
`measurements/2026-12-15/heap-trial/`.

Spike 0.2's trial ran cold starts and the agreed work under three sets
of limits and none, judged by D37. The frontend's and the exporter's
shadow-cljs JVMs passed everything at 768m, the lowest limit tried, so
both default to 1152m, 50% above it. An empty variable removes the
limit, and an `-Xmx` in `JAVA_OPTS` still wins.

The backend gets no default. It ran out of heap importing a 214 MB file
at 768m, 1g and 1536m, and at rest no limit saved the 0.5 GiB D37 asks
for: it holds about 1.3 GiB unlimited. `PENPOT_DEVENV_BACKEND_HEAP`
stays for anyone who wants one. Phase 2's "every JVM has an explicit
heap limit" no longer covers the backend.

**Why.** A backend limit that lets a large import through would be 2g
or more, with a default of 3g or more, above what the backend holds
without one; it would save nothing and fail the imports it was tuned
below.

**Left out.**
- A backend default from more sets at 2g and above: by the at-rest
  figures it would not save enough to pass D37 at any size.
- Judging the backend with a smaller import: the hub's large files are
  the case `ref/pdv`'s author raised the limit for.

## D42. The heap defaults live in pdv; Penpot's scripts have none

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.9, 7 and 8;
`new-devenv-release-1.md`, task 0's variables and B1; `README.md`;
`devenv/pdv/heap.py`.

Penpot's scripts cap a JVM only when its variable is set:
`PENPOT_DEVENV_FRONTEND_HEAP`, `PENPOT_DEVENV_EXPORTER_HEAP`,
`PENPOT_DEVENV_BACKEND_HEAP` and `PENPOT_DEVENV_TEST_HEAP`. Unset, the
JVM runs as on `develop`. pdv sets D41's values on every `ws start` and
`ws exec` unless the caller set the variable, to any value; an empty
one means no limit. The test limit is 1536m, the value task 0 proposed:
the frontend, common and backend tests passed with it in 679 s, against
594–669 s unlimited, with no memory error.

What follows from it:

- `./manage.sh run-devenv`, and `ref/pdv` through it, start exactly as
  before: no limits, nothing to opt out of.
- A value changes in pdv, without a Penpot pull request.
- Phase 2's "every JVM has an explicit heap limit" holds for starts by
  pdv; a start by `manage.sh` keeps today's sizes.

**Why.** The old devenv keeps working as it does today while pdv is
new, and the values can be tuned where they are used. Task 0's contract
already said an unset variable means today's behaviour.

**Left out.** Defaults in Penpot's scripts (D41 as first written): every
start, `manage.sh`'s included, would change at once, and each new value
would need a Penpot pull request.

## D43. A change to Penpot's scripts sits behind a variable whose default is today's value

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.1, 7 and 8;
`new-devenv-release-1.md`; `AGENTS.md`.

Every change the devenv work makes to a script in Penpot (the start
script, the watch scripts, `_env`, `scripts/ci`, the image's files)
is parametrized: a variable selects the new behaviour, and unset it
keeps what the script does today. pdv sets the variables to the values
it wants. A fix to a plain bug in Penpot's own code, such as the
render page's parameters, is not a devenv change and needs no variable.

What follows from it:

- `./manage.sh run-devenv`, `ref/pdv` and anyone who starts the devenv
  by hand get today's devenv, unchanged, until they set a variable.
- Section 5.1's principle 2 holds for starts by pdv: the cheaper
  defaults are pdv's values (D42), not the scripts'.
- A4's commit, which takes `pnpm install` out of the frontend watch
  unconditionally, does not follow it yet and is changed to follow it.
- B2's collector, and C1's cache handling, come with a variable each.

**Why.** The old devenv keeps working exactly as it does while pdv is
new, every change can be tried by setting one variable and undone by
unsetting it, and values change in pdv without a Penpot pull request.
D42 applied the same idea to the heap limits.

**Left out.** Changing a script's default when the new behaviour is
clearly better: it would change `manage.sh`'s starts with no way back
short of editing the script.

## D44. The exporter's shadow-cljs JVM runs on Shenandoah; the frontend's stays on G1

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.9, 7, 8 and 9;
`new-devenv-release-1.md`, B2 and the variables; `README.md`;
`devenv/pdv/jvm.py`, which `heap.py` became. Measured in
`measurements/2026-12-16/gc-spike/`.

Spike 0.3 tried four collectors on both shadow-cljs JVMs, at pdv's
1152m limits. G1's periodic collection empties the exporter's heap but
keeps it committed. ZGC and Shenandoah give it back, to within 1.1
times the used heap, but slow the frontend's cold compile by 21% and
25%, past D37's 15%.

The two JVMs differ. The exporter's is idle once compiled, and most of
its heap is garbage: Shenandoah takes its RSS at rest from 1325 to
634 MiB, for a compile 9 s slower that nothing waits for. The
frontend's keeps its compiled builds live, about 950 MiB of its 1152m:
Shenandoah saves 162 MiB there and costs 42 s on every cold start.

So pdv gives the exporter's JVM Shenandoah, through
`PENPOT_DEVENV_EXPORTER_JVM_OPTS`, and leaves the frontend's on G1,
bounded by its heap limit. Following D43, `frontend/scripts/watch` and
`exporter/scripts/watch` read `PENPOT_DEVENV_FRONTEND_JVM_OPTS` and
`PENPOT_DEVENV_EXPORTER_JVM_OPTS` only when set. The backend already
runs on Shenandoah and gives its heap back (D34): at rest it commits
about 430 MiB of heap.

**Why.** It takes about 0.7 GiB per workspace where memory is held for
nothing, without delaying the editor.

**Left out.**
- Shenandoah or ZGC for the frontend too: 0.16 GiB at most, for 21–25%
  on every cold compile.
- G1's periodic collection: it does not uncommit here.

## D45. The shared cache volume holds every download cache but rustup; cargo's home goes in whole

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.11, 7 (item 1.6) and
9. Measured in `measurements/2026-12-16/cache-spike/`.

Spike 0.8 ran two devenv containers on one cache volume, installing and
building from empty at the same moment, then checked the cache offline.
Playwright, the pnpm and npm caches and emscripten passed every race;
emscripten's own lock makes one container wait while the other builds its
libraries. Maven and gitlibs never damaged the cache, but 3 of 48
resolutions failed on a library's first download, in 2 of 8 races: two
gitlibs clones and one transfer cut short. Cargo failed every race with
only `registry/` and `git/` shared, because its lock is at the root of
the cargo home; with the whole cargo home shared it passed every race.
Two installs of one rust toolchain at once failed every time: rustup has
no lock.

So `penpotdev_cache` holds Maven, gitlibs, Playwright, the pnpm and npm
caches, the emscripten cache, and the whole cargo home, which item 1.19
makes one per container. rustup stays in the image. The start resolves
the Clojure dependencies again when a resolution fails.

**Why.** Every cache shared is one download fewer per workspace (3.0 GB
in all), and none of the failures left a damaged cache. The cargo home
and rustup are the two that need a change or stay out.

**Left out.**
- Sharing only cargo's `registry/` and `git/`: two fetches collide.
- Sharing rustup behind a lock around `render-wasm/_build_env`'s rustup
  calls: the toolchain comes with the image and changes only with it.

## D46. A kept cache gives no stale output; `clean_cache` goes ahead, opt-in

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.10, 8 and 9;
`new-devenv-release-1.md`, track C. Measured in
`measurements/2026-12-16/warm-spike/`.

Spike 0.5 started ws2 ten times with the caches cleared or kept. Kept,
a restart with nothing changed compiles 5 of the frontend's 1293 files
and opens the editor in 74 s against 157–168 s; a switch between
branches with the same dependencies compiles about 740 and opens it in
121–134 s against 178–180 s. A pull across a shadow-cljs update
recompiled everything, since shadow-cljs drops its cache when its
version changes. No warm start left stale output: compared with a cold
build of the same commit, its output had the same tokens in every file
but one, where a number is written `(20)` instead of `20`.

C1 goes ahead as designed: `PENPOT_DEVENV_CLEAN_CACHE` with `auto` and
`never`, Penpot's default today's clear (D43).

**Why.** The spike's condition for C1 was a safe kept cache, and it was
safe in every case tried, the largest pull included.

**Left out.**
- Building the renderer only when its file is missing, as `ref/pdv`
  does: a switch that changes Rust keeps the old renderer. Cargo runs
  at every start and costs little when nothing changed.

## D47. pdv keeps the compile caches unless the dependencies changed

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.2, 5.3, 5.10, 7
(item 1.7) and 8; `new-devenv-release-1.md`, the variables and track C.

pdv sets `PENPOT_DEVENV_CLEAN_CACHE=auto` on its starts, unless the
caller set it: a start keeps the shadow-cljs caches and the renderer's
build, and clears them when the stamp of C1 says a dependency changed.
Penpot's scripts still clear when the variable is unset, so
`./manage.sh run-devenv` clears on every start (D43). `--clean`, or the
variable set to `always`, clears for one start.

**Why.** Spike 0.5 found no stale output after a restart, a large pull or
a branch switch, and a restart with nothing changed opens the editor in
74 s instead of about 165 s (D46). `auto` keeps the clear for the case
the spike did not try, a dependency change.

**Left out.**
- `always` for pdv too, with `auto` as each developer's opt-in: every pdv
  start would pay the cold compile for a risk the spike did not find.
- `never`, `ref/pdv`'s default: a dependency change would need a
  `--clean` the developer has to remember.

## D48. One image release, at the end of the plan

Date: 2026-12-16. Where: `new-devenv.md`, sections 7 and 8;
`new-devenv-release-1.md`, the prerequisites and the image note.

The image changes of every phase accumulate on the Penpot branch, and one
image is built and released when the plan's last phase that changes the
image is done. Phase 2's image items (1.6, 1.19, 1.9, 1.33, with spike
0.9 for 1.9) wait for that release, with the image items of phases 3
and 4.

**Why.** Phases 3 and 4 change the image again (`init.sh`, the nginx
template, 4E.1). An image released after phase 2 would be built,
checked and published twice, and its users would migrate twice.

**What waits.** Until the release, `pdv ws start --services` runs pdv's
own start script (D49), and a plain `pdv ws start` runs the image's own start
script, as `manage.sh` does. The checks that need the new image (the
lean start, the shared cache, the release builds) run on a locally
built image, and again on the released one.

**Left out.**
- An image after phase 2, as section 7 had it: a second build and
  migration for the changes of phases 3 and 4.

## D49. A selection runs the branch's start script when it can, pdv's own otherwise

Partly superseded by D52: pdv's own path opens the windows from the host
instead of running a copy of the script.

Date: 2026-12-16. Where: `new-devenv.md`, items 1.26b and the phase 3
first cuts, the done-when table, section 8; `new-devenv-release-1.md`,
the image note; the README.

`pdv ws start --services LIST` (or `PENPOT_DEVENV_SERVICES`) runs the
branch's `docker/devenv/files/start-workspace.sh` through the image's
stub when the image's `penpot.devenv.start-version` label and the
branch's version line name the same supported version and the branch's
script knows every selected service. Otherwise pdv copies its own
`start-workspace.sh` into the container and runs it, as pdv-next #8 does.
Both read `PENPOT_DEVENV_SERVICES`. Storybook and frontend-tests bring
the frontend on either path, from pdv's `NEEDS`.

**Why.** Two designs met when phase 2 was rebased onto main: phase 2's
refused a selection until the image release (D48), while pdv-next #8 to
#21 built `pdv svc` on pdv's own script, which works with today's image.
Refusing would break `svc` until the end of the plan; copying alone
would leave the branch's script, which follows the checked-out code,
unused after the release.

**Left out.**
- Refusing a selection until the image release: `--services` and the
  `svc` commands would wait for the end of the plan.
- pdv's script alone: the start would not follow the branch once the
  image runs it.
- A message when pdv falls back to its own script: the two scripts open
  the same windows, so the choice is not the user's to act on.

## D50. `pdv ws status`, `--no-services` and the aliases `front` and `back`

Date: 2026-12-16. Where: the README; `devenv/pdv/services.py`,
`devenv/pdv/commands/ws_start.py`, `devenv/pdv/commands/ws_status.py`.

From a read of the walkthrough. `pdv ws status` shows one workspace as
`pdv ws list` shows each: the container's state and, when it runs, the
service rows of `pdv svc status`; `pdv svc status` stays, for the
services alone. `pdv ws start --no-services` starts none, as
`--services ''` does. `front` and `back` stand for `frontend` and
`backend` wherever a service is named.

**Why.** A workspace's state is asked for by workspace, and `ws list`
gave it only for all of them. `--services ''` is hard to type and to
read. The two services named most often get short names.

**Left out.**
- Renaming `pdv svc status` to `pdv ws status`: the plan names `svc`
  for the service commands (section 5.4), and the two answer different
  questions.
- A `workspaces` key in pdv's config file: `manage.sh` would not read
  it, and the two would look for the copies in different places.
  `PENPOT_WORKSPACES_DIR` is read by both.
- A fork as ws0: ws0 is the main checkout; a fork gets a wsN slot that
  links to it (D51).

## D51. `pdv ws link` gives a fork a workspace of its own

Date: 2026-12-16. Where: the README; `devenv/pdv/commands/ws_link.py`,
`ws_unlink.py`, `devenv/pdv/workspaces.py`.

Every checkout that is not a copy is ws0, so two forks, or a fork and
the main checkout, share one container and its ports. `pdv ws link [N]`,
run in the fork, links the first free slot (or wsN) to it: a slot is
free when it has no copy, no link and no container. pdv already maps a
checkout to wsN when a slot links to it (`copy_number`), so `ws start`,
`attach` and the rest act on wsN from inside the fork, and `--sync`
refuses a linked slot. `pdv ws unlink` removes the link once the
workspace has no container; `pdv ws list` names a linked workspace's
checkout.

**Why.** The link was possible by hand (`ln -s`), but nothing said so,
nothing chose a free slot, and nothing showed which checkout a
workspace runs. One command, run where the fork is, is what a person
reaches for.

**Left out.**
- Giving every checkout but the configured `repo` a slot on its first
  start: a checkout started by mistake would take a slot silently.
- `--ws N` mounting the checkout pdv runs from: `--ws N` would then mean
  a different tree depending on the directory.

## D52. pdv opens a selection's windows from the host, without a script of its own

Date: 2026-12-16. Where: `devenv/pdv/services.py`, `devenv/pdv/tmux.py`;
the README; `new-devenv.md` items 1.26b, the done-when table and
section 8; `new-devenv-release-1.md`, the image note.

When a selection cannot run the branch's start script (D49), pdv no
longer copies `devenv/pdv/files/start-workspace.sh` into the container.
It creates the tmux session with the session's variables, which every
window inherits, and opens each service with `services.start()`, the
code behind `pdv svc start`. Each window runs its folder's setup
(`scripts/setup`; mcp's build; serena's update) under a `flock` on that
folder, then the service only when the setup succeeded. The MCP flag
brings the mcp service, as the script did.

**Why.** The bundled script ran only for pdv, and repeated in bash the
window names and start lines that `services.py` holds for `pdv svc`;
the two already differed (logs, locks). With one path, a workspace
started with `--services` gets the logs and locks of `pdv svc`, and
`pdv svc start` runs the setup too, which a session started with
`--no-services` never had. The setup's output shows in the service's
window and log, not in a detached `docker exec`.

**Cost.** Each tmux step is a `docker exec` from the host: a start with
three services took 4.4 s against 2.9 s for a plain start.

**Left out.**
- A Python script copied into the container: it could not import pdv's
  modules, so the service table would still be written twice, and it
  would run on the image's Python, not the one pdv is tested with.
- Changing the branch's `start-workspace.sh`: it belongs to Penpot and
  `./manage.sh run-devenv` runs it; it stays bash.

## D53. pdv carries the devenv's script changes; Penpot gets none, and `ref/penpot` follows develop

Supersedes D43, and D39's list of Penpot files; partly supersedes D49
(the branch's start script) and the image's start stub of item 1.26a.

Date: 2026-12-17. Where: `devenv/pdv/recipes.py`, `devenv/pdv/scripts/`,
`devenv/pdv/services.py`, `devenv/pdv/tmux.py`,
`devenv/pdv/commands/ws_start.py`, `devenv/pdv/commands/ws_exec.py`;
`new-devenv.md` section 8; `AGENTS.md`, the READMEs, `.gitmodules`.

Every change the devenv work made to Penpot's devenv scripts moves into
pdv, and the Penpot pull request that carried them (penpot/penpot#13835,
the branches `alotor-pdv-changes` and `alotor-pdv-changes-2`) is no
longer needed. `ref/penpot` follows `develop`. The render page's bug fix
was never a devenv change and went its own way.

How each change is carried:

| Penpot change | In pdv |
|---|---|
| The selection (`start-workspace.sh`, the image's label and stub) | pdv opens every start's windows itself, a plain start's included: the image's four, then mcp and serena when asked for, the first in the session's first window, so the parity harness sees the same windows (D52). |
| The frontend watch: storybook's build following the selection, the install left out, the heap and options | `frontend-watch`, installed in `.devenv/bin/`: develop's `scripts/watch` and `watch:app` steps, reading the same `PENPOT_DEVENV_*` variables. |
| The kept caches (`watch-cache`, `clear-caches`) and the kept renderer build (`PENPOT_DEVENV_WASM_BUILD`) | `watch-cache`, copied whole, and the two watch scripts; the stamps stay in `.devenv/run/`. |
| The exporter's heap and collector | `exporter-watch`. |
| The backend's heap and options (`_env`) | `backend-start` runs the branch's `start-dev` with them in `JDK_JAVA_OPTIONS`, which neither `bashrc` nor `_env` replaces. The launcher puts it before the command line, so an option `_env` also sets wins over pdv's, the reverse of before. |
| The test heap (`scripts/ci`) | `pdv ws exec -- scripts/ci …` gets it in `JDK_JAVA_OPTIONS`, for every JVM of the run, not only its test tasks. |
| `bashrc` keeping the caller's `JAVA_OPTS` | Dropped: pdv no longer passes `JAVA_OPTS`, which every window's `bashrc` replaces; the `*_JVM_OPTS` variables take its place. |
| `tmux.conf` loading `~/.tmux.conf.local` | pdv runs `tmux source-file -q` on it when it creates a session. |
| `.worktrees/` in the checkout (git, `clean-node-modules`, `sync-pnpm-version`, `select-worktree`) | Not carried: worktrees go in `~/workdir/worktrees/NAME`, which those scripts already leave alone and `select-worktree` already serves. |

The watch scripts copy develop's recipe: the frontend's and the
exporter's `scripts/watch`, `watch:app`, and `watch:app:main`. pdv
compares those with the branch's at each start, and checks that the
steps its scripts call by name exist. A branch that differs runs its own
`./scripts/watch`, without pdv's settings, and says so in one line; a
test compares the copy with `ref/penpot`'s develop.

**Why.** Each change to a script was a Penpot pull request, reviewed for
a tool that is not Penpot's, and reached only the branches that had it;
older branches, review branches among them, started without pdv's
settings. pdv now changes, and is tried, on its own, and its settings
apply to any branch whose recipe is develop's. The drift D39 accepted is
checked at each start instead of avoided.

**Cost.**
- pdv holds a copy of develop's watch recipe and follows it when it
  changes; until it does, a start on the new develop runs Penpot's own
  watch and loses pdv's settings, loudly.
- `./manage.sh run-devenv` and `ref/pdv` no longer get the variables:
  their starts stay today's, as D43 already had it by default.
- Each start writes `.devenv/bin/`, ignored by `.devenv/.gitignore`.

**Left out.**
- Keeping the Penpot pull request smaller, with only the steps pdv
  cannot change from outside: it would still tie pdv to a branch that
  has them.
- Running Penpot's scripts with `JDK_JAVA_OPTIONS` alone: it covers the
  heap, not the install, the caches or the storybook build.

## D54. `pdv serve` builds the checkout before serving it; `--watcher` watches it instead

Settles the open question *Building a served checkout's frontend*
(D24, spike 0.32). Date: 2026-12-17. Where: `devenv/pdv/serve.py`,
`devenv/pdv/commands/serve.py`, `devenv/pdv/scripts/frontend-build`,
`devenv/pdv/services.py`, `devenv/pdv/commands/svc_status.py`;
`new-devenv.md` section 8; the READMEs.

`pdv serve NAME` finds NAME as `select-worktree` does (`penpot`, then
`~/workdir/NAME`, then `~/workdir/worktrees/NAME`), builds that
checkout's frontend once, and only then runs `select-worktree`. A
checkout that does not build is not served, and nginx keeps the one it
had. `pdv serve NAME --watcher` moves the workspace's frontend window to
NAME instead: the one shadow-cljs server now watches that checkout, and
serving any other checkout gives the window back. `pdv serve` alone,
and `pdv svc status`, name the served checkout and where the watch runs.

Before the first build pdv prepares the checkout, each step only when
it is missing, with `frontend-build`, a script it installs next to its
watch scripts:

| Step | How |
|---|---|
| Dependencies | `pnpm install` each time; quick when up to date. |
| `config.js` | Copied from the workspace's checkout. |
| The renderer's output | Copied from the workspace's checkout when `render-wasm/` is the same commit in both and clean in both; built otherwise. |
| The shadow-cljs cache | Seeded from the workspace's checkout's builds when the cache's inputs are the same files, and recorded as checked, so `auto` keeps it. |

The build is develop's `watch:app` steps once, with `compile` in place
of `watch`: `build:app:assets`, `shadow-cljs compile main worker`,
`build:app:libs`. It reads the same `PENPOT_DEVENV_*` settings as the
watch. A checkout whose recipe is not develop's is refused, since pdv
cannot know how to build it.

Measured on ws5 (2026-12-17), a worktree of develop with a changed
translation: the first `pdv serve` took 54 s, its install included, and
compiled 5 files from the seeded cache. With `--watcher`, the move took
23 s, and a ClojureScript change was served 5 s after the save.

**Why.** Spike 0.32: a compile from the kept cache costs about 30 s per
change and leaves nothing running; a watcher costs 3.6 GiB while it runs
and about 1 s per change. The one-off build fits review, where a
checkout is built once and looked at; the watcher fits work on it. Only
one shadow-cljs server can hold the container's ports, so the watcher is
the workspace's own, moved; a second one never runs beside it.
Preparation copies what spike 0.32 found each worktree pays for again:
the renderer build and a cold cache.

**Cost.**
- Storybook runs on the frontend's shadow-cljs server, so it stops while
  the watch is away; pdv marks it and starts it again when the watch
  comes home.
- While the watch is away, the workspace's own checkout is not rebuilt.
- One checkout is served at a time; a second nginx server stays an
  option (D24).

**Left out.**
- Stopping an idle watcher by itself: `pdv serve penpot` or another
  serve is the only way back, which keeps a running watch from moving
  under someone.
- Rebuilding on change without a watcher (an inotify loop that compiles):
  30 s a change is the cost the watcher avoids.

## D55. Worktrees and workspaces together: a worktree per light task, a workspace per running stack

Date: 2026-12-16. Where: `new-devenv.md`, sections 5.11, 6.14, 7 (item
3.10, phase 4G) and 8; `new-devenv-later.md`, scratch checkouts; spikes
0.32 and 0.34 (`measurements/2026-12-16/worktree-spike/`).

In workdir mode, ws0 holds worktrees of its checkout beside it, one per
light task: a review, a small fix, another branch's interface tried on
the developer's own data, an agent's task. They share ws0's container,
backend, database and nginx. A workspace stays the unit for anything
that needs its own running stack: a branch that changes the backend,
the schema or the API, two versions side by side, several agents
testing in browsers at once, a fork (`pdv ws link`).

- `pdv wt new NAME [REF | -b BRANCH | --pr N]`, `pdv wt list`, `pdv wt
  rm NAME`, from the host or the container. A worktree lives at
  `<workdir>/worktrees/NAME` and is made with `git worktree add
  --relative-paths`, so git works on it from both sides. Ready in
  seconds: its pnpm install comes from one store under the workdir
  (`pnpm_config_store_dir`, which pnpm takes over the repository's
  `storeDir`), its shadow-cljs cache is copied from the main checkout,
  and the renderer's output is copied too when `render-wasm/` is the
  same, or built when it differs.
- `pdv serve NAME` builds the checkout's frontend once and serves it,
  and `pdv serve NAME --watcher` moves the frontend watch to it (D54):
  one frontend watcher runs at a time.
- Git on both sides needs git 2.48 or later on the host and in the
  image (trixie-backports' 2.53, on Penpot's `alotor-devenv-git`: a local image until
  the image release), and `~/penpot` a symbolic link to
  `~/workdir/penpot` in workdir mode, not a second mount. `pdv wt new`
  refuses an older git rather than make a worktree one side cannot
  read.

**Why.** A workspace costs a full stack while it runs, a copy on disk
and a cold first start; most tasks need none of that. A worktree costs
about 1 GB of disk with the shared store, no memory until it builds,
and its commits are in the developer's repository at once. Spike 0.32
measured a build from the checkout at about 30 s for any change, so it
suits review; editing needs a watcher (ready in 32 s, then about 1 s
per change, 3.6 GiB), the cost of ws0's own. Spike 0.34 found relative
worktrees usable from both sides once both run git 2.48, and found the
second mount's trap: from `~/penpot`, git takes the worktrees for
stale and `git worktree prune` removes them.

**Cost.** A worktree runs the developer's backend, not its branch's: a
pull request that changes the backend is reviewed in a workspace. One
checkout is served at a time. An agent in a worktree shares ws0's
container and the main repository's `.git`, as an agent in ws0 does
today. `extensions.relativeWorktrees` makes the repository unreadable
to any git older than 2.48, and to tools on libgit2 that lack it.

**Left out.**
- Worktrees for every workspace (section 5.11): a workspace keeps its
  own copy of `.git`, and a container its separation from the main
  repository.
- A watcher per worktree: the memory the plan saves.
- A build from the checkout as the way to edit: 27 s even with nothing
  changed.
- Worktrees inside a wsN: workdir mode is ws0's, and nothing needs them
  yet.
- A store setting in Penpot's scripts: pnpm's own variable overrides
  `storeDir`.

Changed by D56: the worktrees' place, their store and the second mount.

## D56. A checkout's worktrees in a folder beside it, mounted by pdv: in any workspace

Date: 2026-12-17. Where: `new-devenv.md`, sections 5.11, 6.14, 7
(phase 4G) and 8; `README.md`; `devenv/pdv/worktrees.py`,
`devenv/pdv/files/`.

The worktrees of a checkout C live in `<C>-worktrees/NAME`, for every
checkout a workspace runs: ws0's with or without workdir mode, a wsN
copy (`ws1-worktrees`), a linked fork. pdv mounts that folder in the
workspace's container at `/home/penpot/<C's name>-worktrees`, beside
the checkout, and, when C's folder is not named `penpot`, mounts C again
at `/home/penpot/<C's name>`. A worktree's relative path back to its
checkout, `../../<C's name>/.git`, then holds on the host and in the
container. Both mounts come from pdv's own compose files, added at `ws
start` when the folder exists; manage.sh's are untouched.

- `pdv wt new` makes the folder when the running container lacks the
  mounts, and refuses with `pdv ws start [--ws N] --recreate`; the git
  check runs against the workspace's container, or its image when it is
  stopped.
- Each worktree has `.pnpm-store`, a link to the folder's one store, so
  every pnpm install in it, an agent's plain one included, hard-links
  from the store on the same mount. No session variable.
- A worktree made in the container from `~/penpot` with plain git
  records its way back through `penpot`. In a wsN, where the host calls
  the copy `wsN`, `pdv wt list` and `pdv wt rm` run `git worktree
  repair` on the host first, and link the store.
- `pdv ws start --sync` is refused while a copy has worktrees: it
  replaces the copy's `.git`, and the worktrees' records with it.
- `pdv wt rm` of the last worktree unsets `extensions.relativeWorktrees`,
  so git older than 2.48 reads the repository again.

**Why.** A developer working in ws1 wants worktrees there too: an
agent's task in ws1's container is on ws1's branch and stack, not
ws0's. Workdir mode's layout cannot give that: a copy has no workdir.
Mounting the folder beside the checkout works for every checkout with
one rule, and it removes D55's second-mount trap: in workdir mode
`~/penpot` and `~/workdir/penpot` both have the worktrees' folder
beside them, so `git worktree prune` from either finds them (checked on
ws2: from `~/penpot`, `prune --dry-run` lists nothing). The store link,
not `pnpm_config_store_dir`, reaches installs that pdv does not start.

**Cost.** A workspace started before its first worktree is recreated
once, which keeps its volumes. A worktree made with plain git from a
copy's container is unreadable on the host until the next `pdv wt list`
or `rm` repairs it. Serving a worktree outside the workdir needs
`select-worktree` to look in `~/<C's name>-worktrees/` (item 3.10).

**Left out.**
- Mounting the folder always: an empty folder beside every copy, and a
  recreate of every running workspace when pdv updates.
- The folder inside the checkout: Serena and clojure-lsp would index
  every worktree, and git sees it as untracked.
- `~/penpot` as a symbolic link to `~/workdir/penpot` (D55):
  the folder's mount makes it unnecessary.
- Excluding `.git/worktrees` from `--sync`'s rsync: its `--delete`
  would still remove the worktrees' branches, which the main checkout
  lacks. Refusing is plainer.

Replaced by D57: the folder moves inside the checkout, and the mounts go.

## D57. A checkout's worktrees in its `.worktrees/` folder

Date: 2026-12-17. Where: `new-devenv.md`, sections 5.11, 6.14, 7
(phase 4G) and 8; `README.md`; `devenv/pdv/worktrees.py`,
`devenv/pdv/workspace.py`, `devenv/pdv/serve.py`,
`devenv/pdv/scripts/select-worktree`.

The worktrees of a checkout live in `<checkout>/.worktrees/NAME`, for
every checkout a workspace runs. Made with relative paths from there,
a worktree's record of its repository is `../../.git/worktrees/NAME`,
which names no folder: it holds wherever the checkout is mounted, on
the host as `ws1` and in the container as `~/penpot`, and in workdir
mode from `~/penpot` and `~/workdir/penpot` alike.

- No mount, compose file or recreate: the container sees the
  worktrees through the checkout's own mount.
- A worktree made in the container with plain git is readable on the
  host as is; `pdv wt list` only links its pnpm store.
- Each worktree's `.pnpm-store` links to the checkout's own store, so
  its installs hard-link from what the checkout already fetched.
- `pdv wt new` puts `/.worktrees/` in `.git/info/exclude` when the
  branch does not ignore the folder, which keeps it out of git's status
  and of a workspace copy's files.
- A new copy's `.git` leaves `worktrees/` out and drops
  `extensions.relativeWorktrees`, so the copy has none of the
  checkout's worktrees and runs on any git. `--sync` stays refused
  while a copy has worktrees of its own.
- `pdv serve NAME` (D54) finds `~/penpot/.worktrees/NAME`, after the
  workdir's places. It runs pdv's own copy of Penpot's
  `select-worktree`, which looks there too, installed in `.devenv/bin/`
  with the watch scripts, and waits until nginx's new workers serve the
  checkout. `pdv wt rm` refuses the worktree served or watched.

**Why.** D56's folder beside the checkout recorded the checkout's
folder name, `ws1` on the host and `penpot` in the container, so it
needed a second mount of the checkout under the host's name and a
repair of worktrees made in the container. Inside the checkout the
name drops out of the path, and with it the mounts, the recreate and
the repair (checked on ws2: commits from both sides, a plain `git
worktree add` in the container read on the host, two frontend installs
sharing the checkout's store, 10 s each).

**Cost.** A tool that walks the tree without git's ignore rules goes
into the worktrees: `grep -r`, and Penpot's `clean-node-modules` and
`sync-pnpm-version`, which use `find`. A tool that reads `.gitignore`
but not `.git/info/exclude` sees them too. `git clean -ffdx` in the checkout removes them
(one `-f` does not). The checkout's disk use includes its worktrees.

**Left out.**
- D56's folder beside the checkout: a mount per workspace, and the
  checkout mounted again under its host name.
- Copies renamed `ws1/penpot`, so the name matches: it changes
  manage.sh's layout of copies.
- `select-worktree` in the image with the new place: an image file,
  so it would wait for the image release (D48), and pdv's copy needs
  only the image's nginx.
- `/.worktrees/` in Penpot's `.gitignore` and a skip in its two
  scripts: Penpot gets no devenv changes (D53). They make a small pull
  request of their own if the walk into the worktrees proves a problem.


## D58. What the live system suite and its review changed

Date: 2026-12-17. Where: `scripts/devenv-system`; `devenv/pdv/`
(`services.py`, `serve.py`, `worktrees.py`, `context.py`, `config.py`,
`config_js.py`, `config_env.py`, `last_start.py`, `runner.py`, the
`ws start`, `ws stop`, `ws drop`, `ws exec`, `svc restart`, `serve` and
`wt` commands, `scripts/frontend-watch`, `scripts/frontend-build`);
`new-devenv.md` sections 5 and 8; the READMEs.

`scripts/devenv-system` runs every pdv command against a real workspace
slot, in order, and a review of the code and docs went with its first
runs. What they found, and the rule each fix follows:

| Found | Now |
|---|---|
| pdv's `.devenv/.gitignore` showed in `git status`; a fresh worktree had "uncommitted changes" (its stamps), so `wt rm` needed `--force` | The file ignores itself, and every checkout pdv writes into, a worktree or a `~/workdir` checkout, gets one. |
| `pdv wt` from a submodule checkout put worktrees in the superproject's `.git/modules/` | The checkout is git's `core.worktree` when the common directory names one, its parent otherwise. |
| pdv run inside `<C>/.worktrees/NAME` acted on ws0 | It acts on C's workspace; `pdv agent` runs the client in that worktree. A worktree a `wsN` slot links to stays a workspace of its own. |
| `svc restart frontend` left storybook stopped; `--clean storybook` cleared the cache of the running frontend | A restart starts again what its stop took down; the frontend's cache is cleared only while the frontend is down. |
| A frontend start while `pdv serve --watcher` had the watch elsewhere took it home, nginx still serving the other checkout; a failed `--watcher` left it half-moved; a restarted container could serve a removed checkout | The watch's checkout is recorded in `.devenv/run/frontend.checkout`, and every frontend start follows it; storybook waits for `pdv serve penpot`. A failed move goes back. `ws start` makes nginx's choice and the record agree. |
| Storybook and the frontend wrote the icon sprites at once at a start, and storybook stayed failed | pdv's storybook watch waits for the frontend's shadow-cljs server, and tries its assets twice; it copies develop's `watch:storybook`, which the recipe check covers. |
| `--clean` lasted for the whole tmux session | It goes to the windows of that start only. |
| `config.toml` settings missed `ws exec` and `pdv serve`'s build; `config.env` had no reader; a session `svc start` recreated had no settings; Serena restarted with the host's context | Both commands read the file's settings. `config.env` also holds Serena's settings and the workspace's name, and every service start reads it. |
| The mcp flag added the service to `--no-services` from the shell, and not to a selection from `config.toml`; `--agentic` took over a hand-written `config.js` | The resolved flag adds mcp to any start with services, never to none; the service adds `enable-mcp` to a hand-written line, keeping its words. |
| Kept options could not be dropped, and an error about one came before the line that names them | The line comes first; a new selection drops a kept `--backend-uri`; `--fresh` keeps none. The record names its container's id, and `ws stop` deletes it. |
| A missing program gave a traceback; `wt` called Docker inside the container; `[ws0]` named every workspace there | pdv's error, status 127; `wt` asks the container's own git and nginx; the name comes from `config.env`, and `--ws` is ignored with a note. `pdv agent` is host-only. |
| `ws drop` removed every image tag, a local build too, and exited 0 when it could not | It removes `DEVENV_TAG`'s, names the tags it keeps, and fails when the removal does. |
| The shared infra stopped only with ws0 | The stop that leaves no workspace running stops it, as section 8 says. |
| `PENPOT_DEVENV_WASM_BUILD` meant different things in the two scripts | The same three values in both: `true`, `auto`, `false`; the watch defaults to `true`, the one-off build to `auto`. |
| `pdv wt` had no `--ws` | It has. |

**Why.** Each was a behaviour a user would not guess from the command or
its help, or a state left half-changed; the rule chosen in each case is
the one the command's help or section 8 already promised.

**Left out.**
- Storybook's `debug-storybook.log` in `frontend/`: Penpot's ignore
  rules should cover it; a fix for Penpot, not pdv.
- Stopping an idle `--watcher` by itself (D54).

## D59. `pdv test`: Penpot's runners, driven from pdv

Date: 2026-12-17. Where: `devenv/pdv/commands/test.py`,
`devenv/pdv/scripts/run-tests`, `plans/new-devenv-test.md`; section 5.7.

`pdv test MODULE` runs `run-tests`, a pdv script in the container, which
drives Penpot's own pieces unchanged: `backend/scripts/test-repl` for the
warm backend JVM, `scripts/run-isolated` for the whole backend suite,
`scripts/nrepl-eval.mjs` to compile `:test` on a running shadow-cljs
server, and each module's runner, which already takes `--focus`.

- **The warm JVM reloads before each run.** `test-repl` loads every
  namespace once, when its JVM starts, so a second run after an edit
  tested the old code. pdv first evaluates
  `clojure.tools.namespace.repl/refresh` through `test-repl eval`, and a
  refresh that fails exits 2, apart from a failing test (1). Measured on
  ws5: the first focused run 56 s, later ones about 1 s, an edit seen.
- **A failed compile on the server is pdv's to catch.**
  `shadow.cljs.devtools.api/compile` answers `:error` and the nREPL
  client still exits 0; `run-tests` requires `:done`.
- **A worktree's warm JVM has its own port** (6100 to 6199 by the
  checkout's path), since `test-repl` serves one checkout's code, and its
  runs take the workspace's `test-repl` lock as well, since every warm
  JVM shares the workspace's test database.
- **Locks are `flock`s inside the container**, so the host and the
  container see the same ones: `.devenv/locks/test.lock` per checkout,
  slot files under `/tmp/penpot-devenv/test-slots/`. Every program that
  can outlive the run is started with the lock descriptors closed: the
  warm JVM would otherwise hold the checkout's lock for its life.
- **`[tests] max_parallel`** joins `[tests] heap`, default 2: two test
  JVMs at the 1536 MiB heap fit beside a full workspace on a 32 GiB
  machine (section 3). The warm JVM is not counted: one per checkout,
  serialized by `test-repl`'s lock.

- **The warm JVM is the `testjvm` service** (task T6), a tmux window
  like the others, so status, logs, stop, restart and ensure need no
  case of their own. Its window runs the JVM `test-repl` would start,
  with the same arguments: `test-repl` finds it on its port, and
  `test-repl stop` still stops it. The window first stops a JVM
  `test-repl` started by itself, which `svc status` cannot see. `pdv
  test` ensures the service before a warm run in the workspace's
  checkout; a worktree's warm JVM stays `test-repl`'s, on its own port.

**Left out.** `ref/pdv`'s deadline, `cancel` and idle exit. `scripts/ci`
calling `pdv test`, which waits for `pdv` in the container.


## D60. `frontend:static`: a mode written in the service list

Date: 2026-12-18. Where: `devenv/pdv/services.py`, `profiles.py`,
`config.py`, the `ws start` and `svc` commands; section 5.3 ("Service
modes"), item 3.4.

The frontend's static mode runs pdv's `frontend-build` on the workspace's
checkout in a window named `frontend static`: the renderer when its
output is missing, the assets, `shadow-cljs compile main worker`, the
libraries. The window then idles and nginx serves the build: no frontend
process is left. Measured on ws5 with the backend: the container at
4.1 GiB, against 6.5 GiB with the watch; the build 41 s with a warm
cache.

- **The mode is written with the service**, `frontend:static`, in
  `--services`, in `pdv svc start`, `ensure` and `restart`, in a
  profile's list and in `config.toml`'s `services`. Section 5.3 had a
  `frontend.mode` key; one syntax for every list is simpler, and the
  session keeps it in `PENPOT_DEVENV_SERVICES`, so the kept options of
  `--recreate` carry it. The shipped `backend` profile is
  `frontend:static, backend`.
- **Ready when the build has finished**, read from the build's last line
  in the log; the idle window is not a failure then. The pane goes idle
  a moment before tmux's pipe writes that line, so an idle window gets
  five seconds before it is called failed.
- **A plain `frontend` asks for the watch.** `svc start frontend`,
  `svc ensure frontend` and storybook's need replace a static frontend
  with the watch, as section 5.3 says; `svc restart frontend` keeps the
  mode it finds. Storybook and frontend-tests with `frontend:static` are
  refused: they run on the watch's server. `pdv test frontend` compiles
  in a JVM of its own while the frontend is static.
- **A static frontend builds the workspace's checkout**, so it is refused
  while `pdv serve --watcher` has the watch elsewhere; starting it
  clears the watch record.

**Left out.** The exporter's `run` mode, the other half of item 3.4.


## D61. `backend_uri` in `config.toml`

Date: 2026-12-18. Where: `devenv/pdv/config.py`, `services.py`, the
`ws start` command.

`backend_uri` in `[defaults]`, `[profile.NAME]` or `[ws.N]` is the
deployed backend that `backend:remote` uses when `ws start` has no
`--backend-uri`; the flag wins, then `[ws.N]`, then the profile the
start uses, then `[defaults]`. A profile such as
`[profile.hourly] services = ["frontend", "backend:remote"]` can carry
its own address, so `--profile hourly` is the whole command. `pdv config` shows it with its
source. A service list in `config.toml` or a profile may now name
`backend:remote`, so a workspace can start against a deployed backend
with no flag at all.

- **The key only answers `backend:remote`.** A configured address does
  not turn a selection without a backend into a remote one, and does not
  replace a local `backend`: setting it in `[defaults]` changes nothing
  until a list asks for the remote backend.
- **Checked when the file is read**, as `--backend-uri` is: an origin
  with an http or https scheme and no path.
- **Not kept by `--recreate`** as the flag is: the file is read again on
  every start, so it applies anyway.


## D62. Phase 2 closed without the image; a cleanup phase at the end

Date: 2026-12-18. Where: `new-devenv.md`, section 7 (phases 2, 3 and
the new phase 5) and section 8; `new-devenv-release-1.md`.

Phase 2 is closed. What it still lacked is the image (the start stub
and its label, 1.26a; `bashrc` adding to `JAVA_OPTS`, 1.2a) and the
checks that need it, which cannot be done yet: the image waits for
every other phase's image changes (D48). They move to a new phase 5,
the cleanup, with item 3.9 from phase 3: `manage.sh`'s devenv commands
pointing to `pdv` and then removed. Phase 5 comes after phases 3 and
4, or after the options of phase 4 that are picked; the image release
goes first, so the commands 3.9 points to run on the released image.

**Why.** Everything else of phase 2 works without the new image: pdv
opens the windows itself (D52, D53), on the released image and on a
locally built one. Keeping the phase open for the image would keep it
open until the end of the plan. Item 3.9 changes the habit of every
contributor, and the image their pull; both belong after the rest has
shipped and settled, once each.

**Left out.**
- Phase 2 kept open until the image release: open for the whole plan,
  for work nobody can do before then.
- 3.9 in phase 3: `manage.sh` would point to a `pdv` whose image and
  later commands are still to come.


## D63. Extra host directories mounted in the container

Date: 2026-12-18. Where: `new-devenv.md`, sections 5.3, 5.17, 7 (item
4B.7) and 8.

`pdv ws start --mount HOST[:CONTAINER][:ro]`, repeatable, and the key
`[container] mounts`, a list of the same strings, in the developer's
file, `[profile.NAME]` and `[ws.N]`. The lists join, the file's before
the flags', so a mount for every workspace goes in `[container]`,
and one for ws1 in `[ws.1]` as `container.mounts`.

- **A host directory beyond the three pdv knows.** The checkout, the
  workdir (D23) and the opencode configuration are mounted today; a
  developer with notes, a dataset, a second project or a tool's
  configuration has no way to add one but editing a compose file.
- **The target defaults to `/home/penpot/mnt/<name>`**, outside the
  paths pdv owns; a relative target is under `/home/penpot`. A target on
  or under `~/penpot`, `~/workdir` or `~/.config/opencode` is refused,
  and so are two mounts on one target.
- **Read-write unless `:ro`**, as `--workdir` is.
- **Applied when the container is created**, by a compose override file
  of pdv's own, as the worktree mounts are (D55). A running container
  keeps its mounts: `ws start` names a difference and asks for
  `--recreate`, as it does for `--gpu`.
- **Checked when read**, as every key is: the host path absolute or
  under `~`, and existing.
- **Nothing configured, nothing changes**: no override file, and the
  parity harness passes as before.

**Left out.**
- Docker's own `-v` syntax passed through: it would accept volumes,
  options and targets pdv cannot check.
- Mounts added to a running container: Docker cannot, and a silent
  recreate would end the session.


## D64. pdv inside the container: a copy in the checkout, linked on the PATH

Date: 2026-12-18. Where: `devenv/pdv/selfcopy.py`, `recipes.install`,
`ws start`, the launcher. Settles section 8's open question "`pdv`
inside the container" (D39).

Every install of pdv's scripts into a checkout (`ws start`, `svc start`,
`serve`, `test`) also copies pdv's own code, the launcher, `main.py` and
the `pdv` package, into `<checkout>/.devenv/pdv/`, with a wrapper
`.devenv/bin/pdv`. `ws start` links `/usr/local/bin/pdv` in the
container to that wrapper. A copy whose digest matches is left alone.
Inside the container the launcher finds the checkout at
`/home/penpot/penpot` when the current directory is in none.

**Why.**
- **No mount.** The parity harness compares the container's mounts with
  its recording; a mount of pdv's repository would change them for
  everyone. The checkout is already mounted.
- **The host's version.** The container runs the pdv of the last start,
  never a released copy that lags: the same reasoning as pdv's watch
  scripts (D53).
- **No image change.** The image release is at the end (D62); a `pdv`
  baked into the image would wait for it, and then lag.
- The image's Python is 3.13, so the launcher's check passes.

**Left out.**
- pdv's repository mounted read-only: changes the recorded mounts, and
  needs a compose override on every start.
- A released pdv in the image: waits for phase 5, and goes stale between
  image releases.
- `bashrc` putting `.devenv/bin` on the `PATH`: an image change.


## D65. Sessions: a browser profile per workspace, for now

Date: 2026-12-18. Where: `new-devenv.md`, sections 5.15 and 8;
`pdv svc status`. Settles the session question of phase 3 (item 3.7).

Every workspace serves `https://localhost` on its own port, and the
backend's `auth-token` cookie is scoped by host, not port, so two
workspaces in one browser profile share a session (problem 48). Phase 3
takes the option that changes nothing in the devenv: a workspace that
needs a session of its own, one with a deployed backend above all, is
opened in a browser profile of its own. `pdv svc status` says so beside
a deployed backend, and the README says it.

**Why.** A host name per workspace (`wsN.localhost`) changes the public
URI, Caddy's site name and certificate, and every documented URL, and
most of that is in the image, which waits for phase 5 (D62). Nobody has
asked for two sessions at once yet; the remote mode is new.

**Revisit** with phase 4C, whose workspaces have different users: if
separate profiles prove a burden there, `wsN.localhost` is the answer,
in the image release.

**Left out.**
- `wsN.localhost` now: an image change and a change of every URL, before
  the need is shown.


## D66. Phase 3's last items, and what moves out of it

Date: 2026-12-18. Where: `devenv/pdv/services.py`, `stamps.py`,
`memory.py`, `infra.py`, `tmux.py`, pdv's scripts; `new-devenv.md`,
section 7.

- **Storybook and the frontend's tests build on the frontend's server.**
  Their windows add their build (`:storybook`, `:test`) to the running
  shadow-cljs server through its nREPL port (3447) with pdv's own client,
  `nrepl-eval`, standard library only, and compile it once; `pdv svc
  stop` takes it out (`stop-worker`). A start with a selection starts the
  server with `main` and `worker` alone; a plain start keeps develop's
  three builds, as the recording has them.
- **`exporter:run`**: pdv's `exporter-run` compiles the exporter once and
  runs node alone, in one pane, with no shadow-cljs JVM; it copies
  develop's `wait-and-start.sh` without its wait for that server, so a
  branch whose start differs is refused.
- **The status window and the service menu.** A start with a selection
  opens a `status` window after the services', which refreshes `pdv svc
  status` only while it is on screen, so a workspace at rest stays idle.
  Every session pdv creates has prefix S (the status window) and prefix A
  (the service menu: start, stop, restart, ensure, logs). A plain start
  opens no status window, so the recorded windows hold.
- **Stamps** (section 5.6): each service's start records its dependency
  files, and the backend's migrations, in `.devenv/run/<service>.stamp`;
  `pdv svc status` names what changed, and an install when a lockfile
  did.
- **Memory**: `pdv svc status` gives each running service the resident
  memory of its window's process trees, and the container's in the
  header.
- **The infra follows the local backends** (section 5.4): `ws start`
  starts it only for a backend or a test JVM; `ws stop` stops it when no
  running workspace has either window; `svc start`, `ensure` and
  `restart` of either start it first from the host.
- **nginx for a deployed backend**: pdv rewrites the running container's
  `nginx.conf` in place, as it does now. The choice between a template
  from the branch and an included file (section 8) is an image change,
  and moves to phase 5 with the image release.
- **Switching between a deployed and a local backend in a running
  workspace** stays kept for later, as section 5.15 says: the switch is a
  restart with another service list.
- **Documents (item 3.8).** pdv's README, which also lists what pdv
  writes in a checkout's `.devenv/`, `devenv/README.md` and `pdv --help`.
  `.devenv/README.md` is Penpot's, committed beside its MCP templates, and
  so are `devenv.md`, `agentic-devenv.md` and `mem:devenv/core`: they
  describe what Penpot ships, and change with item 3.9, when
  `manage.sh`'s devenv commands point to pdv, in phase 5. pdv writes only
  the entries its own `.devenv/.gitignore` names.
- **What only other machines can check.** The rootless rows (D40) need
  the rootless machine; the memory targets need the reference machine;
  the deployed-backend row needs an account on the deployed environment.
  Phase 3's code is done; those rows stay open until they are run there.


## D67. A 2g default heap for the backend; the rootless checks move to phase 5

Date: 2026-12-18. Where: `devenv/pdv/settings.py`; `new-devenv.md`,
sections 7 (phases 2, 3 and 5) and 8. Supersedes D41's "none for the
backend"; D41's values for the shadow-cljs JVMs stand.

**The backend's default.** pdv sets `PENPOT_DEVENV_BACKEND_HEAP=2g`, as
it sets the other limits (D42): an empty variable, `[backend] heap`, or
an `-Xmx` in `JAVA_OPTS` still decides otherwise. `manage.sh` starts
unlimited, as before.

**Why.** Phase 3 promises `frontend:static,backend` at rest in at most
2.5 GiB. With no limit the backend's JVM takes a quarter of the host as
its ceiling and keeps what it grew to: 3.3 GiB at rest on a 62 GiB
machine. At 2g the same start rests at 2.2 GiB, and at 1g at 1.3 GiB
(`measurements/2026-12-18/`). 2g is the lowest that stays above the
1536m at which spike 0.2's 214 MB import ran out of heap (D41).

**The cost.** Nobody has run that large import at 2g; D41's reasoning
put a limit that lets it through at 2g or more. A developer who imports
such files sets `[backend] heap`, or empties the variable. The reference
machine confirms the at-rest number when it next runs the baseline.

**Rootless.** The rootless rows of phases 2 and 3 (D40) move to phase
5's cleanup: they need the rootless machine, and the image release they
would check against comes there too.

**Left out.**
- 1g or 1152m: below the limit at which the large import failed.
- Keeping no default and changing the target: the target is the point
  of the lighter setups.

## D68. Agents learn pdv's tools from a skill that ships inside pdv

Date: 2026-12-18. Where: `new-devenv.md`, item 4A.4 and its "Done
when", section 5.7 ("Guidance") and section 8. Revises section 5.7's
skill in `.agents/skills/devenv-services/`, written before D48 and D53.

**What.** One skill, in the Agent Skills format (a `SKILL.md` with a
name and a description), kept in pdv's code at
`devenv/pdv/agents/pdv/SKILL.md`. It reaches every checkout through
pdv's copy in `.devenv/pdv/` (D64), which git ignores. `pdv agent`
hands it to the client it starts, by that client's own option. `pdv
help agents` prints the same text as Markdown for any other agent. The
skill says when to use each command and what to avoid; the options
stay in `pdv <command> --help`.

**Why.**
- Penpot gets no devenv pull request (D48, D53): its tracked
  `AGENTS.md`, `.agents/skills/` and memories cannot carry it, and a
  file written among them shows in `git status`.
- A skill is loaded when the task needs it, so it costs nothing in a
  session that never touches the devenv; Claude Code, opencode and
  Codex all read the format.
- It changes with pdv's commands, in the same commit, and a unit test
  checks that every command and flag it names exists, so it cannot
  drift the way `mem:devenv/core` did (problem 28).
- Markdown from `pdv help agents` covers an agent pdv did not start.

**Left out.**
- An `AGENTS.md` or `CLAUDE.md` section: tracked by Penpot, and always
  in the context whether the task needs it or not.
- Writing into `~/.claude/skills` or another user-level folder: the
  developer's own configuration, which pdv does not touch (D33).
- MCP tools for `pdv svc` and `test`: the gateway proposal's
  (`new-devenv-gateway.md`); the skill comes first and does not stand in
  its way.
- A Serena memory as the main channel: it serves only agents with Serena,
  and is Penpot's file.

## D69. Phase 3 is closed

Date: 2026-12-21. Where: `new-devenv.md`, section 7 (the roadmap and
phase 3).

Phase 3's code is in pdv, its last part from the branch
`phase3-leftovers`, and every row of its "Done when" was checked live
on 2026-12-18 (`new-devenv.md`, phase 3's "Where it stands";
`measurements/2026-12-18/`). Its spikes have written answers in section
9; 0.16 was run after the close (below). Two checks are left, both on
machines that were not at hand:
- the rootless rows, which run in phase 5 (D67);
- the memory rows on the reference machine. They were met on a 62 GiB
  machine with the container held to the reference's 31 GiB: 1.9 GiB
  for `frontend:static,backend` (target 2.5) and 2.7 GiB for
  `frontend,backend:remote` (target 6). The reference machine
  reconfirms them at its next baseline run.

Spike 0.16 (does a runtime rebuilt by the `plugins` watcher reach the
running application?) had no answer at the close, and was run on
2026-12-21 on ws5: yes, after a page reload. The frontend's
`watch:app:libs` rebuilds `libs.js` from the linked `dist/` in about
2 s, so the `plugins` service needs nothing more, as section 5.3 has
it.

**Why.** The developer closed it as it stands: neither check can run on
the machine the work was done on, and neither blocks phase 4.

**Left out.** Keeping phase 3 open until both machines report.

## D70. `pdv status`: the machine at a glance, from any directory

Date: 2026-12-21. Where: section 8 ("Status"); pdv's README.

**What.** A top-level command, `pdv status`, that shows the shared
infra and every workspace on the machine, one block each. Each block
gives the workspace's state, branch and checkout. A running one also
gives its address, its container's memory, and its services grouped
by state, with a mode named when it is not the default
(`backend:remote`). It needs no checkout: when the launcher finds
none, it hands that error to the command instead of ending, and only
a command that needs no checkout goes on (`status`, and the help). It
takes each workspace's ports from the checkout its container mounts,
or from its slot. It runs on the host only, like `pdv ws`, and exits
1 when a workspace or a service has failed. `--json` gives the same
data.

**Why.** The developer wants to know which pdvs are started, whatever
directory they are in. `pdv ws list` shows the same workspaces, but
from a checkout only, with every service row, and without the infra.

**Left out.**
- Changing `pdv ws list`: it stays the long form, and `pdv ws status
  --ws N` the one-workspace form `status` points to.
- A ws0 row without a container: ws0 has no slot, so without its
  container nothing says which checkout it is.

## D71. Phase 4A's last items: new slots, starts for an agent, the skill per client, `jobs` and `report`

Date: 2026-12-21. Where: `new-devenv-agents.md`; `new-devenv.md`,
sections 5.7, 5.8, 5.17 and phase 4A; pdv's README.

**What.**
- **`--ws new`**, on `pdv ws start` and `pdv agent`, takes the lowest
  slot with no folder, no container and no home volume, under
  `slots.lock` beside the workspaces folder (`~/.penpot/locks/` for the
  default one). The folder is made before the lock is released, with a
  marker file that stays until the copy is complete: a start that finds
  the marker copies again, and a start killed halfway leaves a used
  slot, reopened by its number. The question comes before the slot is
  taken, so a no takes nothing.
- **The confirmation** names the slot, the profile or list with its
  modes, the estimate and the host's available memory. With no
  terminal it starts nothing (exit 1); `--yes` answers. `pdv agent`
  asks the same before starting a workspace that is down, which it
  starts with the `agent` profile and serena, or `--profile NAME`.
- **The estimate** is the profile's; a service list counts as the
  shipped profile it is, modes included, mcp and serena aside; a
  plain start as `full`; any other list is not estimated. Every start
  compares it with the host's `MemAvailable`, which already leaves out
  what the running workspaces use, and prints one line naming a smaller
  profile when it does not fit (D30).
- **The skill** is `devenv/pdv/agents/skills/pdv/SKILL.md`, inside
  `devenv/pdv/agents/`, a Claude Code plugin; D68 named
  `agents/pdv/SKILL.md`. Claude gets it with `--plugin-dir` (the skill
  loads when a task needs it), opencode among the `instructions` of a
  copy of its MCP configuration in `.devenv/run/opencode.json`, Codex
  as `-c developer_instructions=…`. VS Code has no such option: `pdv
  agent vscode` prints a note, and `pdv help agents` the text. The paths
  are pdv's copy in the checkout (D64), which `pdv agent` refreshes.
- **`pdv jobs`** runs the query with the container's `psql` and its
  `PENPOT_DATABASE_*` and `PENPOT_TENANT`, so the host and the container
  read the same rows. A workspace on a deployed backend is refused.
- **`pdv report`** fills in the container, tenant, database, branch and
  commit, with placeholders for the last two when the workspace is
  down, and names pdv's commands where `ref/pdv`'s named its own.

**Why.**
- A marker, not an empty folder, says "not copied yet": an empty slot
  folder is also what a start killed before its copy leaves, and a slot
  folder is never taken as a copy without its `.git`.
- Claude's plugin folder is the one option that adds a skill for one
  session without writing in the checkout or the developer's
  configuration. opencode's `skills` paths are not in every version,
  and `instructions` is. Codex's skills folders are the developer's or
  the repository's, so the text goes as instructions.
- Postgres through the container keeps `jobs` one code path on both
  sides, with the values the backend itself uses.

**Left out.**
- A per-service memory table: the shipped profiles are the only
  measured sizes, and a guess per service would read as one.
- `pdv ws drop --ws N` removing a slot's folder, which section 5.8
  mentions for an interrupted start: dropping a folder can lose work,
  so it stays by hand, and the message says so.
- `scripts/ci` calling `pdv test` (item 4A.1) and `ref/pdv`'s kaocha
  selection, restart check and idle exit in `test-repl` (item 4A.2):
  they are pull requests to Penpot, not changes to this repository, and
  stay open in 4A until someone takes them there.

## D72. browse in the container: the relay's port the same on both sides, a browser profile per workspace

Date: 2026-12-21. Where: `new-devenv.md`, sections 5.13, 6.13, 8, 9
(spike 0.33) and phase 4E; `measurements/2026-12-21/browse-spike/`.

Spike 0.33 answered yes: browse in a workspace's container drives
Penpot in the developer's Chrome, canvas and hand-offs included. Item
4E.1 stands as D25 planned it, with three settings it did not name:

- **The relay's port is the same inside and outside.** The relay is
  pinned with `OPENCODE_BROWSER_PORT` to the host port it is published
  on, browse's fallback port `19990 + N`, and listens on every interface
  of the container (`browse set hostname 0.0.0.0`).
- **One browser profile per paired workspace.** The extension holds one
  relay at a time. It is the profile D65 already asks for sessions.
- **The certificate is a hand-off.** A profile that never opened the
  workspace stops on Chrome's warning, which browse cannot act on; the
  agent opens its tab first, then hands it over, and the person
  proceeds once per profile.
- **`pdv browser [--ws N]` sets the profile up** (item 4E.5): the
  developer's Chrome with a user data folder of pdv's own per
  workspace, the extension added with one click in the Chrome Web
  Store, then the pairing by the link `browse install` itself opens
  (`chrome-extension://<id>/welcome.html#code=…&port=…`).

**Why.** The pairing handshake puts the port in its proofs: a relay on
19988 published as 20005 refused the pairing ("wrong pairing code"),
and the same relay pinned to 20005 paired at once. Pairing one profile
with a second relay closed the first link ("Pairing changed") and
detached the first agent's tab; two profiles with two relays worked at
the same moment, in one file. The warning page could not be attached to,
and the hand-off got past it. The extension finds a relay by itself,
and takes a port from a pairing link, only on 19988 and 19990–19997,
so a port in that list makes the pairing one link; ws0 to ws5 fit in
it, and 19988 stays for an agent on the host. A user data folder of
pdv's own keeps the developer's profiles untouched and gives the
workspace its own cookies (D65).

**Left out.**
- A relay port from the `10000·N` scheme: the extension would neither
  find it nor take it from a link, and every pairing would need the
  address typed.
- Installing the extension with no click: branded Chrome ignores
  `--load-extension` since version 137, and a forced install is a
  machine-wide policy that needs root. Chromium or Chrome for Testing
  would take the flag, but they are not the developer's browser.
- A profile in the developer's own Chrome folder
  (`--profile-directory`): it appears among their profiles, and pdv
  would be writing in their browser's data.
- Port forwarding inside the container (a relay on 19988 behind a
  forwarder on the published port): the proof would still carry 19988.
- One relay on the host for every workspace: its HTTP API answers on the
  host's loopback only, which the container cannot reach, and every
  workspace's agent would share one browser's tabs.
- Trusting the workspaces' certificate in the developer's browser or
  system: it removes the warning for every profile, but changes the
  developer's machine. It can be documented as an option; the hand-off
  works without it.

## D73. Phase 4E's execution plan: the relay published on every start, browse installed when first used

Date: 2026-12-21. Where: `new-devenv-browser.md`; `new-devenv.md`,
section 5.13 and phase 4E.

**What.**
- Every start pdv makes publishes the workspace's relay port,
  `127.0.0.1:P:P` with `P = 19990 + N`, and sets `OPENCODE_BROWSER_PORT`
  and `OPENCODE_BROWSER_AUTO_UPDATE=off` in the container, from a
  compose file of pdv's own, as the nREPL overlay does for its port.
  manage.sh's starts do not add it; the parity harness accepts it as
  something pdv adds.
- `pdv browser` installs browse in the home volume the first time a
  workspace needs it, at the version pdv pins, with browse's install
  script (`--version --no-setup --no-modify-path`, checked against npm's
  SHA-512), until the image carries it (D48).
- An agent in the container gets browse's MCP entry from `browse
  install -a <clients>` run as `penpot`, in each client's user-level
  configuration in the home volume. A client whose configuration is the
  developer's folder mounted from the host is left out, with the entry
  printed.
- `pdv browser` tries Chrome's `--ignore-certificate-errors-spki-list`
  with the key of the certificate the image serves; when Chrome ignores
  it, the first visit stays a hand-off (D72).

**Why.**
- A port published only on request would need a `--recreate` the
  first time a workspace wants it, and costs nothing when nobody uses it.
- Installing at the first `pdv browser` keeps starts free of downloads
  and charges only the workspaces that use browse.
- The environment, not a configuration file, carries the port: every
  process in the container inherits it, an agent's `browse mcp`
  included, so nothing written can drift from the published port.
- Penpot's `.devenv/shared` and `.devenv/templates` serve the host's
  agents too, where the entry would start the host's browse on the
  container's port; and they are Penpot's files (D53).
- The certificate is Penpot's committed one, the same in every
  workspace; the flag trusts its key in pdv's folder alone.

**Left out.**
- browse in the image now: the image changes ship together, in phase 5
  (D48).
- A browse entry in the MCP files `pdv agent` writes for host clients:
  an agent on the host uses the host's browse, paired with the
  developer's own profile.
- Firefox, Windows and WSL, and a remote workspace: in the plan's
  "Left for later".

## D74. The `browser` service and the e2e report: spikes 0.24 to 0.26

Date: 2026-12-21. Where: `new-devenv.md`, sections 5.13, 8, 9 (spikes
0.24 to 0.26) and phase 4E; `measurements/2026-12-21/browser-service-spikes/`.

The three spikes before items 4E.2 to 4E.4 answered yes, on ws5, by
hand. The design of section 5.13 stands, with these settings:

- **The browser is the image's Chrome for Testing, headless, with
  `--disable-dev-shm-usage` and a window size** (`1440,900`). It draws Penpot's wasm canvas with WebGL2
  on SwiftShader, with no GPU flag and no virtual display. It trusts the
  workspace's certificate by its key, as `pdv browser`'s window does
  (D73).
- **It opens the public URI, which Caddy also serves inside the
  container.** The application builds its websockets from that URI.
- **The debugging port is forwarded by a small process in the
  container**, Node or Python, from the container's interface at
  `9222 + 10000·N` to Chrome's loopback port, and published on loopback
  at the same number. No `Host` rewrite.
- **The report is served under `/playwright-report/` by the workspace's
  nginx and printed with the plain HTTP port's address**
  (`http://localhost:13450/playwright-report/` for ws1).

**Why.** Without `--disable-dev-shm-usage` the first page failed
(`net::ERR_INSUFFICIENT_RESOURCES`): `/dev/shm` is Docker's 64 MiB.
Opened at `localhost:3449`, the application's websockets went to the
public port and failed; with Caddy on both, no console error. Chrome 151
ignores `--remote-debugging-address` and listens on loopback, where a
published port does not reach; it takes a `Host` of `localhost` or an
IP with any port and builds its WebSocket links from it, so a plain TCP
forward with the same number on both sides gave working links, a
screencast and input from the host, and `chrome://inspect` in the
developer's Chrome showed the page live and passed a click. With no
window size a headless page is 780×437, and the onboarding dialog's
button was out of reach. The trace viewer needs a service
worker, which Chrome refuses over HTTPS when it does not trust the
certificate, and allows on `http://localhost`. Memory: 0.5 GiB started,
2.1 GiB with one Penpot file open.

**Left out.**
- nginx as the forwarder: the image's nginx is built with `stream` as a
  dynamic module that is not installed; a `location` in Penpot's server
  would put the debugging port, full control of the browser, on the
  public all-interfaces port. Installing `libnginx-mod-stream` or
  `socat` is an image change (D48), not needed for a process this small.
- The virtual display (`Xvfb`, in the image) and a headed browser:
  headless rendered the canvas.
- `--enable-gpu` or `--enable-unsafe-swiftshader`: not needed in
  Chrome 151 headless.
- The report over HTTPS only: the trace viewer would work only in a
  browser that trusts the certificate.
- A Docker `shm_size` for the container: it changes every start of every
  workspace for a service that is off by default; the flag is the
  browser's own.

## D75. Phase 4E's second execution plan: the browser's port, the report's folder

Date: 2026-12-21. Where: `new-devenv-browser-service.md`;
`new-devenv.md`, section 5.13 and phase 4E.

Items 4E.2 to 4E.4 get their execution plan, on the settings of D74:

- **The debugging port is `9223 + 10000·N`, published on loopback on
  every start pdv makes, at the same number inside.** Chrome stays on
  `127.0.0.1:9222` in the container, and a forwarder of pdv's, run by
  the service, listens on the published number.
- **`pdv agent` points a host agent's Playwright entry at that port
  while the service is ready**, in the files and options it generates;
  otherwise the entry stays on the developer's own Chrome at 9222.
- **The screenshot needs the service running**; it does not start it.
- **The report goes to the workspace checkout's
  `.devenv/run/playwright-report/`**, served by a `location` pdv adds
  to the container's nginx when it is missing, and printed with the
  plain HTTP port's address.
- **`test e2e` is a module of `pdv test`**: Penpot's setup and lock,
  the `list`, `html` and `json` reporters, the frontend ensured in
  whatever mode it runs.

**Why.** Section 5.13 named 9222 for ws0, but 9222 on the host is the
Chrome developers start by hand for Penpot's shared Playwright entry:
a publish there fails ws0's start while that Chrome runs, and would
silently swap it for the headless one otherwise. 9223 keeps every
workspace on the `10000·N` scheme up to ws5, the last slot. Chrome
listening on 9222 inside means agents in the container need no
configuration: Penpot's entry already names it. Publishing on every
start, as for browse's relay (D73), costs nothing until the service
runs and saves a recreate. A fixed report folder does not depend on
which checkout `pdv serve` selected or which worktree ran the tests.

**Left out.**
- Publishing the port only when the service starts: a running
  container cannot gain a port without a recreate.
- Penpot's `frontend/playwright-report/` as the folder: nginx would need
  to follow the served checkout, and a worktree's run would not show.
- An nginx `include` of pdv's for the location: the image's
  configuration has none at server level other than the served
  checkout's file, which `select-worktree` rewrites whole.
- The screenshot through the frontend's Playwright: it exists only
  after the frontend's setup; Node 22 speaks CDP with what it has.


## D76. Phase 4B's last execution plan: tables checked, settings re-read at a service start, configured flags after `_env`

Date: 2026-12-22. Where: `new-devenv-config.md`, `new-devenv.md`,
sections 5.3, 7 (phase 4B), 8 and 9 (spike 0.30).

Spike 0.30 answered yes for the page: a `penpotFlags` change in
`config.js` reaches it with a reload, since nginx serves the file
`no-store`. The web worker never reads the file, so the three flags its
code reads stay at Penpot's defaults there, in the devenv as in
production. The rest of 4B gets its execution plan:

- **Every table of the developer's file is known or an error**, as
  every key already is.
- **`[defaults] services`**, from the design's key table, lands: a
  list of its own for plain `pdv ws start`, not with `profile`.
- **Modes stay in the service list.** `[frontend] mode`, `[exporter]
  mode` and `[backend] mode` leave the key table, and so does
  `[backend] remote_uri`: `backend_uri` with `backend:remote` shipped
  in its place.
- **A service started from the host reads the developer's file
  again**, with the start's recorded choices, and rewrites
  `config.env`; in the container `config.env` is used as written.
- **The configured flags come after `_env`'s base and before
  `_env.local`**, through pdv's copy of develop's `start-dev`, compared
  with the branch's as the exporter's start is (D53). The backend reads
  `PENPOT_FLAGS` into a set (`[::sm/set :string]` in `app.config`), so
  order alone decides nothing there: with both `enable-backend-asserts`
  and `disable-backend-asserts`, the set's order kept the first (found
  live on ws5, 2026-12-22). With configured flags, the start keeps only
  each flag's last word.
- **`config.js` follows the flags at every frontend start from the
  host, and `enable-mcp` at every `mcp` start**; each rewrite says to
  reload open tabs.
- **`[agents] default_profile`** is read; `--profile` still wins.

**Why.** Section 5.3 promised that a changed setting applies at the
next start of its service and that the configured flags follow the
devenv's base; neither held, since `config.env` was written only when
the session started and `_env` puts the incoming list first. A
misspelt table was silently ignored, against the rule that a mistake is
an error. Modes in keys would be a second place for what the service
list says (D60). `_env.local` is the developer's hand-written file, and
keeping it last keeps what it does today.

**Left out.**
- `config.env` read by the windows themselves at each start: the host
  must resolve the developer's file, which the container cannot see,
  so the host writes it before the window opens.
- An `_env.local` written by pdv: it is the developer's file, ignored by
  git, and may already exist.
- A `clojure` wrapper on the `PATH` to add the words: it works on any
  `start-dev`, but hides what runs; the copy is checked against develop.
- Worker flags through pdv: the worker does not load `config.js`;
  only Penpot can send them.
- `[serena]` keys and `[backend] db_pool`: left for a measurement and
  for a need.

## D77. Spike 0.23: a database of its own works; no version lockout; a copy can be proven

Date: 2026-12-22. Where: `new-devenv.md`, sections 5.14, 7 (phase 4C),
8 and 9 (spike 0.23); `measurements/2026-12-22/spike-0.23/`.

On ws5, by hand:

- **A database and bucket of their own need two variables.** With
  `PENPOT_DATABASE_URI` and `PENPOT_OBJECTS_STORAGE_S3_BUCKET` set, the
  backend applies its migrations to an empty database, leaves a
  `devenv_meta` table made beforehand alone, and `_env`'s
  `setup_s3_bucket` makes the bucket. `start-dev` sources `_env.local`
  after the container's environment, so a backend start can set them
  without recreating the container. Which way pdv sets them is the 4C
  execution plan's to decide.
- **The seed runs over the backend's nREPL** with Penpot's own
  functions, as `ref/pdv`'s `seed.clj` does. On develop,
  `create-access-token` takes five arguments. The token works against the
  API from the host and from the container.
- **No lockout: older code rewrites a newer file.** `get-file` migrates
  a file whose version differs from the code's, saves it at the code's
  version, and only then runs `check-version!`. A file at version 68
  opened from develop with no error and was stored at 67. A file with an
  unknown named migration opened and kept the name. So sharing's cost 2
  in section 5.14 changes from "unreadable" to "rewritten by code that
  does not know its shape", which is a reason for `own` as strong as
  before. Versions have stayed at 67 since January 2025, and data
  changes are named migrations.
- **`db verify` as designed works.** The read-only open does not
  write: a version-68 file stays at 68. A file broken on purpose fails
  with its schema path, the same on a second run. A newer version alone
  does not make a file fail, so the 4C check uses a file the branch's
  schema refuses.
- **`db clone`'s method and its first check work.** The method is
  `pg_dump`, then the bucket copy, then a check that every live
  `storage_object` row has its object in the copy's bucket, keyed by
  `id->path`.
  - The storage clean-up running during the dump did not disturb it.
  - The check failed with exit 3 when an object was removed between
    the dump and the copy.
  - The backend ran on the copy and served its images.
  - A migration made to fail stopped the backend and left nothing in
    the copy, since the steps run in one transaction.
  - The source was never touched.

  `db clone` still waits until `own` has shipped.

**Left out.**

- A separate Postgres per workspace: the shared one took a database
  of its own with no change.
- Turning the lockout into a reason of its own: Penpot's code does not
  refuse the file.

## D78. Phase 4C's execution plan: the database in the session, made and seeded by the backend's start

Date: 2026-12-22. Where: `new-devenv-db.md`, `new-devenv.md`, sections
7 (phase 4C) and 8.

From spike 0.23 (D77), phase 4C gets its execution plan:

- **The database is a session variable, not a container one.**
  - pdv records one name, `PENPOT_DEVENV_DATABASE`.
  - It sets `PENPOT_DATABASE_URI`, `PENPOT_OBJECTS_STORAGE_S3_BUCKET`
    and `PENPOT_DB_NAME` in the workspace's tmux session and in
    `config.env`. For `shared` it sets none of them.
  - `_env` sets neither of the backend's two variables. So the values
    reach develop's `start-dev`, a branch's own, and `_env.local` after
    them, with no recreate.
  - `PENPOT_DB_NAME` makes Penpot's `scripts/psql` follow the workspace
    without a change to it (D53).
- **Where the choice is made.** `--db` on `ws start` and `agent`, and a
  `database` key in `[defaults]`, a profile and `[ws.N]`, in section
  5.3's order. `last_start` keeps the flag.
- **`backend-start` creates and seeds.** The creation runs before the
  JVM, on every start from either side. The seed runs in the background
  until `/readyz` answers, and only when the database is unseeded or
  `agent.json` does not match it. No step on the host waits for the
  backend.
- **Switching a running workspace** records the new database and
  restarts its backend, printing the change.
- **`db drop` refuses** four kinds of database:
  - one any workspace records;
  - one with open connections;
  - `penpot`;
  - one without `devenv_meta`, since a database made by hand is not
    pdv's to remove.
- **`db reset` and `db drop` ask** unless `--yes`.
- **Sessions stay D65's.** `pdv browser --ws N` already gives a
  workspace its own Chrome folder. A start on a database of its own says
  to use it.

**Left out.**

- The variables in the compose file: a change would need `--recreate`,
  and the parity harness's container would change.
- Creating the database from the host, through the infra's Postgres
  container: it would miss a start from inside the container.
- A seed step that `ws start` waits for: it would hold the start for
  the backend's whole boot.
- A copy of `scripts/psql` in pdv: Penpot's already reads the
  variable.

**Found while building it** (2026-12-22):

- **The seed needs a retry.** The backend's `/readyz` answers a moment
  before its nREPL server opens, so `db-seed` retries a refused
  connection for up to three minutes.
- **Each workspace's token is named after its tenant**
  (`devenv-wsN`), so two workspaces on one named database keep their
  own.
- **`agent.json`'s host address** is the container's
  `PENPOT_PUBLIC_URI`, which every start already sets; no variable of
  pdv's is needed.
- **`pdv ws exec` passes the database's variables too**, from
  `config.env`: a `docker exec` shell does not inherit the tmux
  session's environment.
- **`db drop` refuses a database pdv did not make.** A start may use
  a hand-made database with `--db NAME`, as it is, but pdv never marks
  it as its own.

## D79. Spike 0.22: one pnpm store, linked on the host when a checkout is copied

Date: 2026-12-23. Where: `new-devenv.md`, sections 5 (item 3 of the
disk changes), 7 (phase 4D), 8 and 9 (spike 0.22);
`measurements/2026-12-23/spike-0.22/`.

In throwaway containers on sample checkouts of the frontend:

- **A store on a mount of its own costs more than today.** Hard links
  do not cross mount points, even between two bind mounts of one file
  system, so pnpm copies every package into `node_modules`: 585 MB for
  the frontend, about 1.6 GB over all modules, against today's 1.2 GB
  store per checkout.
- **Linking on the host works with today's mounts.** `cp -al` of a
  store's `v11/files/` into another checkout's `.pnpm-store` takes
  0.4 s; the install in the container then hard-links from it as from
  its own store, offline, and the second checkout's `node_modules` adds
  52 MB.
- **`index.db` is copied.** pnpm 12's store index is a SQLite file that
  installs rewrite; linked, two stores would share one index. With it
  copied, a package added in one store stays out of the other. The
  files are named by their content's hash and never rewritten.
- **The existing stores are mostly main's.** ws1, ws2, ws3 and ws5
  hold about 4.3 GiB of the same files as the main checkout's store.

Decided: 4D.2 is the host-side link. When pdv copies a checkout into a
slot, it links the source's store files into the copy's `.pnpm-store`
and copies `index.db`; for existing workspaces, store files that main's
store holds at the same path become links. Different file systems fall
back to today's own store.

Left out:

- **The store on its own mount** (`pnpm_config_store_dir`, as the
  worktrees use): pnpm copies instead of linking.
- **One mount above every checkout:** links work, but every container
  would see every workspace's files.
- **pnpm's global store in the home volume:** a volume is a mount of its
  own, so the same copy.

Costs: a file edited in place under `node_modules` changes every
checkout that shares it, as it already changes a checkout's store and
worktrees, and as pnpm's global store does by design; `du` must count
shared blocks once.

## D80. Phase 4D's execution plan: remotes for pdv's copies, the store linked at the copy, `dedupe`, `du` and `clean`

Date: 2026-12-23. Where: `new-devenv-disk.md`; `new-devenv.md`,
sections 5.11 (item 4), 7 (phase 4D) and 8.

- **A remote only for the copies pdv makes.** At the copy and at each
  start, the main checkout gets `wsN` with the copy's host path, a fetch
  of `wsN/*` and the mark `remote.wsN.pdv = true`. A remote of that name
  without the mark is the developer's and stays. A linked slot is the
  developer's own clone: pdv adds nothing for it. Marked remotes whose
  folder is gone are dropped, so `git fetch --all` keeps working.
  Develop's `manage.sh` registers no remote, whatever section 5.11 said.
- **The fetch must run nothing of the copy's.** The container writes
  the copy's `.git`, and the host's git reads it on a fetch. A test
  sets a hook, `core.fsmonitor` and `uploadpack.packObjectsHook` in a
  copy and checks that none runs.
- **`--branch REF` only when a copy is made**, from a commit the main
  checkout has, on `wsN/NAME`, without ws0's working files. It is not
  kept for later starts.
- **The store is linked inside `workspace.sync`** (D79): `files/`
  linked and `index.db` copied for a new store; same-path files
  linked and `index.db` kept for an existing one. `EXDEV` falls back to
  today's store.
- **`pdv dedupe` for stores made before**, run by the developer: the
  pass rewrites files in a live checkout's store, so it is a command,
  not a side effect of a start. `--all` covers pdv's copies; a linked
  slot only when named.
- **`du` counts with one `du -sk` run**, main's store first, so a
  linked file counts once; volumes from `docker system df -v`.
- **`clean` removes only what is rebuilt or downloaded again**, by
  category, with the size shown and a confirmation; the categories a
  running service uses need the workspace stopped.

Left out:

- Remotes for linked slots: they are clones the developer manages.
- Fetching every branch of a copy: the copy holds the main checkout's
  branches too, which would only repeat.
- Linking the store at every start: a start would rewrite a store's
  files without being asked.
- A Python walk for `du`: slower for the same count.

**Found while building it** (2026-12-23):

- **`dedupe` relinks `node_modules` too.** pnpm hard-links them from
  the store, so replacing the store's files alone freed nothing on
  ws5. Each `node_modules` file is linked to the main store's file named
  by its content's SHA-512.
- **Pruning a remote keeps its fetched branches**: only the config
  section goes.
- **`clean` never removes a path that holds a tracked file**: the first
  `caches` list took `.clj-kondo/`, which holds Penpot's lint
  configuration. The caches are `.lsp/.cache` and `.clj-kondo/.cache`.
- **`clean` removes through a one-shot container**, as root, so files
  the container's uid wrote go too.
- **`du` has a `tmp` category**, shown and never cleaned.

