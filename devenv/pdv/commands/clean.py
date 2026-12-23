"""`pdv clean`: remove what a start rebuilds or downloads again, by category (D80).

The paths are measured on the host and removed by a one-shot container that
mounts only the checkout or the home volume, as root: files a service wrote may
belong to the container's user, which rootless Docker maps to another uid.
"""

from pathlib import Path

from .. import confirm, disk, image
from ..command import Command, PdvError
from .du import short, workspaces


def arguments(parser):
    parser.add_argument("categories", nargs="+", metavar="CATEGORY", choices=disk.CLEANABLE,
                        help="what to remove: " + ", ".join(disk.CLEANABLE))
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--ws", metavar="N", help="the workspace to clean")
    which.add_argument("--all", action="store_true", help="every workspace, ws0 and the linked slots included")
    parser.add_argument("--yes", action="store_true", help="remove without asking, as a script must")


def one_shot(ctx, mount: str, target: str, *command: str):
    return ctx.docker.run(["docker", "run", "--rm", "--network", "none", "--user", "0", "--entrypoint", command[0],
                           "-v", f"{mount}:{target}", image.name(ctx.host.devenv_tag), *command[1:]], capture=True)


def home_sizes(ctx, volume: str) -> dict[str, int]:
    """KB of each download cache in the home volume that exists."""
    paths = [f"{disk.HOME}/{rel}" for rel in disk.DOWNLOADS]
    r = one_shot(ctx, volume, disk.HOME, "sh", "-c", 'for p in "$@"; do [ -e "$p" ] && du -sk "$p"; done; true',
                 "sh", *paths)
    sizes = {}
    for line in r.stdout.splitlines():
        size, _, path = line.partition("\t")
        if size.isdigit():
            sizes[path] = int(size)
    return sizes


def run(ctx, args):
    if ctx.in_container or ctx.checkout is None:
        raise PdvError("pdv clean runs on the host", 2)
    if ctx.copy is not None:
        raise PdvError(f"run pdv clean from the main checkout; this is ws{ctx.copy}'s", 2)
    found = workspaces(ctx, ctx.ws(args.ws) if args.ws is not None else None)
    plan, refused = [], []
    for name, checkout, _ in found:
        inst = ctx.instance(int(name[2:]))
        running = ctx.docker.state(inst.container) == "running"
        for category in dict.fromkeys(args.categories):
            if running and category in disk.NEEDS_STOPPED:
                refused.append(f"[{name}] {category}: its workspace is running; `pdv ws stop --ws {name[2:]}` first")
                continue
            if category == "downloads":
                volume = inst.user_data_volume
                for path, kb in home_sizes(ctx, volume).items():
                    plan.append((name, category, ("volume", volume), path, kb))
                continue
            paths = disk.clean_paths(checkout, category)
            # Never a path that holds a tracked file, whatever the category says.
            for path in list(paths):
                tracked = ctx.run(["git", "-C", str(checkout), "ls-files", "--", str(path.relative_to(checkout))],
                                  capture=True)
                if tracked.ok and tracked.stdout.strip():
                    refused.append(f"[{name}] {category}: {path.relative_to(checkout)} holds tracked files; left")
                    paths.remove(path)
            if not paths:
                continue
            r = ctx.run(["du", "-sk", *map(str, paths)], capture=True)
            sizes = {p: int(s) for s, _, p in (line.partition("\t") for line in r.stdout.splitlines()) if s.isdigit()}
            for path in paths:
                plan.append((name, category, ("checkout", checkout), str(path), sizes.get(str(path), 0)))
    for line in refused:
        print(line)
    if not plan:
        print("nothing to remove." if not refused else "nothing removed.")
        return 1 if refused else 0
    def shown(where, path):
        kind, root = where
        return str(Path(path).relative_to(root)) if kind == "checkout" else f"{root}: {path}"
    lines = [f"[{name}] {category}: {shown(where, path)} {short(kb * 1024)}" for name, category, where, path, kb in plan]
    total = sum(kb for *_, kb in plan)
    confirm.ask("pdv clean removes:\n  " + "\n  ".join(lines) + f"\nin all {short(total * 1024)}.",
                args.yes, nothing="nothing was removed")
    failed = 0
    for name, category, (kind, where), path, _ in plan:
        if kind == "volume":
            r = one_shot(ctx, where, disk.HOME, "rm", "-rf", "--", path)
        else:
            inside = f"/clean/{Path(path).relative_to(where)}"
            r = one_shot(ctx, str(where), "/clean", "rm", "-rf", "--", inside)
        if not r.ok:
            failed += 1
            print(f"[{name}] could not remove {path}: {(r.stderr or r.stdout).strip()[:200]}")
    print(f"removed {len(plan) - failed} of {len(plan)}, {short(total * 1024)} before; "
          "a start builds or downloads them again.")
    return 1 if failed or refused else 0


COMMAND = Command(
    path=("clean",),
    summary="remove what a start rebuilds or downloads again, by category",
    description="Remove a category of a workspace's disk, after saying which folders and how\n"
                "much: wasm-old (the renderer's build folders besides frontend/ and exporter/),\n"
                "wasm (all of render-wasm/target), caches (shadow-cljs, .cpcache, the .lsp and\n"
                ".clj-kondo caches), node_modules, logs (rotated and old backend logs) and downloads\n"
                "(the home volume's cargo registry, Playwright browsers, pnpm, npm and Maven\n"
                "caches). wasm, caches, node_modules and downloads need the workspace stopped.\n"
                ".git, tmp/, worktrees, backend/assets and any path with a tracked file are\n"
                "never removed. `pdv du` shows the sizes first.",
    run=run,
    arguments=arguments,
)
