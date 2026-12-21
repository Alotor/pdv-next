"""What every command receives: the checkout, its defaults, and helpers."""

import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from . import compose, config
from .defaults import load_defaults
from .docker import Docker
from .instance import Instance, Ports, bases_from_defaults, parse_ws
from .runner import Runner
from .shell import DockerShell, LocalShell, Shell

def workspaces_dir(environ: Mapping[str, str]) -> Path:
    """Where the wsN copies live, chosen as manage.sh chooses it."""
    if environ.get("PENPOT_WORKSPACES_DIR"):
        return Path(environ["PENPOT_WORKSPACES_DIR"])
    home = Path(environ.get("HOME", "~")).expanduser()
    legacy = home / ".penpot" / "penpot_workspaces"
    if legacy.is_dir():
        return legacy
    data = Path(environ["XDG_DATA_HOME"]) if environ.get("XDG_DATA_HOME") else home / ".local" / "share"
    return data / "penpot-devenv" / "workspaces"


def copy_number(checkout: Path, workspaces: Path) -> int | None:
    """N when `checkout` is the copy wsN, or the checkout a wsN slot links to."""
    try:
        target, root = checkout.resolve(), workspaces.resolve()
    except OSError:
        return None
    m = re.fullmatch(r"ws(\d+)", target.name)
    if m and target.parent == root:
        return int(m.group(1))
    if not root.is_dir():
        return None
    for entry in root.iterdir():
        m = re.fullmatch(r"ws(\d+)", entry.name)
        if m and entry.is_symlink() and entry.resolve() == target:
            return int(m.group(1))
    return None


@dataclass
class Context:
    # None only for a command that needs no checkout, run where the launcher found none.
    checkout: Path | None
    found_by: str
    environ: Mapping[str, str]
    code_dir: Path
    run: Runner = field(default_factory=Runner)
    # The worktree pdv runs from, under the checkout's .worktrees/; None elsewhere.
    worktree: Path | None = None

    @cached_property
    def defaults(self) -> dict[str, str]:
        return load_defaults(self.checkout, self.environ)

    @cached_property
    def bases(self) -> Ports:
        from .command import PdvError  # command imports this module
        try:
            return bases_from_defaults(self.defaults)
        except KeyError as e:
            raise PdvError(f"{self.checkout}/docker/devenv/{e.args[0]}: the checkout is older than pdv; "
                           "run pdv from a newer one (pdv --repo PATH)") from None

    @cached_property
    def workspaces_dir(self) -> Path:
        return workspaces_dir(self.environ)

    @cached_property
    def copy(self) -> int | None:
        """N when the checkout is wsN's copy; None for the main checkout."""
        return copy_number(self.checkout, self.workspaces_dir)

    @cached_property
    def default_ws(self) -> int:
        """The copy's own number, or 0 from the main checkout."""
        return self.copy or 0

    @cached_property
    def host(self) -> compose.Host:
        return compose.Host(
            home=self.environ.get("HOME", str(Path.home())),
            path=self.environ.get("PATH", os.defpath),
            uid=os.getuid(),
            devenv_tag=self.environ.get("DEVENV_TAG") or "latest",
            daemon=tuple((k, self.environ[k]) for k in compose.DAEMON_VARS if self.environ.get(k)),
        )

    @cached_property
    def docker(self) -> Docker:
        return Docker(self.run)

    @cached_property
    def config(self) -> config.DeveloperConfig:
        """Known keys from `~/.config/pdv/config.toml`, if present."""
        return config.load(self.environ)

    @cached_property
    def in_container(self) -> bool:
        """True when pdv runs inside the devenv container (no Docker CLI)."""
        override = self.environ.get("PDV_IN_CONTAINER")
        if override is not None:
            return override.strip().lower() in ("1", "true", "yes")
        return Path("/.dockerenv").is_file()

    def ws(self, raw: str | int | None) -> int:
        """The workspace a --ws value names; the default when it is None."""
        return self.default_ws if raw is None else parse_ws(raw, self.bases)

    def instance(self, n: int) -> Instance:
        return Instance(n, self.bases, self.checkout, self.workspaces_dir)

    def shell_for(self, container: str) -> Shell:
        """Exec into `container` on the host; run locally when already inside."""
        if self.in_container:
            return LocalShell(self.run, self.environ)
        return DockerShell(self.docker, container)

    def container_instance(self) -> "Instance":
        """Inside the container, its workspace, named by the config.env its start wrote."""
        from . import config_env
        from .instance import ContainerInstance

        try:
            pairs = dict(config_env.parse(config_env.path_for(self.checkout).read_text()))
        except OSError:
            pairs = {}
        return ContainerInstance(0, self.bases, self.checkout, self.workspaces_dir,
                                 label=pairs.get(config_env.WORKSPACE_KEY, "ws0"))

    def require_svc(self, ws_raw: str | int | None) -> tuple[Instance, Shell]:
        """The workspace instance and shell for a `pdv svc` command.

        Inside the container there is one workspace: `--ws` is ignored and
        Docker is not consulted. On the host the named (or default) workspace
        must be running.
        """
        from .command import PdvError

        if self.in_container:
            if ws_raw is not None:
                print("pdv: --ws is ignored inside the container: it acts on this workspace", file=sys.stderr)
            return self.container_instance(), LocalShell(self.run, self.environ)
        n = self.ws(ws_raw)
        inst = self.instance(n)
        state = self.docker.state(inst.container)
        if state != "running":
            raise PdvError(
                f"[{inst.name}] is not running"
                + ("." if state is None else f" (state: {state})."),
                1,
            )
        return inst, DockerShell(self.docker, inst.container)

    def compose_infra(self, *args: str) -> compose.ComposeCall:
        return compose.infra(self.checkout, self.host, *args)

    @cached_property
    def has_nrepl_file(self) -> bool:
        return (self.checkout / compose.NREPL_FILE).is_file()

    def compose_instance(self, n: int, *args: str, **options) -> compose.ComposeCall:
        """A compose call for wsN; the nREPL file comes in when the checkout has it, browse's always."""
        options.setdefault("nrepl", self.has_nrepl_file)
        options.setdefault("browse", True)
        return compose.instance(self.instance(n), self.host, *args, **options)


def from_environ(environ: Mapping[str, str], code_dir: Path) -> Context:
    """The context the launcher set up, with the checkout in PDV_CHECKOUT (none when it is unset)."""
    if not environ.get("PDV_CHECKOUT"):
        return Context(checkout=None, found_by="none", environ=environ, code_dir=code_dir)
    checkout, found_by = Path(environ["PDV_CHECKOUT"]), environ.get("PDV_FOUND_BY", "env")
    checkout, worktree = owning_checkout(checkout, workspaces_dir(environ))
    return Context(checkout=checkout, found_by=found_by, environ=environ, code_dir=code_dir, worktree=worktree)


def owning_checkout(checkout: Path, workspaces: Path) -> tuple[Path, Path | None]:
    """A worktree under `<C>/.worktrees/` acts as its checkout C, whose workspace runs it (D57).

    Returns the checkout and the worktree. A worktree a wsN slot links to is a
    workspace of its own, and stays the checkout.
    """
    parent = checkout.parent
    if (parent.name == ".worktrees" and (parent.parent / ".git").exists()
            and copy_number(checkout, workspaces) is None):
        return parent.parent, checkout
    return checkout, None
