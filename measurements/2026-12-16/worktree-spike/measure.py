#!/usr/bin/env python3
"""Run a shell command; print its wall time and the peak RSS of its process tree.

Usage: measure.py LABEL CMD  (appends a line to results.tsv next to this file)
"""
import os
import subprocess
import sys
import time
from pathlib import Path


def tree_rss_kib(root):
    children = {}
    rss = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            stat = Path(f"/proc/{d}/stat").read_text()
            status = Path(f"/proc/{d}/status").read_text()
        except OSError:
            continue
        ppid = int(stat.rsplit(")", 1)[1].split()[1])
        children.setdefault(ppid, []).append(int(d))
        for line in status.splitlines():
            if line.startswith("VmRSS:"):
                rss[int(d)] = int(line.split()[1])
    total, stack = 0, [root]
    while stack:
        p = stack.pop()
        total += rss.get(p, 0)
        stack.extend(children.get(p, []))
    return total


if __name__ == "__main__":
    label, cmd = sys.argv[1], sys.argv[2]
    start = time.monotonic()
    proc = subprocess.Popen(["bash", "-c", cmd])
    peak = 0
    while proc.poll() is None:
        peak = max(peak, tree_rss_kib(proc.pid))
        time.sleep(0.5)
    elapsed = time.monotonic() - start
    line = f"{label}\t{elapsed:.1f} s\tpeak {peak / 1048576:.2f} GiB\texit {proc.returncode}"
    print(line)
    with open(Path(__file__).with_name("results.tsv"), "a") as f:
        f.write(line + "\n")
    sys.exit(proc.returncode)
