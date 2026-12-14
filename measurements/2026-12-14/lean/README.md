# Baseline, 2026-12-14: a lean workspace, frontend and backend

Phase 1 asks for a full and a lean start (`plans/new-devenv.md`, section 7).
The full one is in `../README.md`; this is the lean one, measured the same
way: `scripts/devenv-baseline` on cold starts of ws2, with the time until
the editor has a file open.

## Setup

As in `../README.md` (same machine, branch, image, file and editor probe), except:

| | |
|---|---|
| Command | `ref/pdv/pdv run --ws 2 --services frontend,backend --java-opts '' --clean --db penpot`, run from ws2, `ref/pdv` at `e58008e` |
| What it starts | the `frontend watch` window (shadow-cljs `:main` and `:worker`, no `:storybook`) and the `backend` window; no storybook, exporter, MCP or Serena |
| `--java-opts ''` | no heap cap, as in the full start. `ref/pdv` still runs the backend on G1 (`-XX:+UseG1GC`), where the full start runs Shenandoah |
| `--clean` | the cache clears and the full wasm rebuild of `manage.sh`'s start, so the frontend's work matches the full start |
| `--db penpot` | the shared database, where the editor probe's user exists |
| Cold start | the ws2 container removed before each run, then 60 s of rest; the shared infra running throughout |

`run0-warmup` came first and is not counted. Runs 1 and 2 followed it
directly; run 3 was taken an hour and a half later, with the machine idle
between. Nothing else ran during any of them.

## Results

| | run 1 | run 2 | run 3 | mean | Full start (`../README.md`) |
|---|---|---|---|---|---|
| **Editor has the file open** | 136 s | 136 s | 134 s | **135 s** | 184 s |
| Peak memory (`memory.peak`) | 8.1 GiB | 9.5 GiB | 8.7 GiB | **8.8 GiB** | 18.2 GiB |
| Steady, 270–510 s | 7.7 GiB | 9.1 GiB | 8.3 GiB | 8.3 GiB | 14.9 GiB |
| At rest, 600–900 s | 7.7 GiB | 9.1 GiB | 8.3 GiB | **8.3 GiB** | 13.8 GiB |
| CPU, first 180 s (mean) | 4.8 cores | 4.8 cores | 4.7 cores | 4.8 cores | 8.9 cores |
| CPU at rest, 600–900 s | 0.14 cores | 0.13 cores | 0.13 cores | 0.13 cores | 0.21 cores |

The start is 49 s shorter and half as large. Time is repeatable within
3 s; memory is not, and the difference between the runs is the backend
alone (below).

### Memory per service (RSS)

| Service | run 1 | run 2 | run 3 | Full start, steady |
|---|---|---|---|---|
| frontend shadow-cljs JVM (`:main`, `:worker`) | 3.5 GiB | 3.5 GiB | 3.4 GiB | 3.3 GiB (with `:storybook`) |
| frontend tools, steady / peak | 0.56 / 1.0 GiB | 0.56 / 1.0 GiB | 0.56 / 1.0 GiB | 0.77 / 1.3 GiB |
| **backend `app.main` JVM** | **2.2 GiB** | **3.7 GiB** | **3.1 GiB** | 2.3 GiB |
| wasm build (transient) | 1.9 GiB | 1.9 GiB | 1.8 GiB | 2.2 GiB |
| other | 0.49 GiB | 0.49 GiB | 0.49 GiB | 0.97 GiB |

**The backend on G1 keeps heap it does not use.** At the end of each run
(`heap.txt`), it had 1.6 GiB committed for 0.7 GiB used in run 1, and
3.0 GiB committed for 0.4 GiB used in run 2, and 4.1 GiB committed for
1.2 GiB used in run 3. The full start's backend, on
Shenandoah, had 0.4 GiB committed. With no limit and no periodic
collection, G1 grows the heap to wherever the start's peak left it and
keeps it: up to 1.4 GiB more at rest in this measurement. The devenv's
backend stays on Shenandoah (D34, item 1.30 dropped), so this is the cost
of `ref/pdv`'s G1 override, which the backend's heap limit, or
`-XX:G1PeriodicGCInterval`, would remove (section 5.9).

The frontend JVM is 0.2 GiB larger without `:storybook`. It has no limit
either, and its committed heap follows the same peaks.

### Start timeline (mean of the three runs)

| Elapsed | What | Full start |
|---|---|---|
| 2 s | container running | 2 s |
| 10 s | setup done | 5 s |
| 44 s | backend answers RPC | 69 s |
| 59 s | frontend's wasm built (`cargo clean` and a full build) | 88 s |
| 72 s | frontend's shadow-cljs server started | 106 s |
| 118 s | `:main` and `:worker` built (44–45 s each) | 166 s, with `:storybook` (57–63 s each) |
| 135 s | editor has the file open: 6 s to log in, 9 s to open the file | 184 s |

Every step is earlier: with the exporter, storybook and Serena gone, the
backend, the wasm build and the shadow-cljs compile have the cores to
themselves.

## Files

Each `runN/` holds what `scripts/devenv-baseline run` writes: `samples.csv`,
`events.csv`, `summary.md`, `heap.txt`, `ps.txt`, `panes/`, `meta.json`,
`start.log` and `editor.png`. `runN.driver.log` is the baseline script's
own output.
