"""`pdv wt new`: a worktree of the workspace's checkout, ready to build in seconds."""

from .. import worktrees
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("name", metavar="NAME", help="the worktree's folder in <checkout>/.worktrees/")
    parser.add_argument("ref", nargs="?", metavar="REF",
                        help="what to check out; default: a new branch NAME from the checkout's HEAD")
    parser.add_argument("-b", "--branch", metavar="BRANCH", help="create BRANCH, from REF or HEAD, for it")
    parser.add_argument("--pr", metavar="N", type=int, help="check out pull request N as a new branch pr/N")
    parser.add_argument("--remote", default="origin", help="the remote --pr fetches from (default: origin)")


def run(ctx, args):
    if args.pr is not None and (args.ref or args.branch):
        raise PdvError("--pr picks what to check out; it cannot go with REF or --branch", 2)
    lay = worktrees.layout(ctx, args.ws)
    path = worktrees.check_name(lay, args.name)
    worktrees.check_git(ctx, lay)
    ref, branch = args.ref, args.branch
    if args.pr is not None:
        branch, ref = f"pr/{args.pr}", "FETCH_HEAD"
        if worktrees.git(ctx, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", cwd=lay.checkout).ok:
            raise PdvError(f"the branch {branch} exists; check it out with: pdv wt new{lay.flag} {args.name} {branch}")
        print(f"Fetching pull request {args.pr} from {args.remote}...")
        if not ctx.run(["git", "-C", str(lay.checkout), "fetch", args.remote, f"pull/{args.pr}/head"]).ok:
            raise PdvError(f"could not fetch pull request {args.pr} from {args.remote}")
    if worktrees.ensure_ignored(ctx, lay):
        print(f"  git ignores {worktrees.FOLDER}/ through .git/info/exclude; this branch's .gitignore lacks it")
    if not ctx.run(worktrees.add_argv(lay, path, ref, branch)).ok:
        raise PdvError("git worktree add failed; see above")
    # Agents in the container make worktrees with plain git; this makes theirs relative too.
    worktrees.git(ctx, "config", "worktree.useRelativePaths", "true", cwd=lay.checkout)
    for note in worktrees.prepare(ctx, lay, path):
        print(f"  {note}")
    print(f"[wt] {args.name} at {path}\n"
          f"  in ws{lay.n}'s container: {lay.container_path(path)}")
    return 0


COMMAND = Command(
    path=("wt", "new"),
    summary="make a worktree of the checkout, for a review, a fix or an agent's task",
    description="Make a git worktree of the workspace's checkout at <checkout>/.worktrees/NAME,\n"
                "with relative paths, so git reads it from the host and from the container.\n"
                "Needs git 2.48 or later on both sides. It installs from the checkout's pnpm\n"
                "store, and gets its frontend compile cache, config.js and, when render-wasm/\n"
                "is the same, the renderer's output. It shares the workspace's backend and\n"
                "database: a branch that changes those needs a workspace of its own.",
    run=run,
    arguments=arguments,
    order=1,
)
