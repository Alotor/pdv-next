"""What a command module declares, and the arguments commands share."""

import argparse
from collections.abc import Callable
from dataclasses import dataclass

from .context import Context


@dataclass(frozen=True)
class Command:
    """One command: `path` is its words, ("ws", "start") for `pdv ws start`.

    `run` returns the exit status. `arguments` adds the command's flags to
    its parser. A hidden command works but is left out of the help and of
    the suggestions for a mistyped name. `order` sorts it among its siblings
    in the help. A command that does not need a checkout runs where the
    launcher finds none, with the context's checkout None.
    """

    path: tuple[str, ...]
    summary: str
    run: Callable[[Context, argparse.Namespace], int | None]
    arguments: Callable[[argparse.ArgumentParser], None] | None = None
    description: str | None = None
    hidden: bool = False
    order: int = 50
    needs_checkout: bool = True


class PdvError(Exception):
    """An error a command reports as one line and an exit status."""

    def __init__(self, message: str, status: int = 1):
        super().__init__(message)
        self.status = status


def add_ws(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--ws", metavar="N",
        help="the workspace to act on; default: the copy pdv runs from, or 0 from the main checkout")
