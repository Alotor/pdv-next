# Collector spike (spike 0.3), 2026-12-16

Do the shadow-cljs JVMs give memory back? One cold start of ws2 per
collector setup, with pdv's heap limits (frontend and exporter
`-Xmx1152m`, the backend unlimited on Shenandoah), sampled for 900 s by
`scripts/devenv-heap-trial run --runs 1 --no-tests`. `report.md` is the
driver's table.

## Setup

- ws2 on `alotor-pdv-changes` at 19cce46e10, with an uncommitted hook in
  both watch scripts that appends `PENPOT_DEVENV_SPIKE_SHADOW_OPTS` to the
  shadow-cljs JVM's `JAVA_OPTS`. The flags reach the two shadow-cljs JVMs
  only: in `JAVA_OPTS` they would also reach the backend, where a second
  collector stops the JVM. `jcmd VM.flags` confirmed them.
- The heap figures are `jcmd GC.heap_info` at the end of each run, about
  12 minutes after the frontend's builds finished.

| Set | Options for the shadow-cljs JVMs |
|---|---|
| g1 | none: G1, as today |
| g1-periodic | `-XX:G1PeriodicGCInterval=60000` |
| zgc | `-XX:+UseZGC -XX:ZUncommitDelay=60` |
| shenandoah | `-XX:+UseShenandoahGC -XX:+UnlockExperimentalVMOptions -XX:ShenandoahUncommitDelay=60000 -XX:ShenandoahGuaranteedGCInterval=60000` |

## Results

| Set | Frontend heap committed / used | Exporter heap committed / used | Frontend RSS at rest | Exporter RSS at rest | Exporter built | Frontend builds done |
|---|---|---|---|---|---|---|
| g1 | 1140 / 889 MiB | 799 / 342 MiB (2.3×) | 1779 MiB | 1325 MiB | 60 s | 171 s |
| g1-periodic | 1124 / 1025 MiB | 808 / 170 MiB (4.7×) | 1748 MiB | 1322 MiB | 67 s | 181 s |
| zgc | 1064 / 966 MiB | 244 / 228 MiB (1.1×) | 1880 MiB | 882 MiB | 73 s | 207 s |
| shenandoah | 982 / 961 MiB | 155 / 153 MiB (1.0×) | 1617 MiB | 634 MiB | 69 s | 213 s |

RSS is the mean over 600–900 s. No run had a memory error.

## Reading

- **G1's periodic collection does not give memory back** here: it
  collects the exporter's heap down to 170 MiB but keeps 808 MiB
  committed.
- **ZGC and Shenandoah do**: about 12 minutes after the compile both
  shadow-cljs JVMs hold at most 1.1 times the heap they use, B2's target.
- **The exporter gains the most**: its JVM is idle once compiled, and its
  RSS falls from 1325 MiB to 882 (ZGC) or 634 MiB (Shenandoah). The
  frontend keeps most of its capped heap in use, so it gains little:
  Shenandoah saves 162 MiB, ZGC none.
- **Both slow the cold compile**: the frontend's builds finish 36 s (ZGC)
  and 42 s (Shenandoah) after G1's, 21% and 25%, past D37's 191 s. The
  exporter's own build is 9–13 s slower, which delays nothing else.
- One run per set: the spread of 0.1 was 5% in time, so the build delays
  are outside it, and the memory figures are 1–2%.

The heap limit already takes most of what was at stake: unlimited, the
frontend held 3934 MiB and the exporter 2857 MiB at rest (spike 0.2).
