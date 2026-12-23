# Spike 0.22: one pnpm store for every workspace

2026-12-23, on the developer's machine (ext4 on `/home`, which holds the
main checkout and `~/.local/share/penpot-devenv/workspaces/`). Throwaway
containers from `penpotapp/devenv:latest` (pnpm 12.29.0), run as uid
1000; no workspace was touched. Each sample checkout is `git archive` of
ws5's `f308e8b4db`, limited to `pnpm-workspace.yaml`, `frontend/` and
`plugins/libs/plugins-runtime` (the frontend's `link:`), and installed
with `pnpm install --offline --frozen-lockfile --ignore-scripts` in
`frontend/`. `store` is a copy of ws5's `.pnpm-store` (1.2 GB, 76 315
files). `run.sh LABEL DIR -v …` runs one install and prints the link
count of a file in `node_modules/.pnpm`.

## The layouts

| Case | Mounts | Install | Link count | `frontend/node_modules` on disk, beyond the store |
|---|---|---|---|---|
| Today | the checkout, its store inside it | — | hard links | (ws5: 585 MB counted alone, almost all in the store) |
| B | the checkout at `~/penpot`, the shared store at `~/store` (`pnpm_config_store_dir`) | 1.3 s, nothing downloaded | 1: copied | 585 MB |
| C | one mount holding the store and the checkout | 0.7 s | 3: linked | 52 MB |
| D | the checkout alone; its `.pnpm-store` made on the host by `cp -al` of another store (0.4 s) | 0.8 s, default `storeDir` | 6: linked | 52 MB, plus 16 MB of directories for the store |
| E | as D, but only `files/` linked; `index.db` copied | 0.6 s | 9: linked | 52 MB, plus 37 MB (directories and its own `index.db`) |

`du` with every tree as arguments, so each block counts once.

- **B is worse than today.** Hard links do not cross mount points, even
  two bind mounts of one file system: pnpm falls back to copying, so
  each workspace pays its whole `node_modules` (about 1.6 GB over all
  modules) instead of its store (1.2 GB).
- **C works** but needs a mount above the checkouts, which would show
  every workspace to every container.
- **D and E keep today's mounts.** The store is made on the host, where
  there is no mount point between checkouts; pnpm in the container then
  hard-links from its own store as it does today.

## `index.db` must not be linked

pnpm 12's store holds `v11/files/` (content named by hash, never
rewritten), `v11/index.db` (SQLite, rewritten by installs) and
`v11/projects/`. In D the install rewrote `index.db`, which `cp -al` had
linked: two stores shared one index. In E, with `files/` linked and
`index.db` copied, `pnpm add -w left-pad@1.3.0` (online) wrote 39 new
files into E's store only; the source store kept its 76 315 files and
its `index.db` hash (`7573d73720d3`).

## The existing stores

| Store | Size | Files also in main's store |
|---|---|---|
| main checkout | 1.3 GB | — |
| ws1 | 1.2 GB | 1.12 GiB, nothing of its own |
| ws2 | 1.1 GB | 1.03 GiB |
| ws3 | 1.1 GB | 1.00 GiB |
| ws5 | 1.2 GB | 1.12 GiB |

5.7 GB in all, of which about 4.3 GiB repeats main's. 3 000 store files
of ws2 drawn at random were byte for byte and mode for mode the same as
main's file at the same path: a file's name is its content's hash.

## Answer

Yes, with no mount change: link the source checkout's `files/` into the
new checkout's `.pnpm-store` on the host, and copy `index.db`. A new
workspace's store then costs tens of MB instead of 1.2 GB, and its
installs download nothing that main has. Caveats:

- Only on one file system; elsewhere the link fails and the store is
  filled by pnpm, as today.
- A file edited in place under `node_modules` changes every checkout
  that shares it, as it already changes the checkout's own store and
  worktrees today; that is pnpm's own model with its global store.
- `du` must count shared blocks once (4D.3).
