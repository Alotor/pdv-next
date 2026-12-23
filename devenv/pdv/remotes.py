"""A git remote in the main checkout for each copy pdv makes (D80).

The remote `wsN` names the copy's host path and fetches its `wsN/<branch>`
branches to `wsN/<branch>`, so `git fetch ws1` brings ws1's commits back.
`remote.wsN.pdv = true` marks the remotes pdv added: a remote of that name
without it is the developer's and is left alone. A linked slot is the
developer's own clone and gets nothing.
"""

import sys
from pathlib import Path

from .instance import Instance
from .runner import Runner

MARK = "pdv"


def fetch_spec(name: str) -> str:
    return f"+refs/heads/{name}/*:refs/remotes/{name}/*"


def _get(run: Runner, repo: Path, key: str) -> str | None:
    r = run(["git", "-C", str(repo), "config", "--get", key], capture=True)
    return r.stdout.strip() if r.ok else None


def marked(run: Runner, repo: Path) -> list[str]:
    """The names of the remotes pdv added to `repo`."""
    r = run(["git", "-C", str(repo), "config", "--get-regexp", r"^remote\..*\.pdv$"], capture=True)
    if not r.ok:
        return []
    names = []
    for line in r.stdout.splitlines():
        key, _, value = line.partition(" ")
        if value.strip() == "true":
            names.append(key[len("remote."):-len(f".{MARK}")])
    return names


def is_copy(path: Path) -> bool:
    """A copy pdv made: a folder of its own with a `.git` folder, not a link to another checkout."""
    return path.is_dir() and not path.is_symlink() and (path / ".git").is_dir()


def register(run: Runner, checkout: Path, inst: Instance) -> None:
    """Adds or updates the remote for `inst`'s copy in `checkout`, saying so the first time."""
    name, path = inst.name, str(inst.source_path)
    url = _get(run, checkout, f"remote.{name}.url")
    if url is not None and _get(run, checkout, f"remote.{name}.{MARK}") != "true":
        if url != path:
            print(f"[{name}] note: {checkout} has a remote {name} of its own ({url}); pdv leaves it, "
                  f"so `git fetch {name}` does not fetch this copy.")
        return
    git = ["git", "-C", str(checkout)]
    if url is None:
        run([*git, "remote", "add", name, path], capture=True)
        print(f"[{name}] added the git remote {name} to {checkout}: `git fetch {name}` there brings "
              f"this copy's {name}/<branch> branches.")
    elif url != path:
        run([*git, "remote", "set-url", name, path], capture=True)
    run([*git, "config", "--replace-all", f"remote.{name}.fetch", fetch_spec(name)], capture=True)
    run([*git, "config", f"remote.{name}.{MARK}", "true"], capture=True)


def prune(run: Runner, checkout: Path) -> None:
    """Drops pdv's remotes whose folder no longer holds a repository.

    Only the config goes: the branches already fetched stay under
    `refs/remotes/wsN/`, which may be the last record of that work.
    """
    for name in marked(run, checkout):
        url = _get(run, checkout, f"remote.{name}.url")
        if url and Path(url).is_dir() and (Path(url) / ".git").exists():
            continue
        run(["git", "-C", str(checkout), "config", "--remove-section", f"remote.{name}"], capture=True)
        print(f"[{name}] removed the git remote {name} from {checkout}: {url} holds no repository any more; "
              f"its fetched branches stay under refs/remotes/{name}/.", file=sys.stderr)


def drop_copied(run: Runner, copy: Path) -> None:
    """Removes from a fresh copy the remotes pdv added to the checkout it was copied from."""
    for name in marked(run, copy):
        run(["git", "-C", str(copy), "config", "--remove-section", f"remote.{name}"], capture=True)


def applies(ctx) -> bool:
    """Remotes are the host's: pdv run from the main checkout, not from a copy or in a container."""
    return ctx.checkout is not None and ctx.copy is None and not ctx.in_container


def follow(ctx, inst: Instance) -> None:
    """At a start: register this copy's remote, then prune the dead ones."""
    if not applies(ctx):
        return
    if inst.n > 0 and is_copy(inst.source_path):
        register(ctx.run, ctx.checkout, inst)
    prune(ctx.run, ctx.checkout)
