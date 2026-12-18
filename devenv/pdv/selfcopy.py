"""pdv inside the container: a copy of pdv's code in the checkout's `.devenv/pdv/` (D64).

The container has no pdv of its own: the image carries none, and pdv's code
lives in its own repository (D39). So every start copies the code that runs
into the checkout, which the container mounts, as it installs its watch
scripts there (`recipes`), and `ws start` links `/usr/local/bin/pdv` to the
copy's launcher. The container's pdv is then the host's, of the last start;
nothing is mounted, so the container's mounts stay as recorded.
"""

import hashlib
import shutil
from pathlib import Path

from . import devenv_dir

# pdv's code: devenv/, holding launcher, main.py and the pdv package.
CODE = Path(__file__).resolve().parent.parent
DIR = "pdv"
STAMP = ".digest"
WRAPPER = "#!/bin/sh\n# pdv's launcher, from the copy pdv's last start left in .devenv/pdv/.\n" \
          'exec python3 "$(dirname "$(readlink -f "$0")")/../pdv/launcher" "$@"\n'
# The command on the container's PATH, a link to the checkout's wrapper.
CONTAINER_LINK = "/usr/local/bin/pdv"
CONTAINER_WRAPPER = f"{devenv_dir.CONTAINER_PENPOT}/.devenv/bin/pdv"


def files(code: Path = CODE) -> list[Path]:
    """The files that make pdv run, relative to `code`, sorted."""
    found = [Path("launcher"), Path("main.py")]
    for path in sorted((code / "pdv").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            found.append(path.relative_to(code))
    return found


def digest(code: Path = CODE) -> str:
    h = hashlib.sha256()
    for rel in files(code):
        h.update(str(rel).encode() + b"\0" + (code / rel).read_bytes() + b"\0")
    return h.hexdigest()


def install(source: Path, code: Path = CODE) -> bool:
    """Copy pdv's code into `<source>/.devenv/pdv/` and write the wrapper; True when it copied.

    A copy with the same digest is left alone, and so is the copy pdv runs from.
    """
    root = devenv_dir.root(source)
    target = root / DIR
    try:
        if code.resolve() == target.resolve():
            return False
    except OSError:
        pass
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    wrapper = bin_dir / "pdv"
    try:
        if wrapper.read_text() != WRAPPER:
            raise OSError
    except OSError:
        tmp = bin_dir / ".pdv.tmp"
        tmp.write_text(WRAPPER)
        tmp.chmod(0o755)
        tmp.replace(wrapper)
    want = digest(code)
    try:
        if (target / STAMP).read_text().strip() == want:
            return False
    except OSError:
        pass
    fresh = root / f".{DIR}.new"
    shutil.rmtree(fresh, ignore_errors=True)
    for rel in files(code):
        dest = fresh / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(code / rel, dest)
    (fresh / STAMP).write_text(want + "\n")
    old = root / f".{DIR}.old"
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        target.rename(old)
    fresh.rename(target)
    shutil.rmtree(old, ignore_errors=True)
    return True


def link_in_container(docker, container: str) -> bool:
    """Put the checkout's pdv on the container's PATH; the link lives as long as the container."""
    return docker.exec(container, "sudo", "ln", "-sfn", CONTAINER_WRAPPER, CONTAINER_LINK, capture=True).ok
