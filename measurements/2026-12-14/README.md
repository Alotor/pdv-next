# Baseline, 2026-12-14: a full workspace on `develop`

Spike 0.1 (section 9 of `plans/new-devenv.md`): three cold starts of a full
workspace, without stray checkouts, sampled with `scripts/devenv-baseline`
(item 1.1), and the time until the editor has a file open.

The lean start, frontend and backend only, is in [`lean/`](lean/README.md).
Spike 0.12, the same checks on a rootless daemon, is in [`rootless/`](rootless/README.md).

## Setup

| | |
|---|---|
| Machine | The reference machine of section 3: 12 cores, 31 GiB RAM, 30 GiB swap, disk 91% full, rootful Docker, kernel 7.3.7 |
| Branch | ws2 on `develop` at `2b9ec9ec35` (2026-12-13) |
| Image | `penpotapp/devenv:latest`, `cfc9ca2f6b90`, built 2026-12-06 |
| Command | `./manage.sh run-devenv --ws 2 --agentic`, run from ws2: every service, MCP and Serena |
| Cold start | the ws2 container removed (`stop-devenv --ws 2`) before each run, volumes kept; 60 s of rest before each start; the shared infra running throughout |
| Sampling | every 10 s for 900 s: the container's cgroup (`memory.current`, `memory.peak`, `anon`, `file`, CPU), RSS per service group, host memory and swap |
| Editor | headless Chromium on the host logs in as `profile1` and opens one fixed file (34 boards, render-wasm); ready when the wasm canvas and a layer row are on the page |
| Load | No agents, no other workspace. `penpot-error-analysis` stopped. jarvis (about 160 MiB, idle) and buildkit left running. During run 3, a desktop Chromium was open on the host (load average 0.5 before the start). |

`run0-warmup` came first. It installed what the pull had changed and started
the infra, and is not counted. Run 3 was taken an hour after run 2, after a
pause for a video call.

## Results

| | run 1 | run 2 | run 3 | mean | spread |
|---|---|---|---|---|---|
| **Editor has the file open** | 183 s | 189 s | 180 s | **184 s** | 9 s |
| Peak memory (`memory.peak`) | 18.3 GiB | 18.2 GiB | 18.1 GiB | **18.2 GiB** | 1% |
| Steady, 270–510 s | 14.7 GiB | 14.9 GiB | 15.0 GiB | **14.9 GiB** | 2% |
| At rest, 600–900 s | 13.6 GiB | 13.8 GiB | 13.9 GiB | **13.8 GiB** | 2% |
| of which anonymous, at rest | 12.2 GiB | 12.2 GiB | 12.8 GiB | 12.4 GiB | |
| CPU, first 180 s (mean) | 8.9 cores | 9.0 cores | 8.7 cores | 8.9 cores | |
| CPU at rest, 600–900 s | 0.21 cores | 0.22 cores | 0.20 cores | 0.21 cores | |

**The measurements are repeatable.** Time to the editor varies by 5%,
memory by 1–2%.

### Memory per service (mean of the three runs, RSS)

| Service | Steady | Peak | Section 3.1, steady / peak |
|---|---|---|---|
| frontend shadow-cljs JVM (main, worker, storybook) | 3.3 GiB | 3.3 GiB | 4.1 / 4.4 GiB |
| frontend tools (esbuild, `build-libs.js`, `watch.js`) | 0.77 GiB | 1.3 GiB | 0.75 / 1.3 GiB |
| exporter shadow-cljs JVM | 2.3 GiB (2.0–2.5 across runs) | 2.3 GiB | 2.2 / 2.5 GiB |
| exporter `node target/app.js` | 1.07 GiB | 1.24 GiB | 1.0 / 1.25 GiB |
| backend `app.main` JVM | 2.3 GiB | 3.1 GiB | 0.85–1.3 / 3.2 GiB |
| storybook (Vite, `watch-storybook.js`) | 0.88 GiB | 1.45 GiB | 0.9 / 1.3 GiB |
| mcp | 0.13 GiB | 0.17 GiB | 0.13 / 0.17 GiB |
| **serena**, every language server | **3.3 GiB** | **4.4 GiB** (3.9–4.7) | not measured: clojure-lsp failed |
| wasm build (transient) | — | 2.2 GiB | 2.4 GiB |
| other (pnpm wrappers, nginx, caddy, tmux, shells) | 0.97 GiB | 1.1 GiB | 0.5 / 1.1 GiB |

Process RSS adds up to more than the cgroup's anonymous memory, because
shared pages are counted once per process.

### Start timeline (mean of the three runs)

| Elapsed | What |
|---|---|
| 2 s | container running |
| 5 s | setup done (`frontend/scripts/setup`, `exporter/scripts/setup`: nothing to install) |
| 8 s | MCP and Serena windows open |
| 25 s | storybook's Vite server answers (its stories compile later, with `:storybook`) |
| 66 s | exporter's shadow-cljs build done (374 files, 22–26 s) |
| 69 s | backend answers RPC |
| 88 s | frontend's wasm built: `cargo clean` and a full build, about 80 s |
| 106 s | frontend's shadow-cljs server started |
| 166 s | `:main`, `:worker` and `:storybook` built together (1292, 1041, 583 files; 57–63 s each) |
| 184 s | editor has the file open: 6 s to log in, 9–10 s to open the file |

### JVM heaps (end of run 1, `jcmd`)

| JVM | Max heap | Committed | Used | GC |
|---|---|---|---|---|
| frontend shadow-cljs | 7.76 GiB (default) | 2.8 GiB | 2.0 GiB | G1 |
| exporter shadow-cljs | 7.76 GiB (default) | 1.6 GiB | 1.0 GiB | G1 |
| backend | 7.76 GiB (default) | 0.4 GiB | 0.17 GiB | Shenandoah generational |

## Against section 3

- **Serena works now, and costs 3.3 GiB steady and up to 4.7 GiB.** ws2 has
  no stray checkouts, and clojure-lsp indexes the repository in a few
  minutes. This partly answers spike 0.6's second question: in a clean
  workspace a normal indexing run peaks at about 4.4 GiB for every language
  server together. Section 3.1 estimated 2–2.5 GiB from ws0 after 45 minutes.
- **Without Serena the steady figure is 11.6 GiB**, close to section 3.1's
  11.1 GiB without language servers. The backend accounts for most of the
  difference: 2.3 GiB steady here, against 0.85–1.3 GiB there.
- **The peak is 18.2 GiB with a working Serena.** Section 3.1 had 13.2 GiB
  without Serena and 19.6 GiB with the failing clojure-lsp.
- **The frontend is usable after about 3 minutes, as in section 3.2.** The
  three shadow-cljs builds take 57–63 s each here, against 90–104 s there.
  They start later, though, behind the frontend's wasm build.
- **The wasm rebuild is almost half the time to the editor.** `clear:wasm`
  runs `cargo clean` on every start (problem 9), and the full build takes
  about 80 s before shadow-cljs starts. The exporter's wasm is not cleaned
  and builds incrementally in under a second. In the warm-up run, which had
  changed sources, the exporter's 66 s build held render-wasm's build lock
  (`_build_lock`), and the frontend's build waited for it. This bears on item
  1.7 (`clean_cache`) and on spike 0.5.
- The backend still runs Shenandoah (item 1.30 has not landed), and every
  JVM has the default 7.76 GiB maximum heap.

## Disk

Taken before the runs, with nothing running. `disk-ws0.md`, `disk-ws1.md` and
`disk-ws2.md` have the categories of section 3.3.

| | ws0 | ws1 | ws2 |
|---|---|---|---|
| Workspace directory | 11.4 GB | 23.0 GB | 6.4 GB |
| of which `tmp/` | 0.2 GB | 9.0 GB (the three worktrees of section 3.4, still there) | 0 |
| of which `render-wasm/target` | 3.1 GB | 5.4 GB | 2.6 GB |
| Home volume | 9.4 GB | 7.5 GB | 2.8 GB |

## Files

| File | What |
|---|---|
| `runN/samples.csv` | one row per 10 s sample |
| `runN/events.csv` | each milestone of the start, with its elapsed time |
| `runN/summary.md` | the run's tables |
| `runN/heap.txt`, `ps.txt`, `panes/` | `jcmd` per JVM, processes and every tmux pane at the end of the run |
| `runN/meta.json` | machine, commit, image, command. Host memory is from the first sample, 10 s in. |
| `runN/editor.png` | the editor when it was counted as ready |
| `compare.md` | the three runs side by side (`scripts/devenv-baseline summary run1 run2 run3`) |
| `host-at-rest.txt` | the host before any start |

To reproduce:

```bash
cd ~/.penpot/penpot_workspaces/ws2
PENPOT_BASELINE_EMAIL=... PENPOT_BASELINE_PASSWORD=... \
  ~/projects/pdv-next/scripts/devenv-baseline run --ws 2 --out runN \
  --file-url '/#/workspace?team-id=<team>&file-id=<file>' \
  -- ./manage.sh run-devenv --ws 2 --agentic
```
