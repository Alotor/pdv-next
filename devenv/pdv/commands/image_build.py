"""`pdv image build`: build the devenv image from the checkout's Dockerfile."""

from .. import image
from ..command import Command, PdvError

BUILDER = "penpot"
PLATFORMS = "linux/amd64,linux/arm64"


def arguments(parser):
    parser.add_argument("--tag", metavar="TAG", help="the tag to build (default: DEVENV_TAG, or latest)")
    parser.add_argument("--push", action="store_true",
                        help=f"build for {PLATFORMS} and push to the registry, then pull it")


def setup_buildx(run) -> None:
    """Emulators for the other platforms, and the `penpot` builder, created once."""
    run(["docker", "run", "--privileged", "--rm", "tonistiigi/binfmt", "--install", "all"])
    if not run(["docker", "buildx", "inspect", BUILDER], capture=True).ok:
        run(["docker", "buildx", "create", "--name", BUILDER, "--use"])
    else:
        run(["docker", "buildx", "use", BUILDER])
    run(["docker", "buildx", "inspect", "--bootstrap"], capture=True)


def run(ctx, args):
    tag = args.tag or ctx.host.devenv_tag
    name = image.name(tag)
    context = ctx.checkout / "docker" / "devenv"
    if not (context / "Dockerfile").is_file():
        raise PdvError(f"no Dockerfile in {context}")
    if args.push:
        print(f"Building and pushing {name} for {PLATFORMS}")
        setup_buildx(ctx.run)
        built = ctx.run(["docker", "buildx", "build", "--platform", PLATFORMS, "--output", "type=registry",
                         "--provenance=mode=max", "--sbom=true", "-t", name, "."], cwd=context)
        if built.ok:
            built = ctx.docker.pull(name)
    else:
        print(f"Building {name} locally")
        built = ctx.run(["docker", "build", "-t", name, "."], cwd=context)
    if not built.ok:
        raise PdvError(f"could not build {name}")
    image.forget_registry(ctx.environ, tag)
    image.name_behind_containers(ctx, tag)
    if tag != ctx.host.devenv_tag:
        print(f"Workspaces start with it when DEVENV_TAG={tag} is set.")
    return 0


COMMAND = Command(
    path=("image", "build"),
    summary="build the devenv image from this checkout",
    description="Build the devenv image from docker/devenv/Dockerfile, as penpotapp/devenv:TAG,\n"
                "for this machine only; --push builds every platform and pushes it.",
    run=run,
    arguments=arguments,
    order=2,
)
