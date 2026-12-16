# Heap trial (spike 0.2), 2026-12-15

The trial of `new-devenv.md` section 9, spike 0.2: cold starts of ws2
under four sets of heap limits, judged by the thresholds of D37.
`report.md` is the driver's table; this file reads it.

## Setup

- Reference machine, rootful Docker; the Jarvis containers were running.
- ws2 on `alotor-pdv-changes` at 2bd9f4a168 (the heap variables), with
  one uncommitted fix in `frontend/src/app/render.cljs`: `embed` and
  `skip-children` as `::sm/boolean` instead of `:boolean`. Without it,
  every bitmap export on develop since #11396 (712f0a7804) times out:
  the exporter sends `embed=true`, which the render page's schema
  rejects. The fix changes no memory figure.
- `scripts/devenv-heap-trial run --ws 2 --sets sets.json`, three cold
  starts per set of `pdv ws start --ws 2 --agentic`, each sampled for
  900 s after a 60 s rest. After each set's first start, the load:
  - an export of 10 boards to PNG at scale 2, from the baseline file
    (`3c01ad54-b82d-80ef-8009-0144b1af9e06`);
  - an import of `Design System CYGNUS.penpot` (214 MB, 69 pages), then
    its deletion;
  - `scripts/ci --test --isolated frontend common backend` in the container;
  - a search of every pane and log for memory errors.
- Run from a tmux session outside Claude Code: under it, the control
  set's test run took the host to 2 GiB available and the job was
  killed. Two aborted attempts are kept in `aborted/`.

| Set | Backend | Frontend | Exporter |
|---|---|---|---|
| control | none | none | none |
| 768m | 768m | 768m | 768m |
| low | 1g | 2g | 1536m |
| high | 1536m | 3g | 2g |

## Results

Means over three runs. Without a limit each JVM's maximum heap is
7950 MiB, a quarter of the host.

**Times** (D37: editor by 212 s, backend by 79 s, builds by 191 s). Every
set passes; the slowest, 768m, is 9 s behind control on the builds and
the editor.

| Set | Editor | Backend | Builds |
|---|---|---|---|
| control | 180 s | 63 s | 163 s |
| 768m | 189 s | 65 s | 172 s |
| low | 179 s | 63 s | 161 s |
| high | 180 s | 64 s | 163 s |

**Memory saved at rest** (mean RSS over 600–900 s, against control; D37:
at least 512 MiB per limited JVM).

| JVM | Control | 768m | low | high |
|---|---|---|---|---|
| Frontend shadow-cljs | 3934 MiB | 1354 (−2580) | 2654 (−1280) | 2947 (−987) |
| Exporter shadow-cljs | 2857 MiB | 1174 (−1683) | 1281 (−1576) | 1350 (−1507) |
| Backend | 1374 MiB | 1156 (−218) | 1211 (−163) | 1121 (−253) |

The backend's peak falls further (3290 MiB in control; 1437, 1679 and
2151 under the limits), but at rest it holds little more than its
limited size.

**The load.** The export (6 s) and the tests (10–11 min) pass in every
set. The import passes only in control (74 s). Under every limit the
backend runs out of heap (`OutOfMemoryError: Java heap space`):

| Set | Backend limit | Import |
|---|---|---|
| 768m | 768m | fails after 125 s, at page 58 of 69 |
| low | 1g | fails after 91 s, all pages read |
| high | 1536m | fails after 84 s, all pages read |

These are the only memory errors: two lines of the backend pane per
limited set. The frontend and exporter JVMs have none at any limit.

## Reading

- **Frontend: 768m passes** every threshold, the lowest limit tried.
  Default 1.5 × 768m = **1152m**.
- **Exporter: 768m passes** every threshold. Default **1152m**.
- **Backend: no limit passes.** It fails the import at 1536m and below,
  and at rest no limit saves 512 MiB. A limit that lets this import
  through would be 2g or more, with a default of 3g or more, above what
  the backend holds unlimited. By D37 the backend gets no default;
  `PENPOT_DEVENV_BACKEND_HEAP` stays for anyone who sets one.

768m was the lowest limit tried, so the frontend's and exporter's true
minimum may be lower; the trial does not say how much.
