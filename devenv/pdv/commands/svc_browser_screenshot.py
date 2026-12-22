"""`pdv svc browser screenshot`: a PNG from the workspace's browser service (item 4E.3, D75)."""

import json
import time

from .. import devenv_dir, recipes, services
from ..command import Command, PdvError, add_ws
from ..devenv_dir import CONTAINER_PENPOT

SCRIPT = f"{recipes.CONTAINER_BIN}/browser-screenshot"
FOLDER = ".devenv/screenshots"
_MKDIR_THEN = 'mkdir -p "$(dirname "$1")" && exec "$0" "$@"'


def arguments(parser):
    add_ws(parser)
    parser.add_argument("url", nargs="?", metavar="URL",
                        help="a page to open in a new tab first; a path (/#/...) is on the workspace's "
                             "public URI. Without it, the browser's first tab")
    parser.add_argument("--full-page", action="store_true", help="the whole page, not only the window")
    parser.add_argument("--json", action="store_true", help="one JSON object: path, url, title")


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    flag = "" if inst.n == 0 or ctx.in_container else f" --ws {inst.n}"
    rows = {row.name: row.state for row in services.status_rows(shell, source=inst.source_path) or []}
    if rows.get("browser") != "ready":
        raise PdvError(f"[{inst.name}] the browser service is {rows.get('browser', 'stopped')}; "
                       f"`pdv svc ensure browser{flag}` starts it", 1)
    devenv_dir.ensure_layout(inst.source_path)
    recipes.install(inst.source_path)
    name = time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + ".png"
    inside = f"{CONTAINER_PENPOT}/{FOLDER}/{name}"
    url = args.url
    if url and url.startswith("/"):
        url = inst.public_uri.rstrip("/") + url
    argv = [SCRIPT, inside, *([url] if url else []), *(["--full-page"] if args.full_page else [])]
    r = shell.exec("sudo", "-EH", "-u", "penpot", "bash", "-c", _MKDIR_THEN, *argv, capture=True)
    if not r.ok:
        detail = (r.stderr or r.stdout).strip().replace("browser-screenshot: ", "")
        raise PdvError(f"[{inst.name}] the screenshot failed: {detail}", 1)
    try:
        shot = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        shot = {}
    path = inside if ctx.in_container else str(inst.source_path / FOLDER / name)
    result = {"workspace": inst.name, "path": path, "url": shot.get("url"), "title": shot.get("title")}
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(path)
        print(f"  {result['url']}" + (f"  ({result['title']})" if result["title"] else ""))
    return 0


COMMAND = Command(
    path=("svc", "browser", "screenshot"),
    summary="save a PNG of the browser service's page",
    description="Save a picture of the workspace's headless browser (`pdv svc ensure browser`)\n"
                "under the checkout's .devenv/screenshots/ and print its path. With a URL, a new\n"
                "tab opens it, waits for its load and two seconds more, and closes; a path\n"
                "(/#/...) is on the workspace's public URI. Without a URL, the browser's first tab.\n\n"
                "  pdv svc browser screenshot --ws 1 /\n"
                "  pdv svc browser screenshot --ws 1 --full-page",
    run=run,
    arguments=arguments,
)
