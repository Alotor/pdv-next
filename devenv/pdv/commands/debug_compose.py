"""`pdv debug compose`: the compose calls a start would make, printed."""

from ..command import Command, add_ws


def arguments(parser):
    add_ws(parser)


def run(ctx, args):
    n = ctx.ws(args.ws)
    print(f"# checkout: {ctx.checkout} (found by {ctx.found_by})")
    print(f"# code: {ctx.code_dir}")
    print("# infra")
    print(ctx.compose_infra("up", "-d", "--wait", "--wait-timeout", "60", "--remove-orphans").shell())
    print(f"# ws{n}")
    print(ctx.compose_instance(n, "up", "-d", "main").shell())
    return 0


COMMAND = Command(
    path=("debug", "compose"),
    summary="print the docker compose calls that start a workspace",
    run=run,
    arguments=arguments,
    hidden=True,
)
