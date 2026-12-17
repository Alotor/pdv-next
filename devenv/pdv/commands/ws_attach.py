"""`pdv ws attach`: attach to a running workspace's tmux session."""

from .. import tmux
from ..command import Command, PdvError, add_ws
from ..shell import DockerShell

SESSION_WAIT = 30


def arguments(parser):
    add_ws(parser)


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    docker = ctx.docker
    shell = DockerShell(docker, inst.container)
    flag = "" if n == 0 else f" --ws {n}"
    if docker.state(inst.container) != "running":
        raise PdvError(f"[{inst.name}] is not running; start it with `pdv ws start{flag}`")
    if not tmux.has_session(shell):
        print(f"[{inst.name}] waiting for the tmux session...")
        if not tmux.wait_session(shell, SESSION_WAIT):
            raise PdvError(f"[{inst.name}] has no tmux session; it may have been closed. "
                           f"`pdv ws stop{flag}` and `pdv ws start{flag}` open a new one")
    return tmux.attach(shell)


COMMAND = Command(
    path=("ws", "attach"),
    summary="attach to a workspace's tmux session",
    description="Attach to a running workspace's tmux session, waiting a little for one that is starting.",
    run=run,
    arguments=arguments,
    order=3,
)
