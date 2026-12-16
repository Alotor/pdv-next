# B2 confirmation, 2026-12-16

One cold start of ws2 with pdv's defaults after B2 (D44): frontend and
exporter `-Xmx1152m`, the exporter's shadow-cljs JVM on Shenandoah through
`PENPOT_DEVENV_EXPORTER_JVM_OPTS`, the frontend's on G1. ws2 on
`alotor-pdv-changes` at 800f9e9d8b, with no local change.
`scripts/devenv-heap-trial run --runs 1 --no-tests`; `report.md` is the
driver's table.

| JVM | Collector | Heap committed / used at the end | RSS at rest (600–900 s) |
|---|---|---|---|
| Exporter shadow-cljs | Shenandoah | 157 / 153 MiB (1.03×) | 642 MiB |
| Frontend shadow-cljs | G1 | 1123 / 740 MiB | 1763 MiB |
| Backend | Shenandoah, unlimited | — | 1330 MiB |

B2's acceptance holds: the exporter's committed heap is within 1.5 times
its used heap. The frontend's builds were done at 189 s, within D37's
191 s; the run was slower throughout than spike 0.3's G1 run (backend
ready at 77 s against 60 s), and the frontend's collector is the same in
both. No memory error.
