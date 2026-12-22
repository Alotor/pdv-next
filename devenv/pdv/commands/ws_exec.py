"""`pdv ws exec`: run a command in a workspace's container, as penpot."""

import argparse
import os
import sys
from pathlib import Path

from .. import services, settings
from ..command import Command, PdvError, add_ws

CHECKOUT_MOUNT = "/home/penpot/penpot"
# Loads the image's bashrc (emsdk, the JDK, cargo, pnpm on the PATH) and runs the arguments.
WITH_BASHRC = 'source "$HOME/.bashrc" >/dev/null 2>&1; exec "$@"'
TEST_HEAP = "PENPOT_DEVENV_TEST_HEAP"


def arguments(parser):
    add_ws(parser)
    parser.add_argument("command", nargs=argparse.REMAINDER, metavar="-- COMMAND",
                        help="the command and its arguments, after --")


def strip_separator(words: list[str]) -> list[str]:
    return words[1:] if words[:1] == ["--"] else words


def container_dir(cwd: Path, source: Path) -> str:
    """The container directory that matches the caller's, when it is inside the checkout."""
    try:
        rel = cwd.resolve().relative_to(source.resolve())
    except (OSError, ValueError):
        return CHECKOUT_MOUNT
    return f"{CHECKOUT_MOUNT}/{rel}" if rel.parts else CHECKOUT_MOUNT


def run(ctx, args):
    command = strip_separator(args.command)
    if not command:
        raise PdvError("ws exec needs a command: pdv ws exec [--ws N] -- COMMAND [ARGS...]", 2)
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    flag = "" if n == 0 else f" --ws {n}"
    if ctx.docker.state(inst.container) != "running":
        raise PdvError(f"[{inst.name}] is not running; start it with `pdv ws start{flag}`")
    source = Path(ctx.docker.mount_source(inst.container, CHECKOUT_MOUNT) or inst.source_path)
    terminal = sys.stdin.isatty() and sys.stdout.isatty()
    return ctx.docker.exec(inst.container, "bash", "-c", WITH_BASHRC, "pdv", *command,
                           user="penpot", workdir=container_dir(Path(os.getcwd()), source),
                           env=exec_env(ctx.environ, command, config_pairs(ctx, n)), tty=terminal,
                           interactive=not terminal).returncode


def config_pairs(ctx, n: int) -> list[tuple[str, str]]:
    """The PENPOT_DEVENV_* settings config.toml gives workspace n (heaps, clean_cache), and the
    database of its own its start recorded (D78), so scripts/psql and the backend's tools follow it."""
    from .. import config as cfg, config_env
    pairs = cfg.devenv_pairs(ctx.config, n, environ=ctx.environ)
    try:
        recorded = dict(config_env.parse(config_env.path_for(ctx.instance(n).source_path).read_text()))
    except OSError:
        recorded = {}
    if recorded.get(cfg.DATABASE_KEY):
        pairs += [(k, recorded[k]) for k in (cfg.DATABASE_KEY, *cfg.DATABASE_VARIABLES) if k in recorded]
    return pairs


def is_ci(command: list[str]) -> bool:
    """Whether the command is Penpot's scripts/ci, from any directory."""
    return bool(command) and Path(command[0]).parts[-2:] == ("scripts", "ci")


def exec_env(environ, command: list[str] = (), from_config: list[tuple[str, str]] = ()) -> list[tuple[str, str]]:
    """The caller's PENPOT_DEVENV_* settings, then config.toml's, then pdv's defaults for the rest.

    `scripts/ci` also gets the test heap limit, in JDK_JAVA_OPTIONS: every JVM of
    the run has it, and an -Xmx a task sets on its command line wins (D53).
    """
    env = [(k, v) for k, v in environ.items() if k.startswith("PENPOT_DEVENV_") and k != services.VARIABLE]
    env += [(k, v) for k, v in from_config if k not in environ and k not in dict(env)]
    env += settings.defaults(environ, {k for k, _ in env})
    heap = dict(env).get(TEST_HEAP)
    if heap and is_ci(list(command)):
        opts = f"-Xmx{heap}"
        if environ.get("JDK_JAVA_OPTIONS"):
            opts = f"{opts} {environ['JDK_JAVA_OPTIONS']}"
        env.append(("JDK_JAVA_OPTIONS", opts))
    return env


COMMAND = Command(
    path=("ws", "exec"),
    summary="run a command in a workspace's container, as penpot",
    description="Run a command in a running workspace's container, as the penpot user, with the\n"
                "environment of the image's bashrc. It runs in the checkout, in the directory that\n"
                "matches the current one when that is inside the checkout. The exit status is the\n"
                "command's.\n\n"
                "  pdv ws exec --ws 1 -- pnpm --dir frontend run lint",
    run=run,
    arguments=arguments,
    order=6,
)
