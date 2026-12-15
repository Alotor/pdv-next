"""`pdv ws drop`: `pdv ws stop`, and on a full teardown the devenv image too."""

from ..docker import IMAGE
from ..command import Command
from . import ws_stop


def run(ctx, args):
    status = ws_stop.run(ctx, args)
    if status:
        return status
    if args.all or ctx.ws(args.ws) == 0:
        ids = ctx.docker.images(IMAGE)
        if ids:
            print(f"Removing the devenv images ({IMAGE}); the next start pulls one again.")
            ctx.docker.remove_images(ids)
    return 0


COMMAND = Command(
    path=("ws", "drop"),
    summary="stop a workspace; with ws0 or --all, also remove the devenv image",
    description="Stop a workspace as `pdv ws stop` does, volumes kept. For ws0 or --all it also\n"
                "removes every local devenv image, so the next start pulls or builds a fresh one.",
    run=run,
    arguments=ws_stop.arguments,
    order=7,
)
