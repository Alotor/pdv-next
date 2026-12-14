# devenv: pdv's code

`pdv` is the Penpot devenv command (`plans/new-devenv.md`, sections 5.2
and 5.17). Python 3.11 or newer, the standard library only. This folder
moves to `devenv/` at the root of the Penpot repository as it is.

## Layout

| Path | What it is |
|---|---|
| `launcher` | The command on the `PATH`. It finds the checkout and runs that checkout's `main.py`. Parseable by old Pythons, so it can say which version is needed. |
| `install` | Copies the launcher to `~/.local/bin/pdv` (or `$PDV_BIN_DIR/pdv`). Optional: `./pdv` runs without it. |
| `main.py` | The entry point the launcher runs. |
| `pdv/cli.py` | Argument parsing: command groups, help on every path, the closest name for a slip (exit 2). |
| `pdv/command.py` | `Command`, which a command module declares; `PdvError`; shared arguments such as `--ws`. |
| `pdv/context.py` | `Context`, what every command receives: the checkout, its defaults, the workspace default, compose calls. |
| `pdv/instance.py` | `Instance(n)`: names, ports, paths and database numbers of wsN. Pure. |
| `pdv/compose.py` | The `docker compose` calls for the infra and for an instance, with manage.sh's exact environment. |
| `pdv/defaults.py` | `docker/devenv/defaults.env`, read as manage.sh reads it. |
| `pdv/runner.py` | Runs external commands; every command goes through `ctx.run`, so tests can replace it. |
| `pdv/docker.py` | Docker calls: container state, image, network, exec, compose (`ctx.docker`). |
| `pdv/infra.py` | The shared infra, and each workspace's test database on it. |
| `pdv/tmux.py` | The session inside a container: waiting for it, attaching. |
| `pdv/agents.py` | The MCP configuration files of the coding agents. |
| `pdv/commands/` | One module per command, found by themselves. |
| `tests/` | Unit tests. `tests/fake.py` has a fake runner and a sandbox checkout for testing commands without Docker; `tests/record-manage-sh` records manage.sh's compose calls into `tests/fixtures/`. |

## Running it

```bash
python3 -m unittest discover -s devenv      # the tests
devenv/install                              # pdv on the PATH, once (optional)
```

In Penpot, `./pdv` at the checkout's root is a link to `devenv/launcher`:
it runs without installing, and acts on its own checkout from any
directory (D31).

While the code lives outside Penpot, the checkout has no `devenv/` of its
own. `PDV_DEVENV_DIR` makes the launcher run this folder's code against
any checkout, and this repository's `./pdv` sets it:

```bash
./pdv --repo ~/src/penpot debug compose --ws 1
cd ~/.penpot/penpot_workspaces/ws2 && ~/projects/pdv-next/pdv debug compose   # ws2 by default
PDV_DEVENV_DIR=~/projects/pdv-next/devenv pdv debug compose                    # the installed launcher
```

To have `pdv` on the `PATH` while developing, link this repository's
wrapper instead of installing the launcher: `ln -sf "$PWD/pdv"
~/.local/bin/pdv`. Changes to the code and to the launcher then apply
with no reinstall.

## Adding a command

Create one module in `pdv/commands/`, named after the command
(`ws_start.py` for `pdv ws start`), that declares `COMMAND`:

```python
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--recreate", action="store_true", help="remove the container first")


def run(ctx, args):
    n = ctx.ws(args.ws)                  # validates --ws; the default when absent
    inst = ctx.instance(n)               # names, ports, paths
    ctx.compose_instance(n, "up", "-d", "main").run(check=True)
    return 0


COMMAND = Command(path=("ws", "start"), summary="bring one workspace up", run=run, arguments=arguments, order=1)
```

- `path` is the command's words; a group (`ws`, `svc`, `image`) appears
  in the help when it has a command, with its line from `cli.GROUPS`.
- `order` sorts the command among its siblings in the help.
- Return the exit status. Raise `PdvError(message, status)` to stop with
  one line; a bad `--ws` exits 2 by itself.
- Unknown flags, mistyped names and extra arguments are refused before
  `run` is called.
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
