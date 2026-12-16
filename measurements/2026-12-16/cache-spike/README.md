# Spike 0.8: one cache volume shared by several workspaces, 2026-12-16

Can several workspaces share one Maven, cargo and pnpm cache at the same
moment? Two devenv containers (`penpotapp/devenv:latest`, cfc9ca2f6b90), each
with its own fresh clone of `alotor-pdv-changes` (414f002afb) and its own
fresh home, mount one volume by subpath at every cache path of item 1.6:

| Subpath | Mounted at |
|---|---|
| `m2`, `gitlibs` | `~/.m2`, `~/.gitlibs` |
| `cargo-registry`, `cargo-git` | `~/.cargo/registry`, `~/.cargo/git` |
| `cargo-home` (variant) | a whole cargo home, `CARGO_HOME=~/.cargo-shared` |
| `playwright` | `~/.cache/ms-playwright` |
| `pnpm-cache`, `pnpm-home`, `npm` | `~/.cache/pnpm`, `~/.local/share/pnpm`, `~/.npm` |
| `emscripten` | `/opt/emsdk/upstream/emscripten/cache`, seeded from the image |
| `rustup` | `/opt/rustup`, seeded from the image |

`spike.sh` drives it; `check.sh` (with `em-test.sh`) is the integrity check,
run after each race in a third container with no network.

## The full race (`race-1`, `race-1b`)

From an empty cache, both containers ran what a start runs at the same moment:
the frontend's and the exporter's setup in order, then at once the renderer
build and shadow-cljs compile of each, and the backend's dependencies. Every
step passed in both; the frontend compiles first failed on a missing
`SHADOW_SERVER_URL`, which compose sets, and passed when rerun with it
(`race-1b`). All checks pass: 263 jars open and match their 667 checksums,
no partial files, the three classpaths resolve offline, 8 gitlibs worktrees
are clean, 190 crates are complete and the renderer builds offline, the
browsers launch, 646 pnpm metadata files read, the emscripten libraries are
whole and a program links, the toolchain runs.

The cache came to 3.0 GB: Playwright 958 MB, rustup 722 MB, emscripten
393 MB, pnpm 331 MB, cargo 201 MB, Maven and gitlibs 181 MB.

## Targeted races

Each repeat empties one cache in place and runs the same command in both
containers at once, then checks.

| Cache | Races | Result |
|---|---|---|
| Playwright | 2 | both installs pass, browsers launch |
| Emscripten, seeded from the image | 3 | links, nothing to build |
| Emscripten, empty | 2 | one container builds 14 libraries while the other waits on emscripten's lock; both link (19–20 s) |
| Maven and gitlibs, 6 resolvers at once | 8 | 3 of 48 resolutions failed, in 2 races: two gitlibs races on a library's first download (a clone into a directory another resolver had just created; a worktree read before its checkout ended) and one jar transfer cut short. Never damage: the jars that arrived are whole, and a second run resolves |
| Cargo, `registry/` and `git/` shared | 3 | one fetch fails every time, unpacking a crate the other is unpacking (`File exists`): cargo's lock, `.package-cache`, is at the root of the cargo home, which is not shared |
| Cargo, the whole cargo home shared | 3 | both pass, one waiting on the other's lock; an offline fetch for every platform passes |
| rustup, the same toolchain installed at once | 2 | one install fails every time, renaming a download the other moved (`.partial`); rustup has no lock. The other install completes and works |

## Warm (`warm-1`)

One container, a clean tree, the cache the races left: the frontend's setup
took 18 s against 52–56 s from empty. pnpm still downloaded 429 of 771
packages, since its store is in the tree. The renderer build and the compiles
take as long as from empty (85 s and 132 s), since they keep nothing here.

## Answer

Share Playwright, the pnpm and npm caches, emscripten, Maven and gitlibs, and
the cargo home whole, which item 1.19 makes one per container. Keep rustup
in the image, or put a lock around the rustup calls of `render-wasm/_build_env`
before sharing it. Maven and gitlibs race only when a library is downloaded for
the first time; each workspace's three windows already race the same way on
their own cache today, and a second start resolves. A retry of the resolution
in the start, or one resolution before the windows open, would remove it.

`aborted/` holds a first round of repeats that is not valid: emptying a
subpath by removing it left the running containers on a deleted directory.
