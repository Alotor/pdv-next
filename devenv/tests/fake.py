"""A fake runner and a fake checkout for testing commands without Docker."""

import contextlib
import io
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pdv import cli
from pdv.runner import Result

FIXTURES = Path(__file__).parent / "fixtures" / "manage-sh"


@dataclass
class Call:
    argv: list[str]
    env: dict | None
    cwd: Path | None
    capture: bool


class FakeRunner:
    """Records each call; answers with the first rule whose match accepts the argv.

    An answer is a Result, or a function of the argv that returns one.
    """

    def __init__(self, infra_up: bool = True):
        self.calls: list[Call] = []
        self.rules = []
        self.infra_up = infra_up
        # Calls that would have replaced pdv, which a real runner never returns from.
        self.execs: list[Call] = []

    def on(self, match, result=None, stdout="", returncode=0):
        self.rules.append((match, result or Result(returncode, stdout)))
        return self

    def __call__(self, argv, *, env=None, cwd=None, capture=False):
        argv = list(argv)
        self.calls.append(Call(argv, None if env is None else dict(env), cwd, capture))
        for match, result in self.rules:
            if match(argv):
                return result(argv) if callable(result) else result
        if compose_project(argv) == "penpotdev-infra" and "ps" in argv and argv[-1] == "postgres":
            # Whether the shared infra runs (and its Postgres container): by default it does,
            # as on a machine in use.
            return Result(0, "f00d\n" if self.infra_up else "")
        return Result(0)

    def exec(self, argv, *, env=None, cwd=None):
        self.execs.append(Call(list(argv), None if env is None else dict(env), cwd, False))

    def argvs(self):
        return [c.argv for c in self.calls]

    def find(self, match):
        return [c for c in self.calls if match(c.argv)]


def starts(*prefix):
    return lambda argv: argv[:len(prefix)] == list(prefix)


def has(*tokens):
    return lambda argv: all(t in argv for t in tokens)


def compose_project(argv):
    """The -p of a docker compose call, or None."""
    if argv[:2] == ["docker", "compose"] and "-p" in argv:
        return argv[argv.index("-p") + 1]
    return None


class Sandbox:
    """A Penpot checkout with the recorded defaults.env, and a workspaces directory.

    TEST is the test case: the directory is removed when it ends, failed or not.
    """

    def __init__(self, test):
        self.root = Path(tempfile.mkdtemp()).resolve()
        test.addCleanup(shutil.rmtree, self.root)
        self.checkout = self.root / "penpot"
        (self.checkout / "docker" / "devenv").mkdir(parents=True)
        shutil.copy(FIXTURES / "defaults.env", self.checkout / "docker" / "devenv" / "defaults.env")
        self.workspaces = self.root / "workspaces"
        self.workspaces.mkdir()
        self.env = {
            "PDV_CHECKOUT": str(self.checkout), "PDV_FOUND_BY": "env", "HOME": str(self.root / "home"),
            "PATH": "/usr/bin:/bin", "PENPOT_WORKSPACES_DIR": str(self.workspaces),
        }

    def copy(self, n):
        path = self.workspaces / f"ws{n}"
        (path / "docker" / "devenv").mkdir(parents=True)
        shutil.copy(FIXTURES / "defaults.env", path / "docker" / "devenv" / "defaults.env")
        return path

    def run(self, runner, *argv, env=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = cli.main(list(argv), {**self.env, **(env or {})}, runner=runner)
            except SystemExit as e:
                status = e.code
        return status, out.getvalue(), err.getvalue()
