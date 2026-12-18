"""Changed dependencies (section 5.6): a stamp per service, checked when asked.

When pdv starts a service it records the hashes of the files that service
depends on in `.devenv/run/<service>.stamp`; `pdv svc status` hashes them
again and lists the files that differ as the service's `stale`. Only
dependency and environment files, never source trees: the watchers pick up
source changes. No git command runs, so a slot linked to a worktree works
the same.
"""

import hashlib
import json
import os
from pathlib import Path

from . import devenv_dir

_FRONTEND = ("frontend/deps.edn", "common/deps.edn", "frontend/shadow-cljs.edn",
             "frontend/package.json", "pnpm-lock.yaml")
_RENDERER = ("render-wasm/Cargo.lock", "render-wasm/_build_env")
_BACKEND = ("backend/deps.edn", "common/deps.edn", "backend/scripts/_env")

FILES = {
    # The frontend's stamp also holds the renderer it built at start.
    "frontend": _FRONTEND + _RENDERER,
    "storybook": _FRONTEND,
    "frontend-tests": _FRONTEND,
    "backend": _BACKEND,
    "testjvm": _BACKEND,
    "exporter": ("exporter/deps.edn", "exporter/shadow-cljs.edn", "exporter/package.json", "pnpm-lock.yaml"),
    "wasm": _RENDERER,
    "plugins": ("plugins/package.json", "pnpm-lock.yaml"),
    "media-processor": ("media-processor/package.json", "media-processor/pnpm-lock.yaml", "backend/scripts/_env"),
}
# Files whose change also asks for an install before the watcher runs again.
LOCKFILES = frozenset({"pnpm-lock.yaml", "media-processor/pnpm-lock.yaml", "frontend/package.json",
                       "exporter/package.json", "plugins/package.json", "media-processor/package.json"})
# The backend's migrations: a change applies to the database every workspace shares.
MIGRATIONS = "backend/src/app/migrations"
MIGRATIONS_KEY = "migrations"


def _hash_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return "missing"


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    if not root.is_dir():
        return "missing"
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(str(path.relative_to(root)).encode() + b"\0" + _hash_file(path).encode() + b"\0")
    return h.hexdigest()


def current(source: Path, service: str) -> dict[str, str]:
    """The hashes the service's stamp holds, as the checkout has them now."""
    out = {rel: _hash_file(source / rel) for rel in FILES.get(service, ())}
    if service == "backend":
        out[MIGRATIONS_KEY] = _hash_tree(source / MIGRATIONS)
    return out


def path(source: Path, service: str) -> Path:
    return devenv_dir.root(source) / "run" / f"{service}.stamp"


def record(source: Path, service: str) -> None:
    """Take the service's stamp, as a start does; a stamp that cannot be written is left out."""
    if service not in FILES:
        return
    target = path(source, service)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(current(source, service), sort_keys=True) + "\n")
        tmp.replace(target)
    except OSError:
        pass


def stale(source: Path, service: str) -> list[str] | None:
    """The files that changed since the service started, migrations as `migrations`; None with no stamp."""
    try:
        recorded = json.loads(path(source, service).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(recorded, dict):
        return None
    now = current(source, service)
    return [key for key in now if key in recorded and recorded[key] != now[key]]


def needs_install(files: list[str]) -> bool:
    return any(f in LOCKFILES for f in files)
