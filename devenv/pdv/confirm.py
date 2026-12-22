"""What a start costs, and the developer's yes before a start they did not ask for by number
(section 5.8, D30).

Every start compares its estimate with the memory available and says so in
one line when it does not fit, then starts anyway. A start that takes a new
slot, or that `pdv agent` makes for a workspace that is down, first asks in
the developer's terminal; with no terminal it starts nothing, and `--yes`
answers for a script.
"""

import sys
from pathlib import Path

from . import profiles, services
from .command import PdvError

MEMINFO = Path("/proc/meminfo")
# Services an agent start adds to a profile's list without changing its size much.
_LIGHT = {"mcp", "serena"}


def gib(mb: int) -> str:
    return f"{mb / 1024:.1f} GiB"


def _token(word: str) -> str:
    """A service as a list names it, its default mode left out: `frontend:watch` is `frontend`."""
    name, _, mode = word.partition(":")
    return name if not mode or services.MODES.get(name, (None,))[0] == mode else word


def estimate_mb(names: list[str] | None, profile_name: str | None, dev=None) -> int | None:
    """The start's estimated memory at rest: its profile's, or that of the shipped profile its list is.

    `names` carry their modes, as `--services` takes them: `frontend:static`.
    """
    if profile_name:
        mb = profiles.get(profile_name, dev).memory_mb
        return mb or None
    if names is None:
        return profiles.SHIPPED["full"].memory_mb
    wanted = {_token(n) for n in names}
    for exact in (True, False):
        for p in profiles.SHIPPED.values():
            have = {_token(n) for n in p.services}
            if have == wanted if exact else have - _LIGHT == wanted - _LIGHT:
                return p.memory_mb
    return None


def available_mb() -> int | None:
    """The host's MemAvailable, in MiB; what running workspaces use is already out of it."""
    try:
        for line in MEMINFO.read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def smaller_profile(than_mb: int) -> profiles.Profile | None:
    smaller = [p for p in profiles.SHIPPED.values() if p.memory_mb < than_mb]
    return min(smaller, key=lambda p: p.memory_mb) if smaller else None


def memory_note(name: str, estimate: int | None) -> str | None:
    """One line when the start's estimate is more than the memory available; the start goes on."""
    free = available_mb()
    if not estimate or free is None or estimate <= free:
        return None
    line = f"[{name}] note: this start needs about {gib(estimate)} and {gib(free)} is available"
    smaller = smaller_profile(estimate)
    if smaller:
        line += f"; the {smaller.name} profile needs about {gib(smaller.memory_mb)}"
    return line + "."


def summary(name: str, what: str, names: list[str] | None, profile_name: str | None,
            estimate: int | None) -> str:
    """`Start ws3 for claude: profile agent (frontend, backend, mcp), about 6.5 GiB.` and the free memory."""
    listed = "the image's services" if names is None else (", ".join(names) or "no service")
    head = f"Start {name}{what}: " + (f"profile {profile_name} ({listed})" if profile_name else listed)
    head += f", about {gib(estimate)}." if estimate else ", its size not estimated."
    free = available_mb()
    return head + (f"\nFree memory: {gib(free)}." if free is not None else "")


def terminal(stdin, stdout) -> bool:
    return stdin.isatty() and stdout.isatty()


def ask(question: str, yes: bool, stdin=None, stdout=None, nothing: str = "nothing was started") -> None:
    """Return when the developer, or --yes, said yes; otherwise stop, saying `nothing` happened."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    print(question, file=stdout)
    if yes:
        return
    if not terminal(stdin, stdout):
        raise PdvError(f"no terminal to confirm on, so {nothing}; --yes answers for a script", 1)
    print("Continue? [y/N] ", end="", file=stdout, flush=True)
    answer = stdin.readline().strip().lower()
    if answer not in ("y", "yes"):
        raise PdvError(nothing, 1)
