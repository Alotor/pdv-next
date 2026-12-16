#!/usr/bin/env python3
"""Spike 0.32 (b): a watcher started on demand in one checkout's frontend.

Run from the checkout's frontend/. Times: watcher start to both builds
ready; a ClojureScript change to its recompile; an SCSS change to main.css.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from measure import tree_rss_kib  # noqa: E402

tag = sys.argv[1]
results = Path(__file__).with_name("results.tsv")


def note(line):
    print(line, flush=True)
    with open(results, "a") as f:
        f.write(line + "\n")


def wait_for(pred, timeout, procs):
    start = time.monotonic()
    peak = 0
    while time.monotonic() - start < timeout:
        peak = max(peak, sum(tree_rss_kib(p.pid) for p in procs))
        if pred():
            return time.monotonic() - start, peak
        time.sleep(0.25)
    raise SystemExit(f"timeout after {timeout} s")


log = Path("/tmp/watch-spike.log")
alog = Path("/tmp/watch-spike-assets.log")
t0 = time.monotonic()
shadow = subprocess.Popen(["clojure", "-M:dev:shadow-cljs", "watch", "main", "worker"],
                          stdout=log.open("w"), stderr=subprocess.STDOUT, start_new_session=True)
assets = subprocess.Popen(["node", "./scripts/watch.js"], stdout=alog.open("w"),
                          stderr=subprocess.STDOUT, start_new_session=True)
procs = [shadow, assets]


def completed(build):
    return len(re.findall(rf"\[:{build}\] Build completed", log.read_text()))


secs, peak = wait_for(lambda: completed("main") >= 1 and completed("worker") >= 1, 600, procs)
note(f"{tag} (b) watcher start to ready\t{secs:.1f} s\tpeak {peak / 1048576:.2f} GiB")
time.sleep(5)
note(f"{tag} (b) watcher at rest\t-\trss {sum(tree_rss_kib(p.pid) for p in procs) / 1048576:.2f} GiB")

cljs = Path("src/app/main/ui/dashboard/grid.cljs")
before = completed("main")
with cljs.open("a") as f:
    f.write('\n(def spike-marker-b "SPIKE-B1")\n')
secs, peak = wait_for(lambda: completed("main") > before, 120, procs)
note(f"{tag} (b) cljs change to :main rebuilt\t{secs:.1f} s\tpeak {peak / 1048576:.2f} GiB")
time.sleep(3)

scss = Path("src/app/main/ui/dashboard/grid.scss")
css = Path("resources/public/css/main.css")
with scss.open("a") as f:
    f.write("\n.spike-marker-b1 {\n  color: blue;\n}\n")
secs, peak = wait_for(lambda: "spike-marker-b1" in css.read_text(), 120, procs)
note(f"{tag} (b) scss change to main.css\t{secs:.1f} s\tpeak {peak / 1048576:.2f} GiB")
before = completed("main")
try:
    secs, _ = wait_for(lambda: completed("main") > before, 30, procs)
    note(f"{tag} (b) scss change, :main rebuilt after\t{secs:.1f} s after main.css")
except SystemExit:
    note(f"{tag} (b) scss change, :main rebuilt after\tnot within 30 s")
finally:
    for p in procs:
        os.killpg(p.pid, 15)
note(f"{tag} (b) total session\t{time.monotonic() - t0:.1f} s")
