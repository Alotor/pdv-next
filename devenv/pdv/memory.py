"""Memory per service: the resident memory of each tmux window's process trees (section 5.5)."""

from . import tmux
from .shell import Shell


def by_window(shell: Shell) -> dict[str, int]:
    """MiB of resident memory per window name, summed over its panes' process trees; empty when unknown."""
    panes = shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "list-panes", "-s", "-t", tmux.SESSION,
                       "-F", "#{window_name}\t#{pane_pid}", capture=True)
    procs = shell.exec("ps", "-e", "-o", "pid=,ppid=,rss=", capture=True)
    if not panes.ok or not procs.ok:
        return {}
    return tree_rss(panes.stdout, procs.stdout)


def tree_rss(panes_text: str, ps_text: str) -> dict[str, int]:
    """Window name → MiB, from `list-panes` lines (name TAB pid) and `ps -o pid,ppid,rss` lines (KiB)."""
    children: dict[int, list[int]] = {}
    rss: dict[int, int] = {}
    for line in ps_text.splitlines():
        parts = line.split()
        if len(parts) != 3 or not all(p.isdigit() for p in parts):
            continue
        pid, ppid, kib = (int(p) for p in parts)
        rss[pid] = kib
        children.setdefault(ppid, []).append(pid)
    out: dict[str, int] = {}
    for line in panes_text.splitlines():
        name, _, pid = line.rpartition("\t")
        if not name or not pid.strip().isdigit():
            continue
        total, todo, seen = 0, [int(pid)], set()
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            total += rss.get(p, 0)
            todo += children.get(p, [])
        out[name] = out.get(name, 0) + total
    return {name: kib // 1024 for name, kib in out.items()}


def container_mb(shell: Shell) -> tuple[int | None, int | None]:
    """The container's memory in use and its limit, in MiB, from its cgroup; None when unknown or unlimited."""
    def read(name: str) -> int | None:
        r = shell.exec("cat", f"/sys/fs/cgroup/{name}", capture=True)
        value = r.stdout.strip() if r.ok else ""
        return int(value) // (1024 * 1024) if value.isdigit() else None
    return read("memory.current"), read("memory.max")
