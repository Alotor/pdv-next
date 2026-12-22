# Spike 0.23: a database of its own, the version lockout, a proven copy

Date: 2026-12-22. Workspace ws5, its copy at `f308e8b4db` (develop), started
with `--services frontend,backend`. The shared Postgres 18.7 and the shared
object store (rustfs). The database and bucket were chosen by a
`backend/scripts/_env.local` in ws5's checkout, which `start-dev` sources
after `_env`:

```sh
export PENPOT_DATABASE_URI=postgresql://postgres/penpot_ws5
export PENPOT_OBJECTS_STORAGE_S3_BUCKET=penpot-ws5
```

Nothing was written to the shared `penpot` database or bucket; they were
only read, to time a dump. Every database and bucket the spike made was
dropped at the end, and the `_env.local` removed.

**Answers.**

1. **An empty database with its own bucket works.** Yes, with nothing
   but the two variables. The backend applied its 181 migrations to an
   empty `penpot_ws5`, left a `devenv_meta` table made beforehand alone,
   and `setup_s3_bucket` made `penpot-ws5`.
2. **A newer file version does not lock out older code; the older code
   rewrites it.** On develop, `get-file` migrates before it checks:
   `need-migration?` is true for any version other than the code's, and
   `migrate-file` sets the version to the code's own (67) and persists
   it. `check-version!` then never sees the newer number. File data
   versions have not moved since January 2025 (#5692): new data changes
   are named migrations, and older code opens a file that carries
   migrations it does not know, keeping their names.
3. **A copy can be proven complete.** `pg_dump` into a new database,
   then a bucket copy, then a check that every live storage row's
   object is in the copy's bucket. The check catches an object removed
   between the dump and the bucket copy. The backend runs on the copy and
   serves its images; a migration that fails stops the backend and
   leaves the source as it was.

## What was done

### The empty database, the seed, the token

```sh
psql -d postgres -c "CREATE DATABASE penpot_ws5"
psql -d penpot_ws5 -c "CREATE TABLE devenv_meta (key text primary key, value text not null); INSERT INTO devenv_meta ..."
```

After the start: 181 rows in `migrations`, 79 tables, `devenv_meta`
unchanged, and buckets `penpot` and `penpot-ws5`.

`seed.clj` is the default seed cut down from `ref/pdv`'s `share/seed.clj`:
`owner@ws5.devenv` and `agent@ws5.devenv`, password `123123`, onboarding
marked done, a team `ws5` owned by the owner with the agent as editor, and
an access token named `devenv` for the agent. It runs over the backend's
nREPL (port 6064) with pdv's `nrepl-eval`:

```sh
docker cp seed.clj penpot-devenv-ws5-main:/tmp/seed.clj
docker exec -u penpot penpot-devenv-ws5-main /home/penpot/penpot/.devenv/bin/nrepl-eval 6064 \
  '(do (load-file "/tmp/seed.clj") (spike023.seed/seed! "ws5"))'
```

It uses Penpot's own functions: `cmd.auth/create-profile` and
`create-profile-rels`, `teams/create-team`, `teams/add-profile-to-team!`,
`cmd.token/create-access-token` (five arguments on develop). A second run
left the same two profiles and three teams (two `Default`, one `ws5`), and
one token: the token is replaced, since its plain text cannot be read back.

The token, with `Authorization: Token …`, against `get-profile`:

| From | URL | Result |
|---|---|---|
| the host | `https://localhost:53449/api/main/methods/get-profile` | `agent@ws5.devenv` |
| the container | `https://localhost:3449/api/main/methods/get-profile` | `agent@ws5.devenv` |

### The version lockout

Two files made with `create-file` through the token: `spike-newer` and
`spike-plain`, both at version 67 with 95 rows in `file_migration`.
`spike-newer`'s row was set to version 68, which is what a save from a
branch with a newer version leaves. `spike-plain` got an extra
`file_migration` row, `0042-from-a-newer-branch`, which is what a save
from a branch with a newer named migration leaves.

| | `get-file` from develop | Stored afterwards |
|---|---|---|
| version 68 | opened, no error | **version 67**: the read migrated and saved it |
| an unknown named migration | opened, no error | the unknown name kept |

The code, in `backend/src/app/binfile/common.clj` and
`common/src/app/common/files/migrations.cljc`:
- `need-migration?` is `(not= cfd/version (:version file))` or a known
  migration missing.
- `get-file` with `migrate?` and not `read-only?` takes the row lock and
  calls `migrate-file` with `persist-after-migration?`.
- `fmg/migrate-file` does `(assoc :version cfd/version)` whatever the file
  had.
- `check-version!` in `rpc/commands/files.clj` runs after that, on the
  migrated map, so it compares 67 with 67.

The version in `defaults.cljc` is 67, and `git log -L` shows the last change
on 2025-01-31, "Refactor file data migrations subsystem (#5692)". Since then
data changes are the named migrations `0001` to `0041`.

So sharing's cost is not that a file becomes unreadable. A file saved by a
newer branch is opened, migrated and written back by older code, which
does not know its data's newer shape; for a named migration, the file stays
marked as migrated, so the newer branch does not run it again.

### `db verify`

`verify.clj` opens every file read-only, as `ref/pdv`'s `seed verify` does:
`bfc/get-file` with `:read-only? true :realize? true` in a transaction with
`::db/read-only` and `::db/rollback`, then `fval/validate-file-schema!`.

| Run | `spike-newer` (version 68) | `spike-plain` |
|---|---|---|
| first | passed | passed |
| after `break!` (the root frame's `:name` set to `42`, saved with `bfc/update-file!`) | passed | failed, `:data-validation` |
| again | passed | failed, `:data-validation` |

`spike-newer` kept version 68 through every run: the read-only path
migrates in memory only. The failure's
`(:app.common.schema/explain (ex-data e))` holds the path and the value:
`[:pages-index <page> :objects 00000000-… :name]`, `42`.

### The copy

`clone.sh SRC DST` does, in this order:
1. `CREATE DATABASE`, then `pg_dump --no-owner SRC | psql DST`.
2. `aws s3 mb`, then `aws s3 sync` from bucket to bucket, with the client
   and credentials the container already has.
3. The check: every `storage_object` of the copy with `deleted_at` null is
   in the copy's bucket, keyed by `impl/id->path` (`ab/cd/<rest of the hex>`).

The source held one uploaded image (`upload-file-media-object`, 72 353
bytes) and its thumbnail (989 bytes).

| Run | Dump | Bucket copy | Check | Result |
|---|---|---|---|---|
| `penpot_ws5` → `penpot_ws5_clone`, with `storage-gc-touched` and `storage-gc-deleted` run 40 times on the source during it (2.1 s) | 0.9 s | 1.3 s | 0.8 s | passed, 2 objects |
| `penpot_ws5` → `penpot_ws5_broken`, with the thumbnail removed from the source's bucket after the dump | 0.9 s | 3.3 s | 0.7 s | **failed, exit 3**: `missing: ab835962-… (ab/83/596236434e278263a08cce8c6caf)` |

The garbage collection running during the dump was not a problem for
`pg_dump`. It removed nothing here: the objects were in use, and the
deletion delay is 24 h. The second run stands in for the case it could
cause.

The times are mostly the `aws` client starting inside `docker exec`. At
the shared data's size today (a 31 MB dump: 15 profiles, 40 files, 145
objects, 3.7 MB of objects), `pg_dump penpot` took 0.4 s.

**The backend on the copy.** `_env.local` pointed at `penpot_ws5_clone` and
`penpot-ws5-clone`, then `pdv svc restart backend`: the process showed the
copy's names, `get-file` opened `spike-newer`, and `/assets/by-id/<id>`
served the image (200, `image/png`, byte for byte the upload) and its
thumbnail (200, `image/jpeg`). The thumbnail could only come from the
copy's bucket: the source no longer had it.

**A migration that fails.** On `penpot_ws5_broken` the row of
`0160-add-team-invitation-org-role` was removed from `migrations`, so the
backend ran its `ALTER TABLE … ADD COLUMN org_role` again on a table that
had the column. The backend stopped at `:app.migrations/migrations`
(`column "org_role" of relation "team_invitation" already exists`), and
`pdv svc status` showed it `failed`. `app.util.migrations` runs every
pending step in one transaction, so the copy held no row for it
afterwards. `_env.local` back on `penpot_ws5`: the backend came up, 181
migrations, both files, `get-file` 200.

## Files

- `seed.clj`: the default seed, on the backend's nREPL.
- `verify.clj`: `verify` for every file, and `break!` to spoil one.
- `clone.sh`: database, bucket and the check.
