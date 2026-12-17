"""`pdv ws drop`: `pdv ws stop`, and on a full teardown the devenv image too."""

from ..docker import IMAGE
from ..command import Command, PdvError
from . import ws_stop


def run(ctx, args):
    status = ws_stop.run(ctx, args)
    if status:
        return status
    if args.all or ctx.ws(args.ws) == 0:
        # The image starts use, which a pull brings back; other tags, a local build
        # among them, may not come back, and stay.
        tag = ctx.host.devenv_tag
        tags = ctx.docker.image_tags(IMAGE)
        if tag in tags:
            print(f"Removing {IMAGE}:{tag}; the next start pulls it again.")
            if not ctx.docker.remove_images([f"{IMAGE}:{tag}"]).ok:
                raise PdvError(f"could not remove {IMAGE}:{tag}; a container may still use it "
                               "(`pdv ws list` shows the workspaces)", 1)
        others = [t for t in tags if t != tag]
        if others:
            print(f"Kept {', '.join(f'{IMAGE}:{t}' for t in others)}; `docker rmi` removes one.")
    return 0


COMMAND = Command(
    path=("ws", "drop"),
    summary="stop a workspace; with ws0 or --all, also remove the devenv image",
    description="Stop a workspace as `pdv ws stop` does, volumes kept. For ws0 or --all it also\n"
                "removes the devenv image starts use (DEVENV_TAG's, latest by default), so the next\n"
                "start pulls a fresh one; other tags, such as a local build, are kept.",
    run=run,
    arguments=ws_stop.arguments,
    order=7,
)
