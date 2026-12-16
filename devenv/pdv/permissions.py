"""Make build and cache paths writable by `penpot` again."""

from . import devenv_dir
from .docker import Docker
from .command import PdvError

# Relative to the container checkout. Only build/cache/runtime dirs that a
# root `docker exec` (problem 24) commonly pollutes — not the whole tree.
BUILD_PATHS = (
    "frontend/.shadow-cljs",
    "frontend/target",
    "frontend/resources/public",
    "exporter/.shadow-cljs",
    "exporter/target",
    "backend/.cpcache",
    "backend/target",
    "backend/assets",
    "backend/logs",
    "render-wasm/target",
    ".clj-kondo",
    ".lsp",
    ".devenv",
)

# Absolute paths outside the checkout that tests and tools also leave
# unwritable for penpot (`ref/pdv`'s testjvm repair).
EXTRA_PATHS = (
    "/tmp/penpot",
    "/opt/cargo",  # problem 40: CARGO_HOME for docker exec (no bashrc → ~/.cargo)
)

# As root: walk the listed trees, and for each path penpot cannot write,
# chown to penpot:users and restore the user write bits. Writability is the
# test (rootless Docker: host files look root-owned from inside).
_FIX_SCRIPT = r"""
set -euo pipefail
repo="$1"
shift
chown penpot:users /home/penpot 2>/dev/null || true

paths=()
for p in "$@"; do
  case "$p" in
    /*) cand=$p ;;
    *) cand="$repo/$p" ;;
  esac
  if [ -e "$cand" ]; then
    paths+=("$cand")
  fi
done

if [ "${#paths[@]}" -eq 0 ]; then
  echo "already writable by penpot (no build paths present)"
  exit 0
fi

# Open any listed root penpot cannot enter, so the next find can walk it.
for path in "${paths[@]}"; do
  if ! sudo -u penpot test -w "$path" 2>/dev/null; then
    chown -h penpot:users "$path" 2>/dev/null || true
    if [ -d "$path" ] && [ ! -L "$path" ]; then
      chmod u+rwx "$path" 2>/dev/null || true
    else
      chmod u+rw "$path" 2>/dev/null || true
    fi
  fi
done

# One find as penpot: writability test (rootless-safe), not ownership.
fixed_f=0
fixed_d=0
fixed_l=0
while IFS= read -r -d '' path; do
  chown -h penpot:users "$path" 2>/dev/null || continue
  if [ -L "$path" ]; then
    fixed_l=$((fixed_l + 1))
  elif [ -d "$path" ]; then
    chmod u+rwx "$path" 2>/dev/null || true
    fixed_d=$((fixed_d + 1))
  else
    chmod u+rw "$path" 2>/dev/null || true
    fixed_f=$((fixed_f + 1))
  fi
done < <(sudo -u penpot find "${paths[@]}" ! -writable -print0 2>/dev/null)

total=$((fixed_f + fixed_d + fixed_l))
if [ "$total" -eq 0 ]; then
  echo "already writable by penpot"
else
  echo "fixed ${fixed_f} file(s), ${fixed_d} dir(s), ${fixed_l} symlink(s)"
fi
"""


def fix(docker: Docker, container: str) -> str:
    """Repair unwritable build paths inside `container`; return the summary line."""
    argv = [
        "bash", "-c", _FIX_SCRIPT, "pdv-fix-permissions",
        devenv_dir.CONTAINER_PENPOT,
        *BUILD_PATHS,
        *EXTRA_PATHS,
    ]
    r = docker.exec(container, *argv, capture=True)
    if not r.ok:
        detail = (r.stderr or r.stdout or "").strip() or f"exit {r.returncode}"
        raise PdvError(f"fix-permissions failed: {detail}", 1)
    line = (r.stdout or "").strip().splitlines()
    return line[-1] if line else "already writable by penpot"
