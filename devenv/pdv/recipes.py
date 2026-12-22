"""The watch recipes pdv runs in place of the branch's (D53).

pdv's settings (heap limits, kept caches, the install left out, the
storybook build following the selection) are applied by pdv's own scripts,
in `devenv/pdv/scripts/`, which pdv installs in the checkout's
`.devenv/bin/`. They do what develop's watch scripts and `package.json`
steps do, so they hold only while the branch's recipe is develop's: pdv
compares the parts it copies, and a branch whose recipe differs runs its
own `./scripts/watch`, without pdv's settings.

The backend's `backend-start` copies develop's `start-dev`, to put the
configured flags after `_env`'s (D76); with a branch whose `start-dev`
differs it runs the branch's, with pdv's JVM options alone.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path

from . import devenv_dir

SCRIPTS = Path(__file__).parent / "scripts"
INSTALLED = ("watch-cache", "frontend-watch", "exporter-watch", "exporter-run", "backend-start",
             "frontend-build", "select-worktree", "run-tests", "nrepl-eval", "status-window", "service-menu",
             "browser-start", "browser-forward", "browser-screenshot", "db-ensure", "db-seed", "seed.clj",
             "verify.clj")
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
    "watch:storybook": ('pnpm run build:storybook:assets && concurrently --kill-others-on-fail '
                        '"storybook dev -p 3451 -h 0.0.0.0 --no-open" "node ./scripts/watch-storybook.js"'),
}
# What `frontend-watch tests` copies, its nodemon with the :test build on the app's server. Checked
# for frontend-tests alone: a branch that changes it keeps pdv's app and storybook watch.
TESTS_STEPS = {
    "watch:test": ('mkdir -p target/tests && concurrently "clojure -M:dev:shadow-cljs watch test" '
                   '"nodemon -C -d 2 -w target/tests --exec \'node target/tests/test.js\'"'),
}
EXPORTER_STEPS = {
    "watch:app": "pnpm run build:wasm && pnpm run clear:shadow-cache && clojure -M:dev:shadow-cljs watch main",
}
# What `exporter-run` copies after its compile: the exporter's start once its build is there.
EXPORTER_START = ("#!/usr/bin/env bash\n\nSCRIPT_DIR=$(dirname $0);\n"
                  "source $SCRIPT_DIR/../../backend/scripts/_env;\n\n"
                  "if [ -f $SCRIPT_DIR/../../backend/scripts/_env.local ]; then\n"
                  "    source $SCRIPT_DIR/../../backend/scripts/_env.local;\nfi\n\n"
                  "export PENPOT_INTERNAL_URI=https://localhost:3449/\n\n"
                  "bb -i '(babashka.wait/wait-for-port \"localhost\" 9630)';\n"
                  "bb -i '(babashka.wait/wait-for-path \"target/app.js\")';\n"
                  "sleep 2;\n\nexec node target/app.js\n")
# What `backend-start` copies: develop's backend/scripts/start-dev.
BACKEND_START = ("#!/usr/bin/env bash\n\nSCRIPT_DIR=$(dirname $0);\nsource $SCRIPT_DIR/_env;\n\n"
                 "if [ -f $SCRIPT_DIR/_env.local ]; then\n    source $SCRIPT_DIR/_env.local;\nfi\n\n"
                 "# Ensure the object storage bucket exists.\nsetup_s3_bucket;\n\n"
                 "shift 1;\nset -ex\nexec clojure -A:jmx-remote -A:dev -M -m app.main \"$@\";\n")
# The branch's steps pdv's scripts call by name.
FRONTEND_CALLED = ("clear:shadow-cache", "clear:wasm", "build:wasm", "watch:app:assets",
                   "watch:app:libs", "build:storybook:assets")
EXPORTER_CALLED = ("clear:shadow-cache", "build:wasm")
# What `frontend-build` calls by name, for `pdv serve`; its compile copies watch:app:main's builds.
BUILD_CALLED = ("build:app:assets", "build:app:libs", "clear:shadow-cache", "build:wasm")

# The services whose start line pdv's scripts replace, and the module each reads.
# frontend-tests is the frontend's check and watch:test.
MODULE = {"frontend": "frontend", "storybook": "frontend", "frontend-tests": "frontend-tests",
          "exporter": "exporter"}

_noted: set[tuple[str, str]] = set()


Reader = Callable[[str], "str | None"]


def file_reader(tree: Path) -> Reader:
    """Reads a path relative to `tree`, or None when it cannot."""
    def read(rel: str) -> str | None:
        try:
            return (tree / rel).read_text()
        except OSError:
            return None
    return read


def _steps(read: Reader, module: str) -> dict | None:
    try:
        return json.loads(read(f"{module}/package.json") or "").get("scripts") or {}
    except (ValueError, AttributeError):
        return None


def differences(tree: Path | None, module: str, read: Reader | None = None, *,
                called: tuple[str, ...] = ()) -> list[str]:
    """What in the branch's `module` differs from the recipe pdv's script copies; empty when none.

    `read` reads the checkout's files when they are not the host's, as inside a
    container; `called` names more steps that must exist.
    """
    read = read or file_reader(tree)
    if module == "frontend-tests":
        found = differences(tree, "frontend", read, called=called)
        have = _steps(read, "frontend") or {}
        return found + [f"frontend/package.json {name}" for name, value in TESTS_STEPS.items()
                        if have.get(name) != value and "frontend/package.json" not in found]
    if module == "frontend":
        watch, steps, names = FRONTEND_WATCH, FRONTEND_STEPS, FRONTEND_CALLED
    else:
        watch, steps, names = EXPORTER_WATCH, EXPORTER_STEPS, EXPORTER_CALLED
    names = tuple(dict.fromkeys(names + called))
    found = []
    if read(f"{module}/scripts/watch") != watch:
        found.append(f"{module}/scripts/watch")
    have = _steps(read, module)
    if have is None:
        return found + [f"{module}/package.json"]
    found += [f"{module}/package.json {name}" for name, value in steps.items() if have.get(name) != value]
    found += [f"{module}/package.json {name} (missing)" for name in names if name not in have]
    return found


def run_differences(tree: Path | None, read: Reader | None = None) -> list[str]:
    """What keeps `exporter-run` from copying the branch's exporter; empty when nothing does."""
    read = read or file_reader(tree)
    found = differences(tree, "exporter", read)
    if read("exporter/scripts/wait-and-start.sh") != EXPORTER_START:
        found.append("exporter/scripts/wait-and-start.sh")
    return found


def backend_matches(tree: Path | None, read: Reader | None = None) -> bool:
    """Whether `backend-start` may copy the branch's start-dev; says once why not."""
    if tree is None:
        return False
    read = read or file_reader(tree)
    if read("backend/scripts/start-dev") == BACKEND_START:
        return True
    if (str(tree), "backend") not in _noted:
        _noted.add((str(tree), "backend"))
        print(f"note: the backend start of {tree} differs from develop's (backend/scripts/start-dev); "
              "it runs as it is, so the configured flags come before _env's own.", file=sys.stderr)
    return False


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
    """Write pdv's scripts to `<source>/.devenv/bin/`, replacing older copies, and pdv's own code (D64)."""
    from . import selfcopy
    selfcopy.install(source)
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
