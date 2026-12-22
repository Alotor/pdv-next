"""The e2e report of `pdv test e2e` (items 4E.4, D74, D75): where it is written, how the
workspace's nginx serves it, and the failed tests read from Playwright's JSON report."""

import base64
import json
import re
from pathlib import Path

from .command import PdvError
from .devenv_dir import CONTAINER_PENPOT
from .shell import Shell

# In the workspace's own checkout, whichever checkout or worktree ran the tests.
REPORT_DIR = ".devenv/run/playwright-report"
JSON_FILE = ".devenv/run/playwright.json"
URL_PATH = "/playwright-report/"

NGINX_CONF = "/etc/nginx/nginx.conf"
CANDIDATE = "/tmp/pdv-nginx-report.conf"
LOCATION = f"location {URL_PATH} {{ alias {CONTAINER_PENPOT}/{REPORT_DIR}/; }}"
_ROOT = re.compile(r"^(\s*)root \$penpot_checkout/frontend/resources/public;\n", re.M)


def with_location(text: str) -> str:
    """nginx.conf with the report's location after the server's root line; unchanged when it is there."""
    if LOCATION in text:
        return text
    m = _ROOT.search(text)
    if not m:
        raise PdvError("nginx.conf has no `root $penpot_checkout/frontend/resources/public;` line to put "
                       "the report's location after; is this an unexpected devenv image?")
    return text[:m.end()] + f"{m.group(1)}{LOCATION}\n" + text[m.end():]


def serve(shell: Shell) -> bool:
    """Add the location to the container's nginx when it is missing: test, install, reload.
    True when nginx changed. As `backend:remote` does, from the host or inside."""
    current = shell.exec("cat", NGINX_CONF, capture=True)
    if not current.ok:
        raise PdvError(f"could not read {NGINX_CONF}")
    wanted = with_location(current.stdout)
    if wanted == current.stdout:
        return False
    encoded = base64.b64encode(wanted.encode()).decode()
    steps = (
        (("sudo", "bash", "-c", 'printf %s "$1" | base64 -d > "$2"', "_", encoded, CANDIDATE), "write"),
        (("sudo", "nginx", "-t", "-c", CANDIDATE), "test"),
        (("sudo", "cp", CANDIDATE, NGINX_CONF), "install"),
        (("sudo", "nginx", "-s", "reload"), "reload"),
    )
    for command, what in steps:
        r = shell.exec(*command, capture=True)
        if not r.ok:
            raise PdvError(f"nginx with the report's location: {what} failed: {(r.stderr or r.stdout).strip()}")
    return True


def url(public_http_port: int) -> str:
    """Over plain HTTP: the trace viewer's service worker needs an origin the browser trusts."""
    return f"http://localhost:{public_http_port}{URL_PATH}"


def _tests(suite: dict):
    for spec in suite.get("specs", []):
        for test in spec.get("tests", []):
            yield spec, test
    for child in suite.get("suites", []):
        yield from _tests(child)


def failures(data: dict, to_host=lambda p: p) -> list[dict]:
    """Each test Playwright counts as unexpected: where, its error's first line, its files."""
    out = []
    for suite in data.get("suites", []):
        for spec, test in _tests(suite):
            if test.get("status") != "unexpected" or not test.get("results"):
                continue
            last = test["results"][-1]
            errors = last.get("errors") or ([last["error"]] if last.get("error") else [])
            message = next((e.get("message", "") for e in errors if e.get("message")), "")
            message = re.sub(r"\x1b\[[0-9;]*m", "", message).strip().splitlines()
            files = {}
            for a in last.get("attachments", []):
                if not a.get("path"):
                    continue
                name = a.get("name", "")
                kind = next((k for k in ("expected", "actual", "diff") if name.endswith(f"-{k}.png")),
                            name if name in ("trace", "video", "screenshot") else None)
                if kind:
                    files[kind] = to_host(a["path"])
            out.append({
                "test": f"{spec.get('file')}:{spec.get('line')} › {spec.get('title')}",
                "project": test.get("projectName"),
                "error": message[0] if message else "",
                **({"files": files} if files else {}),
            })
    return out


def read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None
