"""The watch recipes pdv runs in place of the branch's (D53).

pdv's settings (heap limits, kept caches, the install left out, the
storybook build following the selection) are applied by pdv's own scripts,
in `devenv/pdv/scripts/`, which pdv installs in the checkout's
`.devenv/bin/`. They do what develop's watch scripts and `package.json`
steps do, so they hold only while the branch's recipe is develop's: pdv
compares the parts it copies, and a branch whose recipe differs runs its
own `./scripts/watch`, without pdv's settings.

The backend needs no copy: `backend-start` runs the branch's `start-dev`
with pdv's JVM options in `JDK_JAVA_OPTIONS`.
"""

import json
import sys
from pathlib import Path

from . import devenv_dir

SCRIPTS = Path(__file__).parent / "scripts"
INSTALLED = ("watch-cache", "frontend-watch", "exporter-watch", "backend-start")
CONTAINER_BIN = f"{devenv_dir.CONTAINER_PENPOT}/.devenv/bin"

# What pdv's scripts copy from develop, as develop has it.
FRONTEND_WATCH = ("#!/usr/bin/env bash\n\nTARGET=${1:-app};\n\nset -ex\n\n"
                  "pnpm install;\npnpm run watch:$TARGET\n")
EXPORTER_WATCH = ("#!/usr/bin/env bash\n\nTARGET=${1:-app};\n\nset -ex\n\n"
                  "exec pnpm run watch:$TARGET\n")
FRONTEND_STEPS = {
    "watch:app": ('pnpm run clear:shadow-cache && pnpm run clear:wasm && pnpm run build:wasm && '
                  'concurrently --kill-others-on-fail "pnpm run watch:app:assets" '
                  '"pnpm run watch:app:main" "pnpm run watch:app:libs"'),
    "watch:app:main": "clojure -M:dev:shadow-cljs watch main worker storybook",
}
EXPORTER_STEPS = {
    "watch:app": "pnpm run build:wasm && pnpm run clear:shadow-cache && clojure -M:dev:shadow-cljs watch main",
}
# The branch's steps pdv's scripts call by name.
FRONTEND_CALLED = ("clear:shadow-cache", "clear:wasm", "build:wasm", "watch:app:assets",
                   "watch:app:libs", "watch:storybook")
EXPORTER_CALLED = ("clear:shadow-cache", "build:wasm")

# The services whose start line pdv's scripts replace, and the module each reads.
MODULE = {"frontend": "frontend", "storybook": "frontend", "exporter": "exporter"}

_noted: set[tuple[str, str]] = set()


def _steps(tree: Path, module: str) -> dict | None:
    try:
        return json.loads((tree / module / "package.json").read_text()).get("scripts") or {}
    except (OSError, ValueError, AttributeError):
        return None


def _text(path: Path) -> str | None:
    try:
        return path.read_text()
    except OSError:
        return None


def differences(tree: Path, module: str) -> list[str]:
    """What in the branch's `module` differs from the recipe pdv's script copies; empty when none."""
    if module == "frontend":
        watch, steps, called = FRONTEND_WATCH, FRONTEND_STEPS, FRONTEND_CALLED
    else:
        watch, steps, called = EXPORTER_WATCH, EXPORTER_STEPS, EXPORTER_CALLED
    found = []
    if _text(tree / module / "scripts" / "watch") != watch:
        found.append(f"{module}/scripts/watch")
    have = _steps(tree, module)
    if have is None:
        return found + [f"{module}/package.json"]
    found += [f"{module}/package.json {name}" for name, value in steps.items() if have.get(name) != value]
    found += [f"{module}/package.json {name} (missing)" for name in called if name not in have]
    return found


def matches(tree: Path | None, module: str) -> bool:
    """Whether pdv's script for `module` may run on this tree; says once why not."""
    if tree is None:
        return False
    found = differences(tree, module)
    if found and (str(tree), module) not in _noted:
        _noted.add((str(tree), module))
        print(f"note: the {module} watch of {tree} differs from develop's ({', '.join(found)}); "
              f"its own ./scripts/watch runs, without pdv's heap, cache and install settings.",
              file=sys.stderr)
    return not found


def install(source: Path) -> None:
    """Write pdv's scripts to `<source>/.devenv/bin/`, replacing older copies."""
    bin_dir = devenv_dir.root(source) / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name in INSTALLED:
        content = (SCRIPTS / name).read_bytes()
        target = bin_dir / name
        try:
            if target.read_bytes() == content:
                continue
        except OSError:
            pass
        tmp = bin_dir / f".{name}.tmp"
        tmp.write_bytes(content)
        tmp.chmod(0o755)
        tmp.replace(target)
