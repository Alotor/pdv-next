# Spikes 0.32 and 0.34: worktrees in one container, 2026-12-16

One workspace in workdir mode with two worktrees of its checkout, the
layout of journey 6.14. Image `penpotapp/devenv:latest` cfc9ca2f6b90,
reference machine (12 cores, 31 GiB).

## Setup

- A workdir `~/.penpot/pdv-spike/work` holding `penpot`, a local clone of
  ws2's copy (`alotor-pdv-changes` at 87555c49e1), and `worktrees/`.
- Started as ws2 in workdir mode with only the backend: a scratch
  `PENPOT_WORKSPACES_DIR` whose `ws2` links to the clone, so pdv takes
  ws2 as the default workspace and `--workdir` applies to it.
  `pdv ws start --workdir … --services backend`.
- `t1` and `t2` made inside the container with `git worktree add
  ../worktrees/tN` from `~/workdir/penpot`.
- The renderer was not built in the worktrees: `render-wasm.js`,
  `render-wasm.wasm` and `src/app/render_wasm/api/shared.js` were copied
  from ws2. A worktree that changes `render-wasm/` builds its own
  (its `target/` is 3.5 GB in ws2).
- Heap: `JAVA_OPTS=-Xmx1152m`, pdv's frontend default.
- `measure.py` times a command and samples the RSS of its process tree
  every 0.5 s; `watch_spike.py` drives (b). Raw lines in `results.tsv`.

## 0.32: a worktree's frontend after a change

| Step | Time | Peak RSS |
|---|---|---|
| `pnpm install`, a store of its own (downloads) | 17 s | 2.3 GiB |
| `pnpm install`, one store under the workdir, first worktree / second | 8 s / 4.5 s | 1.4 / 1.0 GiB |
| Cold: `build:app:assets` | 9 s | 0.7 GiB |
| Cold: `shadow-cljs compile main worker` (1234 + 999 files) | 57 s | 3.4 GiB |
| `build:app:libs` (after the compile, which writes `target/index.js`) | 0.5 s | — |
| First build of t2 with t1's `.shadow-cljs` copied in (12 + 4 files) | 33 s | 3.3 GiB |
| (a) one `.cljs` and one `.scss` changed: assets, then compile (12 + 4 files) | 4 s + 28 s | 3.3 GiB |
| (a) compile with nothing changed (5 + 4 files) | 27 s | 3.3 GiB |
| (b) shadow-cljs watch and the assets watcher, kept cache, to both builds ready | 32 s | 3.6 GiB |
| (b) `.cljs` change to `:main` rebuilt | 1.0 s | 3.6 GiB |
| (b) `.scss` change to `main.css` | 1.1 s | 3.6 GiB |

- **(a) costs about 30 s for any change.** The compile spends about 8 s
  starting the JVM and shadow-cljs and about 16 s loading `:main`'s cache;
  the changed files are a small part. A compile with nothing changed takes
  27 s.
- **(b) is interactive once started**: one second per change, after a
  32 s start, and 3.6 GiB held while it runs, which is the cost of
  ws0's frontend watcher.
- **A new worktree's first build can start warm.** Copying a sibling's
  `.shadow-cljs` gives a correct build that recompiles only the files that
  differ (t2's output has no trace of t1's change): 33 s instead of 57 s.
- **An SCSS change needs no recompile** when only styles change: the CSS
  module class names come from the file path, and `:main` did not rebuild.
- **Disk per worktree**: about 2 GB with its own pnpm store (store 1 GB,
  `node_modules` 567 MB, shadow cache 271 MB, output 324 MB). Penpot's
  `pnpm-workspace.yaml` sets `storeDir: .pnpm-store` at each checkout's
  root, so every worktree downloads the whole store again. With
  `--store-dir` under the workdir, every worktree is on the same mount and
  pnpm hard-links: the store and both `node_modules` total 689 MB, against
  about 2 GB for two stores. The builds were unchanged after the relink.
- **Not checked: serving.** This image has no `select-worktree`
  (`command not found`); it arrives with the image release. nginx serves
  the output as plain files, so a change is served once it is on disk.

## 0.34: worktrees that both sides can use

| Worktree | Host git (2.56.1) | Container git (2.47.3, the image's) | Newer git in a container (2.52.0) |
|---|---|---|---|
| Made in the container, absolute paths | `fatal: gitfile does not point to a valid repository`; `worktree list` shows it `prunable` | works | — |
| Made on the host, `--relative-paths` | works | `fatal: unknown repository extension found: relativeworktrees`, in the main checkout too | works, commits included; the host sees the commit |
| Made in a container, `--relative-paths` | works | (fails, as above) | works |

The 2.52.0 runs used `moby/buildkit`'s git, already on the machine, with
the workdir mounted at `/home/penpot/workdir` and the checkout also at
`/home/penpot/penpot`, as workdir mode does. Building a newer git inside
the devenv container was not done.

- **`--relative-paths` sets `extensions.relativeWorktrees` on the whole
  repository.** Any git older than 2.48 then refuses the repository,
  the main checkout included: in this image, git in the container stops
  working for every checkout of that repository as soon as one relative
  worktree exists.
- **The second mount breaks relative worktrees.** From `~/penpot`, the
  same checkout mounted a second time, relative paths lead to
  `/home/penpot/worktrees/…`, which does not exist: `git worktree list`
  shows them `prunable`, and `git worktree prune -v --dry-run` lists them
  for removal. With `~/penpot` a symbolic link to `~/workdir/penpot`
  instead, git resolves the real path: every worktree is listed and prune
  removes nothing.
- Absolute worktrees made in the container are listed correctly from both
  mounts, since both paths exist there.
- No tool on the reference host reads this repository through libgit2
  (only kicad and rust depend on it), so the extension breaks nothing on
  the host here.
