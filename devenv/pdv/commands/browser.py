"""`pdv browser`: the developer's Chrome for one workspace, paired with its browse (D72, D73)."""

from .. import browse
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--chrome", metavar="EXE",
                        help="the Chromium-family browser to run (default: google-chrome, then chromium)")


def run(ctx, args):
    if ctx.in_container:
        raise PdvError("pdv browser opens a browser on the host; run it there", 2)
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    flag = "" if n == 0 else f" --ws {n}"
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running; `pdv ws start{flag}` first", 1)
    if not ctx.docker.publishes(inst.container, inst.browse_port):
        raise PdvError(f"[{inst.name}] its container does not publish browse's relay port "
                       f"{inst.browse_port}; `pdv ws start{flag} --recreate` adds it", 1)
    chrome = browse.find_chrome(args.chrome)
    ws = browse.Workspace(inst.name, inst.container, inst.browse_port, inst.public_uri)

    browse.ensure_installed(ctx, ws)
    browse.add_to_agents(ctx, ws)

    path = browse.folder(ctx.workspaces_dir, inst.name)
    path.mkdir(parents=True, exist_ok=True)
    key = browse.certificate_key(ctx, ws)

    def open_url(url):
        browse.launch(browse.chrome_argv(chrome, path, url, key))

    if not browse.has_extension(path):
        print(f"[{inst.name}] opening Chrome with a folder of its own ({path}).\n"
              f"[{inst.name}] in that window, click \"Add to Chrome\" on the browse extension's page; "
              f"pdv waits up to {browse.EXTENSION_WAIT // 60} minutes.", flush=True)
        open_url(browse.STORE_URL)
        if not browse.wait_for_extension(path):
            raise PdvError(f"[{inst.name}] the extension was not added; run `pdv browser{flag}` again", 1)
        print(f"[{inst.name}] the extension is in.")
    if not browse.paired(ctx, ws):
        print(f"[{inst.name}] pairing the extension with the workspace's relay (127.0.0.1:{inst.browse_port})...",
              flush=True)
        browse.pair(ctx, ws, open_url)
        print(f"[{inst.name}] paired.")
    open_url(inst.public_uri)
    print(f"[{inst.name}] Penpot is open in its own Chrome window: {inst.public_uri}")
    if not key:
        print(f"[{inst.name}] note: the first visit shows Chrome's certificate warning; "
              "an agent hands that tab to you.")
    return 0


COMMAND = Command(
    path=("browser",),
    summary="the workspace's own Chrome window, paired with browse for its agents",
    description="Open the developer's Chrome with a user data folder of pdv's own for the\n"
                "workspace, beside the workspaces folder, so an agent in the container drives it\n"
                "through browse. The first time it installs browse in the container, adds it to\n"
                "the agents installed there, opens the extension's Chrome Web Store page for one\n"
                "click on \"Add to Chrome\", and pairs the extension by link. Later runs open the\n"
                "workspace's Penpot in that window. The workspace must be running.\n\n"
                "  pdv browser --ws 2\n"
                "  pdv browser --chrome chromium",
    run=run,
    arguments=arguments,
    order=8,
)
