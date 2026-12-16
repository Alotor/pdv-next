"""`pdv ws unlink`: give a linked workspace slot back."""

from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    slot = inst.source_path
    if n == 0 or not slot.is_symlink():
        raise PdvError(f"[{inst.name}] is not a linked workspace"
                       + (f" (it is a copy at {slot})" if n and slot.exists() else ""), 1)
    if ctx.docker.state(inst.container) is not None:
        raise PdvError(f"[{inst.name}] has a container; stop it first: pdv ws stop --ws {n}", 1)
    target = slot.resolve()
    slot.unlink()
    print(f"[{inst.name}] unlinked; {target} is untouched and is ws0 again when pdv runs in it.")
    return 0


COMMAND = Command(
    path=("ws", "unlink"),
    summary="remove a workspace's link to a checkout",
    description="Remove the link `pdv ws link` made, once the workspace is stopped. The linked\n"
                "checkout is not touched; the workspace's volumes stay until `docker volume rm`.",
    run=run,
    arguments=arguments,
    order=9,
)
