"""`pdv serve`: make nginx serve another checkout's frontend, built first."""

import sys

from .. import devenv_dir, recipes, serve, services, settings
from ..command import Command, PdvError, add_ws
from ..devenv_dir import CONTAINER_PENPOT
from . import ws_exec


def arguments(parser):
    add_ws(parser)
    parser.add_argument("name", nargs="?", metavar="NAME",
                        help="the checkout: penpot (the workspace's), a worktree in its .worktrees/ "
                             "(pdv wt new), or a name under ~/workdir or ~/workdir/worktrees; "
                             "none prints what is served")
    parser.add_argument("--watcher", action="store_true",
                        help="keep a watcher on NAME in the frontend window, in place of a one-off build")


def build_env(environ, from_config: list[tuple[str, str]] = ()) -> list[tuple[str, str]]:
    """The caller's PENPOT_DEVENV_* settings, then config.toml's, then pdv's defaults for the rest."""
    env = [(k, v) for k, v in environ.items() if k.startswith("PENPOT_DEVENV_") and k != services.VARIABLE]
    env += [(k, v) for k, v in from_config if k not in environ]
    return env + settings.defaults(environ, {k for k, _ in env})


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    if not args.name:
        if args.watcher:
            raise PdvError("--watcher needs a NAME", 2)
        print(f"[{inst.name}] {serve.describe(shell)}")
        return 0
    if not serve.available(shell):
        raise PdvError(f"[{inst.name}] this image's nginx cannot switch checkouts; build one from a "
                       "develop checkout with `pdv image build`, or wait for the image release (D48)", 1)

    checkout = serve.resolve(shell, args.name)
    main = checkout == CONTAINER_PENPOT
    source = inst.source_path
    devenv_dir.ensure_layout(source)
    recipes.install(source)
    environ = dict(ctx.environ)
    watched = services.recorded_watch(shell) or services.watched_checkout(shell)
    away = watched is not None and watched != CONTAINER_PENPOT

    if main:
        if away:
            print(f"[{inst.name}] the frontend watch goes back to {CONTAINER_PENPOT}...", flush=True)
            serve.restart_frontend(shell, environ, source, None)
        elif args.watcher and watched is None:
            [result] = services.ensure(shell, ["frontend"], environ, source=source)
            if result.state != "ready":
                raise PdvError(f"[{inst.name}] the frontend is {result.state}; see `pdv svc logs frontend`", 1)
    elif watched == checkout:
        print(f"[{inst.name}] the frontend watch already runs in {checkout}.")
    else:
        serve.check_recipe(shell, checkout, args.watcher)
        env = build_env(ctx.environ, ws_exec.config_pairs(ctx, inst.n))
        if args.watcher:
            print(f"[{inst.name}] preparing {checkout}...", flush=True)
            serve.build(shell, checkout, env, prepare_only=True)
            print(f"[{inst.name}] the frontend watch moves to {checkout}...", flush=True)
            try:
                serve.restart_frontend(shell, environ, source, checkout)
            except PdvError:
                # Nothing new is served: the watch, and storybook, go back where they were.
                print(f"[{inst.name}] the watch in {checkout} did not start; back to "
                      f"{CONTAINER_PENPOT}...", file=sys.stderr, flush=True)
                serve.restart_frontend(shell, environ, source, None)
                raise
        else:
            print(f"[{inst.name}] building {checkout}...", flush=True)
            serve.build(shell, checkout, env)
            if away:
                print(f"[{inst.name}] the frontend watch goes back to {CONTAINER_PENPOT}...", flush=True)
                serve.restart_frontend(shell, environ, source, None)

    serve.select(shell, args.name)
    print(f"[{inst.name}] serving {checkout}.")
    return 0


COMMAND = Command(
    path=("serve",),
    summary="serve another checkout's frontend, built first",
    description="Make the workspace's nginx serve the frontend of another checkout, with the backend\n"
                "already running: penpot (the workspace's own), a worktree of it made with\n"
                "pdv wt new, or NAME under ~/workdir or ~/workdir/worktrees. pdv prepares the\n"
                "checkout (dependencies, config.js, the renderer output and the shadow-cljs cache,\n"
                "copied from the workspace's checkout when they match) and builds its frontend\n"
                "once; with --watcher, the frontend window watches it instead, until another\n"
                "checkout is served. A checkout that does not build is not served.\n\n"
                "  pdv serve                       what is served\n"
                "  pdv serve feature-x             build and serve the worktree feature-x\n"
                "  pdv serve feature-x --watcher   and keep rebuilding it\n"
                "  pdv serve penpot                back to the workspace's checkout",
    run=run,
    arguments=arguments,
    order=3,
)
