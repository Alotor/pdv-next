# New devenv, phase 4D: disk and git

Execution plan for phase 4D in `new-devenv.md` (section 7, phase 4D).
The design is section 5.11, items 3 to 5. The decisions are D30, D57,
D79 and D80 in `decisions.md`. Spike 0.22 is the ground for the store
(`measurements/2026-12-23/spike-0.22/`).

## Where 4D starts from

A slot's copy is made by `workspace.sync`: `.git` with rsync, then the
working files git lists (D30). Nothing links it back:

| Gap | Seen (2026-12-23) |
|---|---|
| Commits stay in the copy | the main checkout has only `origin`; a commit in ws5 is fetched by hand from its path. Section 5.11 says `manage.sh` registers a remote per workspace, but develop's `manage.sh` does not: the remote is pdv's to add |
| A new slot is always ws0's branch | `--ws new` copies the live checkout's branch and uncommitted files; reviewing someone else's branch means a copy, then a `git switch` in it |
| Each copy has its own pnpm store | ws5's `.pnpm-store` is 1.2 GB, all of it files main's store already holds (spike 0.22) |
| No view of the disk | ws5: 5.5 GB in the checkout (`render-wasm/target` 2.2, store 1.2, `node_modules` 1.3, `.git` 0.47, shadow-cljs caches 0.39, `.lsp` and `.clj-kondo` 0.36) and 4 GB in its home volume (`.cache` 1.5, `.cargo` 1.2, `.local` 0.8). Found by hand with `du` and `docker system df -v` |
| No way to reclaim it | `render-wasm/target` keeps `debug/` and `flycheck0/` beside the current `frontend/` and `exporter/`, and cargo's incremental output grows (ws1's `exporter/` is 1.5 GB, ws5's 0.9) |

ws1, ws2 and ws3 here are linked slots (`pdv ws link`) to the
developer's own clones in `~/projects/penpot/`; only ws5 is a copy pdv
made. The plan treats the two kinds differently.

## Outcome

- After a commit in ws5, `git fetch ws5` in the main checkout shows it
  on `ws5/<branch>`; `git fetch --all` fetches every copy pdv made.
- `pdv ws start --ws new --branch origin/feature-x` comes up on
  `wsN/feature-x`, with none of ws0's uncommitted files.
- A new copy's pnpm store costs tens of MB, and its first install
  downloads nothing main's store has. `pdv dedupe` does the same for a
  copy made before.
- `pdv du` shows each workspace by category, its home volume, and the
  shared servers' volumes, counting a file linked into two places once.
- `pdv clean CATEGORY --ws N` removes one category, after saying what
  and how much.

## Choices this plan makes (D80)

| Question | Choice | Why |
|---|---|---|
| Which slots get a remote? | The copies pdv makes, at the copy and at every start of one (so ws5 gets its remote at its next start). A linked slot is the developer's own clone: pdv leaves its remotes alone and `pdv ws link` says how to add one by hand | pdv changes the main repository's config only for folders it owns |
| The remote | `wsN`, URL the copy's host path, fetch `+refs/heads/wsN/*:refs/remotes/wsN/*`, marked `remote.wsN.pdv = true`. A remote `wsN` without the mark is the developer's: pdv warns and leaves it | the copy's branches are `wsN/<branch>` already (`workspace.sync`); the main checkout's other branches, which the copy holds too, would only repeat. A branch made in the copy under another name is not fetched: the skill says to stay on `wsN/…` |
| The copy's own config | after the rsync of `.git`, the copy drops every marked `remote.wsM` | the main checkout's remotes name host paths the container does not have |
| A remote whose folder is gone | each `ws start` and `ws list` drops the config of marked remotes whose path no longer holds a git repository, and says so; the branches already fetched stay under `refs/remotes/wsN/`, which may be the last record of that work | a dangling remote makes every `git fetch --all` fail |
| Safety of the fetch | the fetch runs the host's git on a repository the container writes. A local fetch runs `upload-pack` on the copy, which runs no hooks and does not look at the working tree; git ignores `uploadpack.packObjectsHook` in a repository's own config. K1's test proves it for this git | an agent in the container must not be able to run code on the host through the fetch |
| `--branch REF` | only when pdv makes the copy (a new slot, `--ws new`, or `--sync`). REF must name a commit in the main checkout (`rev-parse --verify REF^{commit}`), so a branch is fetched there first. The copy of `.git` is followed by `git switch -C wsN/NAME REF` with NAME REF's short name, `origin/` dropped (`wsN/<sha7>` for a bare commit); ws0's working files are not copied | section 5.11; a review starts clean |
| When the store is linked | in `workspace.sync`, after the working files: when the copy has no store, the main checkout's `v11/files/` is hard-linked into it and its `index.db` copied; the `projects/` folder is not. When the copy has one (a `--sync`), files main's store holds at the same path become links and `index.db` stays | spike 0.22: a linked `index.db` would be shared by two stores |
| Other file systems | `os.link` failing with `EXDEV` stops the linking, removes what it made, and the store fills by pnpm as today, with one line saying so | nothing breaks on a machine with workspaces on another disk |
| Existing copies | `pdv dedupe (--ws N \| --all) [--dry-run]`: files of the copy's store that main's store holds at the same path, with the same size, become links, by link to a temporary name and rename; then each file of the copy's `node_modules` is linked to the main store's file named by its SHA-512, since pnpm's links still held the copy's old files (found on ws5: the store pass alone freed nothing). `--all` takes the copies pdv made; a linked slot only when named | the explicit command the developer asked for; renames are atomic, so a running install sees one file or the other |
| A file pdv cannot replace | counted and named in one line, not an error (on rootless Docker the container's uid owns the folders it made) | the pass is best-effort and repeatable |
| `du`'s count | one `du -sk` over every path, main's store first, so a shared file counts once and in main's row; the home volumes and the shared servers' volumes from `docker system df -v`; databases from `db status`. `--json` | `du` and BSD `du` both count a hard link once per run; a Python walk would take longer for the same answer |
| `du`'s categories | `wasm` (`render-wasm/target`), `node_modules`, `pnpm-store` (its own part, the shared part apart), `caches` (`.shadow-cljs`, `.cpcache`, `.lsp`, `.clj-kondo`), `build` (`frontend/resources/public/js`, the exporter's `target`), `logs` (`.devenv/logs`, `backend/logs`), `worktrees`, `git`, `other`; then `home volume` | the table of section 3.3, with what is now known |
| `clean`'s categories | `wasm-old` (what `render-wasm/target` holds besides `frontend/` and `exporter/`), `wasm` (all of it), `caches`, `node_modules`, `logs` (rotated files and `backend/logs`; the live logs stay), `downloads` (the home volume's `~/.cargo/registry`, `~/.cache/ms-playwright`, `~/.npm`, `~/.local/share/pnpm`, `~/.m2/repository`) | each is rebuilt or downloaded again; `.git`, `tmp/`, `backend/assets` and worktrees hold work and are never cleaned |
| `clean`'s guards | `--ws N` or `--all`; the categories a running service uses need the workspace stopped (`wasm`, `caches`, `node_modules`, `downloads`; `wasm-old` and `logs` do not); it lists the folders and sizes and asks, unless `--yes`, as `db drop` does | the developer sees the size before anything goes |

## Tasks

| # | Task | Files |
|---|---|---|
| K1 | The remote: `workspace.register_remote(checkout, inst)` after a copy and at each start of a copy; dropping the copied `remote.wsM` sections in the copy; pruning marked remotes whose folder is gone in `ws start` and `ws list`; `pdv ws link`'s note. Unit tests with real git repositories in temporary folders: a commit in the copy is fetched on `wsN/<branch>`; a hook and an `core.fsmonitor` in the copy's config do not run on `git fetch wsN` | `workspace.py`, `commands/ws_start.py`, `commands/ws_list.py`, `commands/ws_link.py`, `tests/test_workspace.py` |
| K2 | `--branch REF` on `ws start` (and `agent`, through its start): refused without a copy being made, and for ws0; checked before anything changes; the switch after the `.git` copy. Not recorded with the start options: a later start makes no copy, so `--recreate` does not keep it | `commands/ws_start.py`, `workspace.py`, `last_start.py`, `commands/agent.py`, tests |
| K3 | The store: `store.link(source, target)` and `store.dedupe(source, target, dry_run)`, with `EXDEV` and unwritable files handled; called by `workspace.sync`; `pdv dedupe`. Unit tests on stores made of small files: links made, `index.db` copied not linked, a second run changes nothing, a cross-device link falls back | new `store.py`, `workspace.py`, new `commands/dedupe.py`, `cli.py`, new `tests/test_store.py` |
| K4 | `pdv du [--ws N \| --all] [--json]`: the categories, one `du -sk` run, the volumes and databases; a missing path is 0 | new `disk.py`, new `commands/du.py`, tests with a fake runner |
| K5 | `pdv clean CATEGORY... (--ws N \| --all) [--yes]`: the categories, the running check, the confirmation; `downloads` through a one-shot container on the stopped workspace's home volume, as `rootless.container_uid` runs one | `disk.py`, new `commands/clean.py` (today's `clean.py` is `svc restart --clean`'s and keeps its name), tests |
| K6 | Docs, the skill (stay on `wsN/…` branches in a copy; `pdv du` when the disk is full), the suite's `disk` step: a copy with `--branch`, a commit fetched back, the store's link count above 1, `du`'s totals within 5% of `du -sk` on the folder, `clean logs` | `README.md`, `devenv/README.md`, `agents/skills/pdv/SKILL.md`, `scripts/devenv-system` |

`ws start` changes in K1 and K2, so each runs the parity harness on ws5
before its commit.

## Checks (section 7, phase 4D)

| What | How | State |
|---|---|---|
| Commits come back with a fetch | a commit on ws5's `ws5/<branch>`, then `git fetch ws5` in the main checkout: `ws5/<branch>` names it; `git fetch --all` fetches every copy | done (2026-12-23): unit test with real repositories, and the suite's `disk` step on ws5 |
| The fetch runs nothing of the copy's | a `post-checkout` hook, a `core.fsmonitor` and an `uploadpack.packObjectsHook` that each write a file, set in a copy: `git fetch wsN` leaves no file (K1's unit test, and once live) | done (2026-12-23): K1's unit test, with eight hooks besides; no file appeared |
| `--branch` works | `pdv ws start --ws new --branch <ref>` comes up on `wsN/<name>`, with `git status` clean | done (2026-12-23): `--sync --branch` on ws5 in the suite; `--ws new` in unit tests |
| An extra workspace is smaller | `pdv du` after a new copy's first full start: the checkout at most 4.5 GB with its store linked (5.5 today). The 8 GB of section 7 counts the home volume too, which shrinks with item 1.6's shared cache volume at the image release (D45): measured then | done for the checkout (2026-12-23): ws5 at 4.0 GB after `dedupe` and `clean wasm-old`, from 5.5 GB; its home volume is 3.7 GB, so 7.7 GB in all. The 8 GB with item 1.6 waits for the image release |
| The pnpm store is shared | a new copy's first `pnpm install` downloads nothing (`downloaded 0`), and a store file's link count is above 1 | done (2026-12-23): the suite's `disk` step checks the link count; after `dedupe`, ws5's frontend installed offline and the exporter online with nothing downloaded |
| `du` and `clean` are right | `du`'s totals match `du -sk` over the same folders within 5%; `clean logs` removes only the logs; `clean wasm` refuses while the workspace runs | done (2026-12-23): 0.0% off over every checkout; `clean logs` and the refusal in the suite's `disk` step |

## Found while building it (2026-12-23)

- **The store pass alone frees nothing** while `node_modules` hold the
  copy's old files: pnpm hard-links them from the store. `dedupe`
  relinks them by content hash: ws5 went from 5.5 GB to 4.4 GB in 8 s.
- **`.clj-kondo/` holds tracked configuration** (`config.edn`, hooks):
  the caches are `.lsp/.cache` and `.clj-kondo/.cache`, and `clean`
  leaves any path that holds a tracked file, whatever the category.
- **The backend's live log is `backend/logs/main-latest.log`**; its
  rolled files are `main-N.log`, 592 MB in the main checkout.
- **A `tmp` category**: the main checkout's `tmp/` held 26 GB. `du`
  shows it; `clean` never removes it.
- **`clean` removes through a one-shot container**, as root, mounting
  only the checkout or the home volume, since a service's files may
  belong to the container's uid.
- **A new store is all or nothing**: a file of another owner
  (`protected_hardlinks`, rootless Docker) removes the partial store,
  and pnpm fills it as before.

## Migration and rollback

- ws5 gets its remote and its store linked at its next `ws start` and
  `pdv dedupe --ws 5`. The linked slots ws1 to ws3 change only with
  `pdv dedupe --ws N`, named.
- The remotes are config lines in the main checkout's `.git/config`:
  `git remote remove wsN` undoes one, and pdv adds it again at the
  copy's next start. No marked remote is ever removed while its folder
  exists.
- A linked store is undone by `rm -rf .pnpm-store` in the copy; the
  next install fills it again.
- `clean` removes only what a start rebuilds or downloads again.

## Left for later

- `--pr N` on `ws start`, as `pdv wt new` has it.
- Fetching every branch of a copy, not only `wsN/…`.
- Linking `node_modules` across copies: pnpm already links each from
  its store, so it adds little.
- Measuring the 8 GB with item 1.6's cache volume, after the image
  release.
