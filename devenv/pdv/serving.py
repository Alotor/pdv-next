"""Which checkout a workspace's nginx serves, and building a worktree's frontend for it (item 3.10).

Penpot's `select-worktree NAME` points nginx at a checkout: the workspace's
own, `penpot`, or one of its worktrees in `.worktrees/`. The checkout's copy
of the script runs when it has one, so a branch's version applies without
an image release. A worktree's frontend is built once for a review, or
watched by the one frontend watcher, which moves from the checkout to the
worktree and back.
"""

import time
from pathlib import Path

from . import logs, locks, services, settings, tmux, worktrees
from .command import PdvError

# The checkout's name for select-worktree.
CHECKOUT = "penpot"
# The frontend watch's window, one per workspace.
WINDOW = services.SERVICE_TO_WINDOW["frontend"]
# select-worktree in the checkout, and the image's.
BRANCH_SELECT = "docker/devenv/files/select-worktree"
IMAGE_SELECT = "/usr/local/bin/select-worktree"
# Loads the image's bashrc (emsdk, the JDK, pnpm on the PATH) before a command.
WITH_BASHRC = 'source "$HOME/.bashrc" >/dev/null 2>&1; '
# A one-off build of the frontend's app, as the watch builds it, with the watch's heap.
BUILD = ("set -e; "
         'if [ -n "${PENPOT_DEVENV_FRONTEND_HEAP:-}" ]; then '
         'export JAVA_OPTS="-Xmx$PENPOT_DEVENV_FRONTEND_HEAP${JAVA_OPTS:+ $JAVA_OPTS}"; fi; '
         "pnpm install; "
         "RENDERER"
         "pnpm run build:app:assets; "
         "clojure -M:dev:shadow-cljs compile main worker; "
         "pnpm run build:app:libs")


def name_of(container_path: str | None) -> str | None:
    """A served or watched path's checkout name: `penpot`, or the worktree's."""
    if container_path is None:
        return None
    path = container_path.rstrip("/")
    marker = f"/{worktrees.FOLDER}/"
    if marker in path:
        return path.split(marker, 1)[1].split("/", 1)[0]
    if path == worktrees.CONTAINER_CHECKOUT or path.startswith(worktrees.CONTAINER_CHECKOUT + "/"):
        return CHECKOUT
    return path


def container_checkout(name: str) -> str:
    if name == CHECKOUT:
        return worktrees.CONTAINER_CHECKOUT
    return f"{worktrees.CONTAINER_CHECKOUT}/{worktrees.FOLDER}/{name}"


def watched(docker, container: str) -> str | None:
    """The checkout the frontend watch runs in, or None when it does not run."""
    windows = tmux.list_windows(docker, container) or []
    if not any(w.name == WINDOW for w in windows):
        return None
    r = docker.exec(container, "sudo", "-EH", "-u", "penpot", "tmux", "display-message", "-p",
                    "-t", tmux.target(WINDOW), "#{pane_current_path}", capture=True)
    return name_of(r.stdout.strip()) if r.ok and r.stdout.strip() else CHECKOUT


def check_name(lay: worktrees.Layout, name: str) -> Path:
    """The host path of the checkout `name` names."""
    if name == CHECKOUT:
        return lay.checkout
    path = lay.path(name)
    if not worktrees.NAME.fullmatch(name) or not (path / ".git").is_file():
        raise PdvError(f"no worktree {name} in {lay.folder}; see pdv wt list, or serve {CHECKOUT}", 1)
    return path


def renderer_tree(ctx, path: Path) -> str | None:
    """The id of `path`'s committed render-wasm/ tree, or None when it has changes."""
    tree = worktrees.git(ctx, "rev-parse", "HEAD:render-wasm", cwd=path)
    changed = worktrees.git(ctx, "status", "--porcelain", "--", "render-wasm", cwd=path)
    if not (tree.ok and changed.ok) or changed.stdout.strip():
        return None
    return tree.stdout.strip()


def renderer_prebuilt(ctx, path: Path) -> bool:
    """Whether the worktree's renderer output was copied for the render-wasm/ it has now."""
    record = path / worktrees.RENDERER_TREE
    outputs = [f for pattern in worktrees.RENDERER_OUTPUT for f in path.glob(pattern)]
    if not record.is_file() or not outputs:
        return False
    current = renderer_tree(ctx, path)
    return current is not None and current == record.read_text().strip()


def workers(docker, container: str) -> set[str] | None:
    """The pids of nginx's serving workers; those shutting down after a reload left out."""
    r = docker.exec(container, "ps", "-C", "nginx", "-o", "pid=,args=", capture=True)
    if not r.ok:
        return None
    return {line.split(None, 1)[0] for line in r.stdout.splitlines()
            if "worker process" in line and "shutting down" not in line}


def select(ctx, lay: worktrees.Layout, container: str, name: str, timeout: float = 10) -> None:
    """Runs select-worktree, then waits until nginx's new workers serve the checkout.

    select-worktree returns once nginx has the reload signal; the workers
    that read the old configuration keep answering until new ones start.
    """
    docker = ctx.docker
    script = (["bash", f"{worktrees.CONTAINER_CHECKOUT}/{BRANCH_SELECT}"]
              if (lay.checkout / BRANCH_SELECT).is_file() else [IMAGE_SELECT])
    before = workers(docker, container)
    r = docker.exec(container, "sudo", "-EH", "-u", "penpot", *script, name, capture=True)
    if not r.ok:
        raise PdvError(f"select-worktree {name} failed: {(r.stderr or r.stdout).strip()}")
    deadline = time.monotonic() + timeout
    while before and time.monotonic() < deadline:
        now = workers(docker, container)
        if now is None or (now and not now & before):
            return
        time.sleep(0.2)


def build(ctx, lay: worktrees.Layout, container: str, name: str, path: Path) -> None:
    """Builds the worktree's frontend once, in the container, its output on the terminal."""
    prebuilt = renderer_prebuilt(ctx, path)
    renderer = "" if prebuilt else "pnpm run build:wasm; "
    if not prebuilt:
        print(f"[serve] {name}: its renderer output is not the one for its render-wasm/; building it "
              "(the first build in a worktree compiles the renderer from scratch)")
    env = settings.defaults(ctx.environ) + [(k, v) for k, v in ctx.environ.items()
                                            if k.startswith("PENPOT_DEVENV_") or k == "JAVA_OPTS"]
    started = time.monotonic()
    r = ctx.docker.exec(container, "sudo", "-EH", "-u", "penpot", "bash", "-c",
                        WITH_BASHRC + BUILD.replace("RENDERER", renderer), env=env,
                        workdir=f"{container_checkout(name)}/frontend")
    if not r.ok:
        raise PdvError(f"the build of {name}'s frontend failed; see above. The served checkout is unchanged")
    print(f"[serve] {name}: frontend built in {time.monotonic() - started:.0f} s")


def start_watch(ctx, lay: worktrees.Layout, container: str, name: str) -> None:
    """Opens the frontend watch's window in the checkout `name`, the image's start lines with its folder."""
    docker = ctx.docker
    lines = services.start_lines("frontend", {})
    lines = [line.replace("cd ~/penpot/", f"cd {container_checkout(name)}/", 1) for line in lines]
    if name != CHECKOUT and renderer_prebuilt(ctx, lay.path(name)):
        # The window's shell keeps it for the watch, which then keeps the copied renderer output.
        lines.insert(1, "export PENPOT_DEVENV_WASM_BUILD=false")
    with locks.service_lock(lay.checkout, "frontend"):
        tmux.ensure_session(docker, container)
        if not tmux.new_window(docker, container, WINDOW):
            raise PdvError("could not create the frontend watch's window")
        logs.rotate_and_pipe(docker, container, "frontend", WINDOW, pane=0)
        for line in lines:
            if not tmux.send_line(docker, container, WINDOW, line):
                raise PdvError("could not send the frontend watch's start lines")
        tmux.wait_pane_busy(docker, container, WINDOW, timeout=30)


def wait_ready(ctx, container: str, source: Path, ports, timeout: float) -> str:
    """Waits for the frontend watch; its last state: ready, failed, or starting at the timeout."""
    docker = ctx.docker
    deadline = time.monotonic() + timeout
    while True:
        row = next(r for r in services.status_rows(docker, container, source=source, ports=ports) or []
                   if r.name == "frontend")
        if row.state in ("ready", "failed", "stopped") or time.monotonic() >= deadline:
            if row.state == "ready" and row.build and row.build.get("status") == "failed":
                return "failed"
            return row.state
        time.sleep(services.ENSURE_POLL)
