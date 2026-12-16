#!/usr/bin/env python3
"""Spike 0.5: how fast is a warm start, and does a kept cache give stale output?

Runs a list of starts of ws2, each at a commit, cold (the watches clear their
caches, as on develop) or warm (the clears are skipped). Each start is measured
by devenv-baseline, then the compiled output is hashed and the workspace
stopped. `compare` diffs two starts' output.

    spike.py run [STEP...]      the starts below, or only the named ones
    spike.py compare A B        files that differ between two starts' output
    spike.py same A B           the same, from the copies, with gensym numbers replaced

The warm starts need a hook on this scratch copy: `scripts/spike-clear` in the
frontend and the exporter runs a clear unless PENPOT_DEVENV_SPIKE_KEEP_CACHE is
set, and each package.json calls it in place of `pnpm run clear:*`. The hook is
put back after every checkout. The editor probe logs in with
PENPOT_BASELINE_EMAIL and PENPOT_BASELINE_PASSWORD.
"""
import collections
import hashlib
import re
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PDV = ROOT / "pdv"
BASELINE = ROOT / "scripts" / "devenv-baseline"
# pdv runs from the branch's checkout: it reads defaults.env there, which older trees lack keys of.
SRC = ROOT / "ref" / "penpot"
WS = 2
TREE = Path.home() / ".penpot" / "penpot_workspaces" / f"ws{WS}"
BRANCH = f"ws{WS}/alotor-pdv-changes"
FILE_URL = ("/#/workspace?team-id=80db3a33-3417-8148-8008-ada10a33018c"
            "&file-id=3c01ad54-b82d-80ef-8009-0144b1af9e06")
# Copies of each start's compiled output, without source maps, for `compare`.
COPIES = Path("/tmp/claude-1000/s/975226996975/scratchpad/warm-spike")
DURATION = 360
REST = 30

HEAD = "alotor-pdv-changes"
A, B = "3c4ae62db5", "805b648265"  # develop, Nov 20 and 25: same dependency files

# Name, commit, warm. The cold starts are the reference output for their commit.
STEPS = [
    ("01-cold-head", HEAD, False),
    ("02-warm-head", HEAD, True),
    ("03-warm-head", HEAD, True),
    ("04-cold-head", HEAD, False),
    ("05-cold-b", B, False),
    ("06-warm-pull-head", HEAD, True),
    ("07-cold-a", A, False),
    ("08-warm-switch-b", B, True),
    ("09-warm-switch-a", A, True),
    ("10-warm-switch-b", B, True),
]

# The directories of compiled output a start leaves.
OUTPUT = ["frontend/resources/public/js", "frontend/resources/public/css", "exporter/target"]

CLEAR = """#!/usr/bin/env bash
# Spike 0.5: runs a clear unless PENPOT_DEVENV_SPIKE_KEEP_CACHE is set.
if [ -n "${PENPOT_DEVENV_SPIKE_KEEP_CACHE:-}" ]; then
    echo "spike-clear: kept, skipped $*"
    exit 0
fi
exec pnpm run "$@"
"""


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def git(*args):
    return subprocess.run(["git", "-C", str(TREE), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def hook():
    """Puts the clear hook into the checked-out tree."""
    for module, clears in (("frontend", ["clear:shadow-cache", "clear:wasm"]),
                           ("exporter", ["clear:shadow-cache"])):
        script = TREE / module / "scripts" / "spike-clear"
        script.write_text(CLEAR)
        script.chmod(0o755)
        pkg = TREE / module / "package.json"
        text = pkg.read_text()
        for c in clears:
            assert f"pnpm run {c}" in text, (module, c)
            text = text.replace(f"pnpm run {c}", f"./scripts/spike-clear {c}")
        pkg.write_text(text)


def checkout(ref):
    git("checkout", "-q", "-f", "--detach", ref)
    hook()
    return git("rev-parse", "--short", "HEAD")


def stop():
    subprocess.run([str(PDV), "ws", "stop", "--ws", str(WS)], cwd=SRC, capture_output=True)


def snapshot(name):
    """Hash of every file of compiled output, by path; copies it without maps."""
    shutil.rmtree(COPIES / name, ignore_errors=True)
    for d in OUTPUT:
        shutil.copytree(TREE / d, COPIES / name / d, ignore=shutil.ignore_patterns("*.map"))
    files = {}
    for d in OUTPUT:
        for p in sorted((TREE / d).rglob("*")):
            if p.is_file():
                files[str(p.relative_to(TREE))] = hashlib.sha1(p.read_bytes()).hexdigest()
    return files


def run_step(name, ref, warm):
    out = HERE / name
    if (out / "output.json").exists():
        log(f"{name}: done before, skipped")
        return
    out.mkdir(parents=True, exist_ok=True)
    stop()
    commit = checkout(ref)
    log(f"{name}: {commit}, {'warm' if warm else 'cold'}, rest {REST} s")
    time.sleep(REST)
    env = dict(os.environ)
    env.pop("PENPOT_DEVENV_SPIKE_KEEP_CACHE", None)
    if warm:
        env["PENPOT_DEVENV_SPIKE_KEEP_CACHE"] = "1"
    cmd = [sys.executable, str(BASELINE), "run", "--ws", str(WS), "--out", str(out),
           "--label", name, "--duration", str(DURATION), "--file-url", FILE_URL, "--cwd", str(SRC),
           "--", str(PDV), "ws", "start", "--ws", str(WS)]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    (out / "baseline.log").write_text(r.stdout + r.stderr)
    log(f"{name}: measured (exit {r.returncode})")
    (out / "output.json").write_text(json.dumps({"commit": commit, "warm": warm,
                                                 "files": snapshot(name)}, indent=1) + "\n")
    stop()


def compare(a, b):
    fa = json.loads((HERE / a / "output.json").read_text())["files"]
    fb = json.loads((HERE / b / "output.json").read_text())["files"]
    only_a = sorted(set(fa) - set(fb))
    only_b = sorted(set(fb) - set(fa))
    changed = sorted(k for k in set(fa) & set(fb) if fa[k] != fb[k])
    print(f"{a} vs {b}: {len(fa)} / {len(fb)} files; only in {a}: {len(only_a)}, "
          f"only in {b}: {len(only_b)}, different: {len(changed)}")
    for label, items in (("only in " + a, only_a), ("only in " + b, only_b), ("different", changed)):
        for k in items[:15]:
            print(f"  {label}: {k}")
    return only_a, only_b, changed


# Gensym numbers (G__81734, seq81732, map__52175__$1) follow compile order, not the source.
GENSYM = re.compile(rb"(?<=[A-Za-z_])\d{3,}(?=\b|_)")


# UUIDs a compile generates, and hashes, which for gensym symbols follow their numbers.
UUID = re.compile(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
HASH = re.compile(rb"-?\b\d{5,}\b")
TOKEN = re.compile(rb"[A-Za-z0-9_$]+|[^\sA-Za-z0-9_$]")


def normalised(path):
    """The file's tokens as a multiset, with UUIDs, hashes and gensym numbers replaced:
    the order of fields and arguments also follows gensyms, so it is left out."""
    text = HASH.sub(b"H", UUID.sub(b"U", path.read_bytes()))
    return collections.Counter(TOKEN.findall(GENSYM.sub(b"N", text)))


def same(a, b):
    """Files of compiled output that differ between two copies once gensyms are replaced."""
    ra, rb = COPIES / a, COPIES / b
    fa = {p.relative_to(ra) for p in ra.rglob("*") if p.is_file()}
    fb = {p.relative_to(rb) for p in rb.rglob("*") if p.is_file()}
    changed = sorted(str(k) for k in fa & fb if normalised(ra / k) != normalised(rb / k))
    only_a, only_b = sorted(map(str, fa - fb)), sorted(map(str, fb - fa))
    print(f"{a} vs {b}, gensyms replaced: {len(fa)} / {len(fb)} files; only in {a}: {len(only_a)}, "
          f"only in {b}: {len(only_b)}, different: {len(changed)}")
    for label, items in (("only in " + a, only_a), ("only in " + b, only_b), ("different", changed)):
        for k in items[:15]:
            print(f"  {label}: {k}")
    return only_a, only_b, changed


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "run":
        wanted = set(sys.argv[2:])
        try:
            for name, ref, warm in STEPS:
                if not wanted or name in wanted:
                    run_step(name, ref, warm)
        finally:
            stop()
            git("checkout", "-q", "-f", BRANCH)
            for module in ("frontend", "exporter"):
                (TREE / module / "scripts" / "spike-clear").unlink(missing_ok=True)
            log(f"ws{WS} back on {BRANCH}")
    elif len(sys.argv) == 4 and sys.argv[1] == "same":
        same(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == "compare":
        compare(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
