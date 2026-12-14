"""`pdv image pull`: fetch the devenv image from the registry."""

from .. import image
from ..command import Command, PdvError


def run(ctx, args):
    docker, tag = ctx.docker, ctx.host.devenv_tag
    name = image.name(tag)
    if not docker.pull(name).ok:
        raise PdvError(f"could not pull {name}")
    image.forget_registry(ctx.environ, tag)
    behind = sorted(n for n in docker.workspaces(running_only=False)
                    if image.container_behind(docker, ctx.instance(n).container, tag))
    for n in behind:
        flag = "" if n == 0 else f" --ws {n}"
        print(f"[ws{n}] its container keeps the older image until `pdv ws start{flag} --recreate`.")
    return 0


COMMAND = Command(
    path=("image", "pull"),
    summary="fetch the devenv image from the registry",
    description="Fetch the devenv image (penpotapp/devenv, tag DEVENV_TAG or latest) from the registry,\n"
                "and name the workspaces whose containers still run an older one.",
    run=run,
    order=1,
)
