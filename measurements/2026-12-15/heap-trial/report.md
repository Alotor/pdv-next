# Heap trial

Means over each set's runs. RSS in MiB: peak / mean over 600–900 s. D37: editor by 212 s, backend by 79 s, builds by 191 s, each limit saving at least 0.5 GiB, no memory errors.

| Set | Runs | Editor | Backend | Builds | Frontend RSS | Exporter RSS | Backend RSS | MaxHeapSize (MiB) | Export | Import | Tests | Memory errors |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| control | 3 | 180 s | 63 s | 163 s | 3969 / 3934 | 2879 / 2857 | 3290 / 1374 | 7950, 7952 | ok 6 s | ok 74 s | ok 613 s | 0 |
| 768m | 3 | 189 s | 65 s | 172 s | 1414 / 1354 | 1174 / 1174 | 1437 / 1156 | 768 | ok 6 s | failed 125 s | ok 594 s | 2 |
| low | 3 | 179 s | 63 s | 161 s | 2654 / 2654 | 1281 / 1281 | 1679 / 1211 | 1024, 1536, 2048 | ok 6 s | failed 91 s | ok 666 s | 2 |
| high | 3 | 180 s | 64 s | 163 s | 2948 / 2947 | 1350 / 1350 | 2151 / 1121 | 1536, 2048, 3072 | ok 6 s | failed 84 s | ok 669 s | 2 |
