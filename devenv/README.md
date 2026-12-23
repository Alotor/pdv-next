# devenv: pdv's code

`pdv` is the Penpot devenv command (`plans/new-devenv.md`, sections 5.2
and 5.17). Python 3.11 or newer, the standard library only. It lives in
this repository, not in Penpot (D39).

## Layout

| Path | What it is |
|---|---|
| `launcher` | The command on the `PATH`. It finds the checkout and runs the `main.py` beside it, following links. Parseable by old Pythons, so it can say which version is needed. |
| `install` | Links `~/.local/bin/pdv` (or `$PDV_BIN_DIR/pdv`) to the launcher. Optional: `./pdv`, the same link at the repository's root, runs without it. |
| `main.py` | The entry point the launcher runs. |
| `pdv/cli.py` | Argument parsing: command groups, help on every path, the closest name for a slip (exit 2). |
| `pdv/command.py` | `Command`, which a command module declares; `PdvError`; shared arguments such as `--ws`. |
| `pdv/context.py` | `Context`, what every command receives: the checkout, its defaults, the workspace default, compose calls. |
| `pdv/instance.py` | `Instance(n)`: names, ports, paths and database numbers of wsN. Pure. |
| `pdv/compose.py` | The `docker compose` calls for the infra and for an instance, with manage.sh's exact environment. |
| `pdv/defaults.py` | `docker/devenv/defaults.env`, read as manage.sh reads it. |
| `pdv/runner.py` | Runs external commands; every command goes through `ctx.run`, so tests can replace it. |
| `pdv/docker.py` | Docker calls: container state, image, network, exec, compose (`ctx.docker`). |
| `pdv/infra.py` | The shared infra, and each workspace's test database on it; which starts need it, and which running workspaces still do (D66). |
| `pdv/tmux.py` | The session inside a container: waiting for it, attaching, its windows and panes, piping a pane to a file; the status window and the keys pdv binds (prefix S, prefix A). |
| `pdv/memory.py` | The resident memory of each window's process trees, and the container's, for `svc status`. |
| `pdv/stamps.py` | Each service's dependency stamp in `.devenv/run/`, taken at its start; the files changed since (section 5.6). |
| `pdv/selfcopy.py` | pdv inside the container: its code copied into the checkout's `.devenv/pdv/`, and the link on the container's `PATH` (D64). |
| `pdv/agents.py` | The MCP configuration files of the coding agents. |
| `pdv/agents/` | pdv's skills for coding agents, inside a Claude Code plugin (`.claude-plugin/plugin.json`): `skills/pdv/SKILL.md` (D68, D71), and `skills/pr-tests/SKILL.md`, a pull request's user tests with browse (D73). |
| `pdv/skill.py` | The skill's text, and how each client gets it: Claude's `--plugin-dir`, opencode's `instructions`, Codex's `developer_instructions`; `pdv help agents`. |
| `pdv/browse.py` | browse in a workspace's container: the pinned version installed in the home volume, its MCP entry for the agents there, the pairing by link; the workspace's Chrome folder and the certificate key it trusts (D72, D73). |
| `pdv/compose/browse.yml` | pdv's own compose file: browse's relay port `19990 + N` published on loopback, the same inside, with `OPENCODE_BROWSER_PORT` (D73). |
| `pdv/compose/browser.yml` | pdv's own compose file: the `browser` service's debugging port `9223 + 10000·N` published on loopback, the same inside, in `PDV_BROWSER_PORT` (D75). |
| `pdv/report.py` | `pdv test e2e`'s report: its folder in `.devenv/run/`, the `location` added to the container's nginx, the failed tests read from Playwright's JSON report. |
| `pdv/slots.py` | `--ws new`: the lowest slot never used, taken under `slots.lock` with its folder and a marker until its copy is complete (section 5.8). |
| `pdv/confirm.py` | A start's estimated memory against the host's, in one line (D30), and the developer's yes before a start `--ws new` or `pdv agent` makes. |
| `pdv/image.py` | Whether a container or the local image is behind; the registry answer cached for 12 hours. |
| `pdv/config.py` | The developer's `~/.config/pdv/config.toml`: profiles, flags, `[container]`, `[ws.N]`, and resolve for `pdv config`. |
| `pdv/profiles.py` | Shipped service profiles for `ws start --profile`. |
| `pdv/config_js.py` | `config.js`: write when missing, or managed rewrite when flags are configured. |
| `pdv/config_env.py` | `<workspace>/.devenv/config.env`, written atomically at `ws start`, and again by a service start that finds the developer's file changed (`refresh.py`). |
| `pdv/refresh.py` | A service started from the host reads `config.toml` again with the start's recorded options and environment: `config.env`, tmux's environment and `config.js` follow; the mcp service brings `enable-mcp` (D76). |
| `pdv/databases.py` | The shared Postgres for `pdv db`: psql from the host (the infra's container) or inside a workspace's, the databases with their `devenv_meta`, and which workspace's `config.env` records each (D78). |
| `pdv/remotes.py` | The git remote `wsN` in the main checkout for each copy pdv makes, marked `remote.wsN.pdv`; pruned when its folder is gone (D80). |
| `pdv/store.py` | A copy's pnpm store linked to the main checkout's on the host: a new store's files linked and `index.db` copied, an existing one's files and `node_modules` relinked by content hash (D79, D80). |
| `pdv/disk.py` | The categories of `pdv du` and `pdv clean`, one `du -sk` run over every path, the volumes' sizes from `docker system df -v`. |
| `pdv/mounts.py` | Extra host directories, `--mount` and `mounts`: parsed, checked, written to `.devenv/run/mounts.yml`, which labels the container with them (D63). |
| `pdv/rootless.py` | Rootless Docker: the container user's write access to the mounted tree, granted with ACLs. |
| `pdv/workspace.py` | wsN's copy of the live repository, and the checks of workdir mode. |
| `pdv/services.py` | The services: their names, windows, start lines and needs; each start's windows, opened by pdv itself, with pdv's watch scripts when the recipe allows (D52, D53); and the start, stop, status and ensure behind `pdv svc`. |
| `pdv/readiness.py` | The readiness probe of each service, for `svc status` and `svc ensure`. |
| `pdv/logs.py` | The service logs in `.devenv/logs/`: piping a window into them, reading them by time. |
| `pdv/locks.py` | A `flock` per service in `.devenv/locks/`, so two starts of one service do not race. |
| `pdv/devenv_dir.py` | The paths under the checkout's `.devenv/`, from the host and from the container. |
| `pdv/permissions.py` | The build and cache paths `penpot` must be able to write, and their repair. |
| `pdv/remote_backend.py` | `--backend-uri`: the container's nginx rewritten to send the API to a deployed backend. |
| `pdv/workspaces.py` | The rows of `pdv ws list` and `pdv status`, one per workspace container or slot; `status`'s with no checkout, each workspace's ports from its own. |
| `pdv/worktrees.py` | A checkout's worktrees, in its `.worktrees/` (D55, D57): the layout, the git version checks on both sides, the ignore rule, what a new worktree links and copies from the checkout, the rows of `pdv wt list`. |
| `pdv/last_start.py` | The options a workspace's container was started with, which a start that finds the container still there reuses, and the environment it read, for `refresh.py`. |
| `pdv/settings.py` | The settings pdv gives the watch scripts, unless the caller set them: heap limits, the exporter's collector, the watch's install, the kept compile caches (D42, D44, D47, D53). |
| `pdv/serve.py` | `pdv serve`: the checkout nginx serves, found and selected with pdv's copy of Penpot's `select-worktree`, built first or watched (D54, D57). |
| `pdv/recipes.py` | Whether the branch's watch recipe is develop's, which pdv's watch scripts copy, and their install in `.devenv/bin/` (D53). |
| `pdv/scripts/` | pdv's scripts, installed in each checkout's `.devenv/bin/`: the watches `frontend-watch` (also storybook's and the tests' builds on its server), `exporter-watch`, `exporter-run` (`exporter:run`), `backend-start` (develop's `start-dev` with the configured flags after `_env`'s, D76) and `watch-cache`; `frontend-build` and `select-worktree` for `pdv serve`; `run-tests` for `pdv test`; `nrepl-eval`, pdv's nREPL client, which stays connected in the storybook and tests windows to print their builds' later compiles; `status-window` and `service-menu` for tmux; `browser-start` and `browser-forward` for the `browser` service, `browser-screenshot` for its pictures; `db-ensure`, which `backend-start` runs to make a workspace's own database, `db-seed` and `seed.clj`, the default seed it runs in the background once the backend answers, and `verify.clj` for `pdv db verify` (D78). |
| `pdv/commands/` | One module per command, found by themselves. |
| `tests/` | Unit tests. `tests/fake.py` has a fake runner and a sandbox checkout for testing commands without Docker; `tests/record-manage-sh` records manage.sh's compose calls into `tests/fixtures/`. |

## Commands

| Module | Command |
|---|---|
| `pdv/commands/ws_start.py` | `pdv ws start`: image, network, copy, infra, test database, container, remote backend, tmux session, URLs |
| `pdv/commands/status.py` | `pdv status` |
| `pdv/commands/ws_list.py` | `pdv ws list` |
| `pdv/commands/ws_status.py` | `pdv ws status` |
| `pdv/commands/ws_link.py`, `ws_unlink.py` | `pdv ws link`, `pdv ws unlink` |
| `pdv/commands/ws_stop.py` | `pdv ws stop`, `pdv ws stop --all` |
| `pdv/commands/ws_attach.py` | `pdv ws attach` |
| `pdv/commands/ws_logs.py` | `pdv ws logs` |
| `pdv/commands/ws_exec.py` | `pdv ws exec` |
| `pdv/commands/ws_drop.py` | `pdv ws drop`, `pdv ws drop --all` |
| `pdv/commands/svc_status.py` | `pdv svc status` |
| `pdv/commands/svc_start.py` | `pdv svc start` |
| `pdv/commands/svc_ensure.py` | `pdv svc ensure` |
| `pdv/commands/svc_stop.py` | `pdv svc stop` |
| `pdv/commands/svc_restart.py` | `pdv svc restart` |
| `pdv/commands/svc_logs.py` | `pdv svc logs` |
| `pdv/commands/svc_fix_permissions.py` | `pdv svc fix-permissions` |
| `pdv/commands/serve.py` | `pdv serve` |
| `pdv/commands/wt_new.py`, `wt_list.py`, `wt_rm.py` | `pdv wt new`, `pdv wt list`, `pdv wt rm` |
| `pdv/commands/agent.py` | `pdv agent`, starting the workspace first when it is down or new |
| `pdv/commands/test.py` | `pdv test`, `pdv test e2e` included |
| `pdv/commands/svc_browser_screenshot.py` | `pdv svc browser screenshot` |
| `pdv/commands/jobs.py` | `pdv jobs` |
| `pdv/commands/report.py` | `pdv report` |
| `pdv/commands/du.py`, `clean.py`, `dedupe.py` | `pdv du`, `pdv clean`, `pdv dedupe` |
| `pdv/commands/browser.py` | `pdv browser`: the workspace's own Chrome window, paired with browse |
| `pdv/commands/config_show.py` | `pdv config`: resolved settings and their source |
| `pdv/commands/profiles_list.py` | `pdv profiles list` |
| `pdv/commands/image_pull.py` | `pdv image pull` |
| `pdv/commands/image_build.py` | `pdv image build` |
| `pdv/commands/debug_compose.py` | `pdv debug compose`, hidden: the checkout found and the compose calls pdv would make |

How to use them is in the top-level `README.md`.

## Running it

```bash
python3 -m unittest discover -s devenv      # the tests, before each commit
./pdv --repo ~/src/penpot help              # pdv, uninstalled
devenv/install                              # pdv on the PATH, following this repository
```

`./pdv` and the installed `~/.local/bin/pdv` are links to
`devenv/launcher`, which runs the code beside it against the checkout it
finds, so changes apply with no reinstall. A Penpot checkout has no
`devenv/` of its own and needs none. `PDV_DEVENV_DIR` runs another
folder's code instead, for trying a second copy of pdv:

```bash
./pdv --repo ~/src/penpot debug compose --ws 1
cd ~/.penpot/penpot_workspaces/ws2 && pdv debug compose          # ws2 by default
PDV_DEVENV_DIR=~/other/pdv/devenv pdv help                       # another copy's code
```

## Adding a command

Create one module in `pdv/commands/`, named after the command
(`ws_restart.py` for `pdv ws restart`), that declares `COMMAND`:

```python
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)


def run(ctx, args):
    n = ctx.ws(args.ws)                  # validates --ws; the copy's own number when absent
    inst = ctx.instance(n)               # names, ports, paths
    if ctx.docker.state(inst.container) != "running":
        raise PdvError(f"[{inst.name}] is not running")
    return ctx.docker.compose(ctx.compose_instance(n, "restart", "main")).returncode


COMMAND = Command(path=("ws", "restart"), summary="restart a workspace's container", run=run,
                  arguments=arguments, order=4)
```

- `path` is the command's words; a group (`ws`, `svc`, `image`) appears
  in the help when it has a command, with its line from `cli.GROUPS`.
- `order` sorts the command among its siblings in the help.
- Return the exit status. Raise `PdvError(message, status)` to stop with
  one line; a bad `--ws` exits 2 by itself.
- Unknown flags, mistyped names and extra arguments are refused before
  `run` is called.
- Run external commands through `ctx.run` or `ctx.docker`, never
  `subprocess` directly, so tests can replace them.
- Put logic that two commands share in a module of `pdv/` (for example
  `pdv/docker.py`, `pdv/tmux.py`), not in a command module.
- Every command gets a test in `tests/`, with `tests/fake.py`'s `FakeRunner`
  and `Sandbox`; anything pure gets unit tests.
- The default workspace is the copy pdv runs from (D32); use `ctx.ws(args.ws)`
  and never assume ws0.

## Conventions

- Files that host and container share are written to a temporary name and
  renamed; locks are `flock` on dedicated files (section 5.2).
- Compose calls go through `pdv/compose.py`, so their environment matches
  manage.sh's; `tests/test_compose.py` checks it against the recording.
- manage.sh is frozen (D22): nothing here changes it, and a change to a
  file both use keeps `./manage.sh run-devenv` working.
