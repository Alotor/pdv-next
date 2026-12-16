"""`pdv wt rm`: remove a worktree; its branch stays."""

from pathlib import Path

from .. import worktrees
from ..command import Command, PdvError


def arguments(parser):
    parser.add_argument("name", metavar="NAME", help="the worktree, as pdv wt list names it")
    parser.add_argument("--force", action="store_true", help="remove it with its uncommitted changes")


def run(ctx, args):
    lay = worktrees.layout(ctx)
    path = lay.path(args.name)
    row = next((r for r in worktrees.rows(ctx, lay, with_sizes=False) if Path(r.path) == path), None)
    if row is None:
        raise PdvError(f"no worktree {args.name} in {lay.folder}; see pdv wt list")
    if row.served:
        raise PdvError(f"ws0's nginx serves {args.name}; serve another checkout first "
                       f"(select-worktree {worktrees.CHECKOUT_NAME}, inside ws0)")
    if row.changes and not args.force:
        raise PdvError(f"{args.name} has uncommitted changes; commit them, or remove it anyway with --force")
    argv = ["git", "-C", str(lay.checkout), "worktree", "remove"] + (["--force"] if args.force else [])
    if not ctx.run(argv + [str(path)]).ok:
        raise PdvError("git worktree remove failed; see above")
    kept = f"; its branch {row.branch} stays (git branch -d {row.branch} deletes it)" if row.branch else ""
    print(f"[wt] removed {args.name}{kept}.")
    return 0


COMMAND = Command(
    path=("wt", "rm"),
    summary="remove a worktree, keeping its branch",
    description="Remove a worktree and its folder, git-ignored files included, as git worktree\n"
                "remove does. Refused when it has uncommitted changes, unless --force, and while\n"
                "ws0's nginx serves it. Its branch stays.",
    run=run,
    arguments=arguments,
    order=3,
)
