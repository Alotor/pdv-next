"""pdv's command line: command groups, help on every path, and the closest
known name for a slip, which exits 2 and runs nothing."""

import argparse
import difflib
import importlib
import pkgutil
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from .command import Command, PdvError
from .context import from_environ
from .instance import InvalidWorkspace
from .runner import Runner

DESCRIPTION = """\
The Penpot devenv. pdv acts on the Penpot checkout named by --repo or
PENPOT_REPO, or else the one of the current directory, or the `repo` key
of ~/.config/pdv/config.toml.

`pdv help COMMAND` shows the help of any command; `pdv help agents` prints the
guidance pdv gives coding agents, as Markdown."""

# Groups of commands, with their line in the help; a group left out is hidden.
GROUPS = {
    ("ws",): "act on a workspace's container",
    ("svc",): "act on the services inside a workspace",
    ("svc", "browser"): "the browser service: a headless Chrome in the container",
    ("wt",): "worktrees of a workspace's checkout, for light tasks",
    ("db",): "the workspaces' databases: shared, their own, or named",
    ("image",): "the devenv image",
    ("profiles",): "shipped service profiles for ws start",
}

# Top-level words in the order the help lists them.
TOP_ORDER = ["status", "ws", "svc", "wt", "db", "du", "clean", "dedupe", "test", "jobs", "report", "agent", "browser", "serve", "image", "config", "profiles"]


class Parser(argparse.ArgumentParser):
    """An argument parser whose errors name the closest known word."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.visible_commands: list[str] = []

    def error(self, message: str):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {self.explain(message)}\n")

    def explain(self, message: str) -> str:
        m = re.search(r"invalid choice: '?([^'\s]+)'?", message)
        if m:
            value = m.group(1)
            if self._subparsers is not None and value not in self._choices():
                return f"unknown command '{value}'{hint(value, self.visible_commands)}"
            return f"{message}{hint(value, self._choices())}"
        m = re.search(r"unrecognized arguments: (.*)", message)
        if m:
            flags = [o for o in self._option_string_actions if o.startswith("--")]
            for token in m.group(1).split():
                if token.startswith("--"):
                    close = hint(token.split("=", 1)[0], flags)
                    if close:
                        return f"{message}{close}"
        return message

    def _choices(self) -> list[str]:
        names = []
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                continue
            if action.choices:
                names += [str(c) for c in action.choices]
        return names


def hint(word: str, known: list[str]) -> str:
    close = difflib.get_close_matches(word, known, n=1, cutoff=0.5)
    return f"; did you mean '{close[0]}'?" if close else ""


def discover() -> list[Command]:
    """Every Command declared by a module of pdv.commands, in help order."""
    from . import commands
    found: dict[tuple[str, ...], Command] = {}
    for info in pkgutil.iter_modules(commands.__path__):
        module = importlib.import_module(f"{commands.__name__}.{info.name}")
        declared = getattr(module, "COMMANDS", None) or [getattr(module, "COMMAND", None)]
        for cmd in filter(None, declared):
            if cmd.path in found:
                raise RuntimeError(f"two modules declare `pdv {' '.join(cmd.path)}`")
            found[cmd.path] = cmd

    def key(cmd: Command):
        top = TOP_ORDER.index(cmd.path[0]) if cmd.path[0] in TOP_ORDER else len(TOP_ORDER)
        return (top, cmd.path[:-1], cmd.order, cmd.path)

    return sorted(found.values(), key=key)


def build_parser(commands: list[Command]) -> tuple[Parser, dict[tuple[str, ...], Parser]]:
    top = Parser(prog="pdv", description=DESCRIPTION, formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("--repo", metavar="PATH", help="the Penpot checkout to act on")
    parsers: dict[tuple[str, ...], Parser] = {(): top}
    actions: dict[tuple[str, ...], argparse._SubParsersAction] = {}

    def parser_for(path: tuple[str, ...], summary: str | None, hidden: bool,
                   description: str | None = None) -> Parser:
        if path in parsers:
            return parsers[path]
        parent_path = path[:-1]
        parent = parsers.get(parent_path) or parser_for(
            parent_path, GROUPS.get(parent_path), parent_path not in GROUPS)
        if parent_path not in actions:
            actions[parent_path] = parent.add_subparsers(
                title="commands", metavar="COMMAND", parser_class=Parser)
        kwargs = {} if hidden else {"help": summary}
        p = actions[parent_path].add_parser(
            path[-1], description=description or summary,
            formatter_class=argparse.RawDescriptionHelpFormatter, **kwargs)
        p.set_defaults(_parser=p)
        if not hidden:
            parent.visible_commands.append(path[-1])
        parsers[path] = p
        return p

    for cmd in commands:
        p = parser_for(cmd.path, cmd.summary, cmd.hidden, cmd.description)
        p.set_defaults(_command=cmd)
        if cmd.arguments:
            cmd.arguments(p)
    return top, parsers


def show_help(parsers: dict[tuple[str, ...], Parser], words: list[str]) -> int:
    if words == ["agents"]:
        from . import skill
        print(skill.body(), end="")
        print("\n---\n")
        print(skill.body(skill=skill.PR_TESTS), end="")
        return 0
    path: tuple[str, ...] = ()
    for word in words:
        if path + (word,) not in parsers:
            parsers[path].error(f"invalid choice: '{word}'")
        path += (word,)
    parsers[path].print_help()
    return 0


def main(argv: list[str], environ: Mapping[str, str], code_dir: Path | None = None,
         runner: Runner | None = None) -> int:
    code_dir = code_dir or Path(__file__).resolve().parent.parent
    top, parsers = build_parser(discover())
    if not argv:
        top.print_help()
        return 0
    if argv[0] == "help":
        return show_help(parsers, argv[1:])

    args, extras = top.parse_known_args(argv)
    leaf: Parser = getattr(args, "_parser", top)
    if extras:
        leaf.error(f"unrecognized arguments: {' '.join(extras)}")
    if args.repo is not None:
        top.error("--repo is read by the launcher; run pdv through it (devenv/launcher)")
    cmd: Command | None = getattr(args, "_command", None)
    if cmd is None:
        leaf.print_help()
        return 0

    if not environ.get("PDV_CHECKOUT"):
        # The launcher found no checkout and said why; a command that needs none runs anyway.
        if not environ.get("PDV_NO_CHECKOUT"):
            top.error("no checkout: run pdv through its launcher (devenv/launcher)")
        if cmd.needs_checkout:
            print(environ["PDV_NO_CHECKOUT"], file=sys.stderr)
            return 1

    ctx = from_environ(environ, code_dir)
    if runner is not None:
        ctx.run = runner
    try:
        if ctx.in_container and cmd.path[0] in ("status", "ws", "image", "agent"):
            raise PdvError(
                f"`pdv {' '.join(cmd.path)}` only runs on the host "
                "(no Docker CLI inside the container)",
                1,
            )
        return cmd.run(ctx, args) or 0
    except InvalidWorkspace as e:
        leaf.error(str(e))
    except PdvError as e:
        print(f"pdv: {e}", file=sys.stderr)
        return e.status
