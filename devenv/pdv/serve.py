"""`pdv serve`: the checkout whose frontend nginx serves (D24, item 3.10).

`select-worktree NAME` does the switch: it finds NAME as the workspace's
checkout (`penpot`), `~/workdir/NAME`, `~/workdir/worktrees/NAME` or a
worktree of the checkout, `~/penpot/.worktrees/NAME`, tries nginx's
configuration with it, and reloads. pdv runs its own copy of Penpot's
script, installed in `.devenv/bin/`, which knows the last place (D57),
and waits for nginx's new workers. pdv prepares and builds that
checkout's frontend before (D54):
once, with `frontend-build`, or with a watcher in the frontend window,
which then watches that checkout instead of the workspace's own. Serving
any other checkout gives the window back to the workspace's checkout.
"""

import re
import shlex
import time
from pathlib import Path

from . import recipes, services, tmux
from .command import PdvError
from .devenv_dir import CONTAINER_PENPOT
from .shell import Shell

SELECT = f"{recipes.CONTAINER_BIN}/select-worktree"
ACTIVE_CONF = "/etc/nginx/penpot-checkout.conf"
NGINX_CONF = "/etc/nginx/nginx.conf"
# How long nginx's old workers may take to hand over to the new ones after a reload.
RELOAD_WAIT = 10.0
WORKDIR = "/home/penpot/workdir"
MAIN_NAME = "penpot"
_SERVED = re.compile(r'set\s+\$penpot_checkout\s+"?([^";]+)"?\s*;')
# Loads the image's bashrc (pnpm, the JDK, cargo on the PATH) and runs the arguments.
_WITH_BASHRC = 'source "$HOME/.bashrc" >/dev/null 2>&1; exec "$@"'


def _as_penpot(*command: str) -> tuple[str, ...]:
    return ("sudo", "-EH", "-u", "penpot", *command)


def served(shell: Shell) -> str | None:
    """The checkout nginx serves, by its container path; None when the image cannot say."""
    r = shell.exec("cat", ACTIVE_CONF, capture=True)
    match = _SERVED.search(r.stdout) if r.ok else None
    return match.group(1) if match else None


def available(shell: Shell) -> bool:
    """Whether the image's nginx reads the served checkout from ACTIVE_CONF, as select-worktree needs."""
    return shell.exec("grep", "-Fq", f"include {ACTIVE_CONF};", NGINX_CONF, capture=True).ok


def resolve(shell: Shell, name: str) -> str:
    """NAME's container path, found the way select-worktree finds it."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name in (".", ".."):
        raise PdvError(f"'{name}' is not a checkout name: letters, digits, '.', '_' and '-'", 2)
    candidates = ([CONTAINER_PENPOT] if name == MAIN_NAME else []) + \
        [f"{WORKDIR}/{name}", f"{WORKDIR}/worktrees/{name}", f"{CONTAINER_PENPOT}/.worktrees/{name}"]
    for path in candidates:
        if shell.exec("test", "-e", f"{path}/.git", capture=True).ok:
            return path
    raise PdvError(f"no checkout named '{name}': looked for {', '.join(candidates)}, each with a .git", 1)


def container_reader(shell: Shell, checkout: str) -> recipes.Reader:
    def read(rel: str) -> str | None:
        r = shell.exec("cat", f"{checkout}/{rel}", capture=True)
        return r.stdout if r.ok else None
    return read


def check_recipe(shell: Shell, checkout: str, watcher: bool) -> None:
    """Refuse a checkout whose frontend recipe is not the one pdv's scripts copy."""
    called = () if watcher else recipes.BUILD_CALLED
    found = recipes.differences(None, "frontend", container_reader(shell, checkout), called=called)
    if found:
        raise PdvError(f"{checkout}'s frontend differs from develop's ({', '.join(found)}); "
                       "pdv cannot build it, and serves nothing new", 1)


def build(shell: Shell, checkout: str, env: list[tuple[str, str]], prepare_only: bool = False) -> None:
    """Run frontend-build for the checkout, its output shown; raise when it fails."""
    argv = [f"{recipes.CONTAINER_BIN}/frontend-build", *(["--prepare"] if prepare_only else []), checkout]
    r = shell.exec(*_as_penpot("bash", "-c", _WITH_BASHRC, "pdv", *argv), env=env)
    if not r.ok:
        raise PdvError(f"the frontend of {checkout} did not build; nothing new is served", 1)


def workers(shell: Shell) -> set[str]:
    """The PIDs of nginx's serving workers; those shutting down after a reload left out."""
    r = shell.exec("ps", "-C", "nginx", "-o", "pid=,args=", capture=True)
    return {line.split()[0] for line in r.stdout.splitlines()
            if "worker process" in line and "shutting down" not in line} if r.ok else set()


def select(shell: Shell, name: str, wait: float = RELOAD_WAIT) -> None:
    """Run select-worktree, then wait until new nginx workers serve the checkout.

    The reload returns before the old workers hand over, so a request right
    after it can still get the previous checkout.
    """
    before = workers(shell)
    r = shell.exec(*_as_penpot("bash", SELECT, name), capture=True)
    if not r.ok:
        detail = (r.stderr or r.stdout).strip()
        raise PdvError(f"select-worktree {name} failed: {detail}", 1)
    deadline = time.monotonic() + wait
    while before and time.monotonic() < deadline:
        now = workers(shell)
        if now and not now & before:
            return
        time.sleep(0.2)


STORYBOOK_MARK = f"{CONTAINER_PENPOT}/.devenv/run/storybook.away"


def restart_frontend(shell: Shell, environ: dict, source: Path, checkout: str | None) -> None:
    """Stop the frontend window, and start it again for `checkout` (None: the workspace's own).

    Storybook runs on the frontend's shadow-cljs server, so stopping the frontend
    stops it. It stays stopped while the watch is away, a mark file remembering
    it, and starts again when the watch comes home.
    """
    had_storybook = has_window(shell, "storybook")
    services.stop(shell, ["frontend"])
    # Recorded before the start, which follows the record.
    services.record_watch(shell, checkout)
    if checkout is not None and had_storybook:
        shell.exec(*_as_penpot("touch", STORYBOOK_MARK), capture=True)
        print("storybook stops while the watch is away; it starts again with `pdv serve penpot`")
    names = ["frontend"]
    if checkout is None and (had_storybook or shell.exec("test", "-e", STORYBOOK_MARK, capture=True).ok):
        names.append("storybook")
        shell.exec("rm", "-f", STORYBOOK_MARK, capture=True)
    services.start(shell, names, environ, source=source, frontend_checkout=checkout)
    for result in services.ensure(shell, names, environ, source=source):
        if result.state != "ready":
            where = checkout or CONTAINER_PENPOT
            raise PdvError(f"the {result.name} watch of {where} is {result.state}; "
                           f"see `pdv svc logs {result.name}`", 1)


def reconcile(shell: Shell) -> str | None:
    """Make what nginx serves and where the frontend watch starts agree, at a workspace start.

    nginx's choice lives in the container and the watch's record in the checkout:
    a recreated container serves the workspace's checkout again, and a checkout
    can be removed while the workspace is stopped. Returns a line to print when
    nginx still serves another checkout, or went back.
    """
    if not available(shell):
        return None
    path, away = served(shell), services.recorded_watch(shell)
    note = None
    if path and path != CONTAINER_PENPOT and not shell.exec("test", "-e", f"{path}/.git", capture=True).ok:
        select(shell, MAIN_NAME, wait=0)
        note = f"{path} is gone; serving the workspace's checkout again"
        path = CONTAINER_PENPOT
    if away != path or path == CONTAINER_PENPOT:
        services.record_watch(shell, None)
    if path and path != CONTAINER_PENPOT:
        where = "the frontend watch runs there" if away == path else "built once; the frontend watch runs here"
        note = f"serving {path} ({where}); `pdv serve penpot` goes back"
    return note


def describe(shell: Shell) -> str:
    """One line on what nginx serves and what the frontend window watches."""
    path = served(shell)
    watched = services.watched_checkout(shell)
    if path is None:
        return "served: unknown (this image's nginx cannot switch checkouts; it comes with the image release)"
    line = f"served: {path}" + (" (the workspace's checkout)" if path == CONTAINER_PENPOT else "")
    if watched and watched != CONTAINER_PENPOT:
        line += f"; the frontend watch runs in {watched}"
    return line


def quoted(path: str) -> str:
    return shlex.quote(path)


def has_window(shell: Shell, name: str) -> bool:
    return any(w.name == services.SERVICE_TO_WINDOW[name] for w in tmux.list_windows(shell) or [])
