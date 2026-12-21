"""browse for an agent in a workspace's container, and the browser it drives (D72, D73).

browse's relay runs in the container at the workspace's port (`Instance.browse_port`),
published on the host's loopback by pdv's compose file, which also sets
OPENCODE_BROWSER_PORT in the container's environment. This module installs browse
there, gives it to the agents installed there, and sets up the developer's Chrome
for the workspace: a user data folder of pdv's own, the extension, the pairing.
"""

import base64
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .command import PdvError

# The version every workspace runs, until the image carries it (D48).
VERSION = "0.5.1"
INSTALL_URL = "https://opencode.ai/browse/install"
USER = "penpot"
HOME = "/home/penpot"
BIN = f"{HOME}/.local/bin/browse"
# The agents `browse install -a` can set up that a developer may install in the container.
CLIENTS = ("opencode", "claude", "codex")
OPENCODE_CONFIG = f"{HOME}/.config/opencode"

EXTENSION_ID = "mfnicocicmmlkpjnaffgihfjhdgjkdjg"
STORE_URL = f"https://chromewebstore.google.com/detail/{EXTENSION_ID}"
CHROMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
MAC_CHROMES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               "/Applications/Chromium.app/Contents/MacOS/Chromium")
# The certificate the workspace's web server serves: Penpot's docker/devenv/files/selfsigned.crt.
CERT = "/home/selfsigned.crt"

# How long pdv waits for the developer to add the extension, and for the pairing.
EXTENSION_WAIT = 600
PAIR_WAIT = 120


@dataclass(frozen=True)
class Workspace:
    """What this module needs of a running workspace."""

    name: str
    container: str
    port: int
    uri: str


def exec_in(ctx, ws: Workspace, script: str, capture: bool = True):
    """Runs a bash script in the container as penpot, with its login environment."""
    return ctx.docker.exec(ws.container, "bash", "-lc", script, user=USER, capture=capture)


# ------------------------------------------------------------------ in the container

def installed_version(ctx, ws: Workspace) -> str | None:
    r = exec_in(ctx, ws, f"{BIN} --version 2>/dev/null")
    text = r.stdout.strip()
    return text if r.ok and text else None


def ensure_installed(ctx, ws: Workspace) -> bool:
    """browse at VERSION in the home volume, its relay on every interface and its updates off.

    Returns whether it installed anything.
    """
    current = installed_version(ctx, ws)
    if current == VERSION:
        return False
    what = f"browse {VERSION}" + (f" (it has {current})" if current else "")
    print(f"[{ws.name}] installing {what} in its home volume...", flush=True)
    script = (f"set -o pipefail; curl -fsSL {INSTALL_URL} | bash -s -- --version {VERSION} "
              "--no-setup --no-modify-path")
    r = exec_in(ctx, ws, script)
    if not r.ok or installed_version(ctx, ws) != VERSION:
        detail = (r.stderr or r.stdout).strip().splitlines()[-3:]
        raise PdvError(f"[{ws.name}] could not install browse {VERSION}"
                       + (": " + " / ".join(detail) if detail else ""))
    # `set hostname` restarts a running relay and prints a pairing code for a remote
    # browser, which nothing here uses.
    for command in ("set hostname 0.0.0.0", "update --mode off"):
        r = exec_in(ctx, ws, f"{BIN} {command}")
        if not r.ok:
            raise PdvError(f"[{ws.name}] `browse {command}` failed: {(r.stderr or r.stdout).strip()}")
    return True


def clients(ctx, ws: Workspace) -> list[str]:
    """The agents of CLIENTS on the container's PATH, for penpot."""
    r = exec_in(ctx, ws, "for c in " + " ".join(CLIENTS) + "; do command -v $c >/dev/null && echo $c; done")
    return [line for line in r.stdout.split() if line in CLIENTS]


def add_to_agents(ctx, ws: Workspace) -> None:
    """browse's MCP entry in the user-level configuration of each agent installed in the container.

    A configuration folder mounted from the host is the developer's own and also
    serves their host's agent, where the entry would start the host's browse on
    the container's port: that client is left out, and the entry printed.
    """
    found = clients(ctx, ws)
    mounted = "opencode" in found and ctx.docker.mount_source(ws.container, OPENCODE_CONFIG)
    named = [c for c in found if not (c == "opencode" and mounted)]
    if mounted:
        print(f"[{ws.name}] opencode's configuration is {mounted}, mounted from the host: browse is not "
              "added there. Its MCP entry, to add by hand if you want it in that file:\n"
              f'  "browse": {{"type": "local", "command": ["browse", "mcp"]}}')
    if not named:
        if not found:
            print(f"[{ws.name}] no agent installed in the container ({', '.join(CLIENTS)}); an agent "
                  "installed later gets browse with `pdv browser` again.")
        return
    r = exec_in(ctx, ws, f"{BIN} install -a {' '.join(named)} --no-open --no-wait --no-modify-path")
    if not r.ok:
        raise PdvError(f"[{ws.name}] `browse install -a {' '.join(named)}` failed: "
                       f"{(r.stderr or r.stdout).strip()}")
    print(f"[{ws.name}] browse is among the MCP servers of: {', '.join(named)} (restart a running one).")


def paired(ctx, ws: Workspace) -> bool:
    """Whether a browser is paired with the workspace's relay."""
    r = exec_in(ctx, ws, f"{BIN} pair --list")
    return r.ok and _lists_a_browser(r.stdout)


def relay_state(ctx, ws: Workspace) -> str:
    """`unpublished`, `not installed`, `not paired` or `paired`, for `pdv ws status`."""
    if not ctx.docker.publishes(ws.container, ws.port):
        return "unpublished"
    r = exec_in(ctx, ws, f"if [ -x {BIN} ]; then {BIN} pair --list; else echo NOT-INSTALLED; fi")
    if "NOT-INSTALLED" in r.stdout:
        return "not installed"
    return "paired" if r.ok and _lists_a_browser(r.stdout) else "not paired"


def _lists_a_browser(text: str) -> bool:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return bool(lines) and not any(line.lower().startswith("no ") for line in lines)


def pair(ctx, ws: Workspace, open_link) -> None:
    """Pairs a browser: `browse pair` in the container, its code handed to `open_link`.

    `open_link(url)` opens browse's pairing link in the browser; the call returns
    once the relay says the browser paired, or raises.
    """
    argv = ["docker", "exec", "-u", USER, ws.container, BIN, "pair", "--wait-seconds", str(PAIR_WAIT)]
    proc = start_process(argv)
    code = None
    lines = []
    try:
        for line in proc.stdout:
            lines.append(line.rstrip())
            if code is None and line.startswith("Pairing code:"):
                code = line.split(":", 1)[1].strip()
                open_link(pairing_link(code, ws.port))
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    if code is None:
        raise PdvError(f"[{ws.name}] `browse pair` gave no code: {' / '.join(lines[-3:])}")
    if proc.returncode != 0 or not any(line.lstrip("✓ ").startswith("Paired") for line in lines):
        raise PdvError(f"[{ws.name}] the browser did not pair within {PAIR_WAIT} s. "
                       f"Run `pdv browser --ws {ws.name[2:]}` again.")


def start_process(argv):
    """A process whose output is read line by line (patched in tests)."""
    return subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def pairing_link(code: str, port: int) -> str:
    """The link `browse install` opens itself: the extension's welcome page with the code and the port."""
    return f"chrome-extension://{EXTENSION_ID}/welcome.html#code={code}&port={port}"


def certificate_key(ctx, ws: Workspace) -> str | None:
    """The base64 SHA-256 of the served certificate's public key, as Chrome's SPKI list takes it."""
    script = (f"openssl x509 -in {CERT} -pubkey -noout | openssl pkey -pubin -outform der "
              "| openssl dgst -sha256 -binary | base64")
    r = exec_in(ctx, ws, "set -o pipefail; " + script)
    key = r.stdout.strip()
    try:
        ok = r.ok and len(base64.b64decode(key, validate=True)) == 32
    except ValueError:
        ok = False
    return key if ok else None


# ------------------------------------------------------------------ on the host

def folder(workspaces_dir: Path, name: str) -> Path:
    """The workspace's Chrome user data folder, beside the workspaces folder."""
    return workspaces_dir.parent / "browser" / name


def has_extension(path: Path) -> bool:
    return (path / "Default" / "Extensions" / EXTENSION_ID).is_dir()


def find_chrome(explicit: str | None = None) -> str:
    if explicit:
        found = shutil.which(explicit) or (explicit if os.access(explicit, os.X_OK) else None)
        if not found:
            raise PdvError(f"--chrome {explicit}: no such program", 2)
        return found
    for name in CHROMES:
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "darwin":
        for path in MAC_CHROMES:
            if os.access(path, os.X_OK):
                return path
    raise PdvError("no Chrome or Chromium found (" + ", ".join(CHROMES) + "); name one with --chrome EXE", 1)


def chrome_argv(chrome: str, path: Path, url: str, key: str | None = None) -> list[str]:
    argv = [chrome, f"--user-data-dir={path}", "--no-first-run", "--no-default-browser-check"]
    if key:
        argv.append(f"--ignore-certificate-errors-spki-list={key}")
    return argv + [url]


def launch(argv: list[str]) -> None:
    """Starts Chrome detached; with its folder already open, Chrome opens the URL there and exits."""
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def wait_for_extension(path: Path, timeout: float = EXTENSION_WAIT, poll: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if has_extension(path):
            return True
        time.sleep(poll)
    return has_extension(path)


def describe(argv: list[str]) -> str:
    return shlex.join(argv)
