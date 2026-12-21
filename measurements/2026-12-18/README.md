# 2026-12-18: phase 3's memory rows, on a machine that is not the reference

Taken while finishing phase 3 (D66), on ws5, with no `config.toml`
(`XDG_CONFIG_HOME` pointed at an empty folder), so pdv's defaults applied.

| Machine | 16 cores, 62 GiB RAM, rootful Docker. Not the reference machine of section 3 (12 cores, 31 GiB): a JVM with no `-Xmx` takes a quarter of the host's memory as its ceiling, so the numbers with no backend limit are not comparable. |
|---|---|

Memory at rest, read from `pdv svc status` (cgroup `memory.current`, and
each window's resident memory) five to six minutes after the services
were ready:

| Start | Container | Largest service | Phase 3 target |
|---|---|---|---|
| `--services frontend:static,backend`, backend unlimited (D41; MaxHeapSize 16 GiB here) | 3.3 GiB | backend 3.2 GiB | at most 2.5 GiB: missed here |
| the same, `-e PENPOT_DEVENV_BACKEND_HEAP=1g` | 1.3 GiB | backend 1.2 GiB | met |
| the same, `-e PENPOT_DEVENV_BACKEND_HEAP=2g` | 2.2 GiB | — | met |
| `--services frontend,backend:remote --backend-uri https://hourly.penpot.dev` | 2.7 GiB | frontend 2.5 GiB | at most 6 GiB: met |

The 2g row's container figure is the one D67 quotes; its per-service
figure was not kept.

With the backend's 2g default (D67) and `[container] memory = "31g"`,
the reference machine's RAM, so that the JVMs' ergonomics see what they
would see there (cgroup `memory.max` 31 GiB; backend MaxHeapSize 2 GiB):

| Start | Container | Largest service | Phase 3 target |
|---|---|---|---|
| `--services frontend:static,backend` | 1.9 GiB | backend 1.8 GiB | at most 2.5 GiB: met |
| `--services frontend,backend:remote` | 2.7 GiB | frontend 2.5 GiB | at most 6 GiB: met |

The API answered through the workspace's nginx from hourly
(`get-profile`, 200); no login was tried. Both of phase 3's memory rows are met.
