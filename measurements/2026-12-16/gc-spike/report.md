# Heap trial

Means over each set's runs. RSS in MiB: peak / mean over 600–900 s. D37: editor by 212 s, backend by 79 s, builds by 191 s, each limit saving at least 0.5 GiB, no memory errors.

| Set | Runs | Editor | Backend | Builds | Frontend RSS | Exporter RSS | Backend RSS | MaxHeapSize (MiB) | Export | Import | Tests | Memory errors |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| g1 | 1 | — | 60 s | 171 s | 1787 / 1779 | 1325 / 1325 | 3268 / 1314 | 1152, 7950 | skipped | skipped | skipped | 0 |
| g1-periodic | 1 | — | 70 s | 181 s | 1778 / 1748 | 1340 / 1322 | 3288 / 1412 | 1152, 7950 | skipped | skipped | skipped | 0 |
| zgc | 1 | — | 71 s | 207 s | 1894 / 1880 | 1642 / 882 | 3289 / 1379 | 1152, 7950 | skipped | skipped | skipped | 0 |
| shenandoah | 1 | — | 67 s | 213 s | 1790 / 1617 | 1656 / 634 | 3275 / 1320 | 1152, 7950 | skipped | skipped | skipped | 0 |
