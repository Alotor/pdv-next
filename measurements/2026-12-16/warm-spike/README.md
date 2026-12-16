# Spike 0.5: how fast is a warm start, and is a kept cache safe? 2026-12-16

Ten starts of ws2 (`pdv ws start --ws 2`, pdv's defaults, image
`penpotapp/devenv:latest` cfc9ca2f6b90), each at a commit, cold or warm.
Cold is develop's start: the frontend's watch clears the shadow-cljs cache
and the renderer's build, the exporter's its shadow-cljs cache. Warm skips
those clears; the renderer is still built by cargo, incrementally. A hook
on the scratch copy does it, put back after every checkout: `spike-clear`
runs a clear unless `PENPOT_DEVENV_SPIKE_KEEP_CACHE` is set. `spike.py`
drives it; each start is measured by `devenv-baseline` with the editor probe.

The commits:

- **head**: `alotor-pdv-changes` on develop of 2026-12-15 (f2c7d96b93).
- **a** and **b**: develop at 3c4ae62db5 (Nov 20) and 805b648265 (Nov 25),
  the longest recent stretch with the same dependency files
  (`deps.edn`, `shadow-cljs.edn`, the lockfiles, `package.json`,
  `render-wasm/_build_env`, `Cargo.lock`), with 230 Clojure files changed.
- **The pull** from b to head crosses shadow-cljs 3.5.15, two pnpm
  updates and tokenscript changes; 595 Clojure files changed.

## Timings

| Step | Backend ready | Exporter built (compiled) | Frontend main built (compiled of 1293) | Editor open |
|---|---|---|---|---|
| 01 cold head | 59 s | 78 s (309) | 149 s (1273) | 168 s |
| 02 warm head, nothing changed | 52 s | 41 s (4) | 57 s (5) | 74 s |
| 03 warm head, nothing changed | 55 s | 41 s (4) | 57 s (5) | 74 s |
| 04 cold head | 53 s | 50 s (309) | 141 s (1273) | 157 s |
| 05 cold b | 62 s | 90 s (307) | 164 s (1272) | 180 s |
| 06 warm, pull b → head | 58 s | 96 s (309) | 141 s (1273) | 158 s |
| 07 cold a | 62 s | 88 s (307) | 161 s (1271) | 178 s |
| 08 warm, switch a → b | 44 s | 81 s (80) | 103 s (744) | 121 s |
| 09 warm, switch b → a | 48 s | 83 s (80) | 113 s (743) | 131 s |
| 10 warm, switch a → b | 53 s | 89 s (80) | 116 s (744) | 134 s |

`round1/` holds a first run of steps 01–04, with the same figures (editor
165–167 s cold, 72–76 s warm).

- **A restart with nothing changed** opens the editor in 74 s instead of
  157–168 s; the backend's start, about 55 s, is then most of it.
- **A switch between branches with the same dependencies** recompiles
  about 740 of the frontend's files, the 230 changed ones and what depends
  on them, and opens the editor in 121–134 s instead of 178–180 s.
- **The pull across a shadow-cljs update** recompiled everything: shadow-cljs
  drops its cache by itself when its version changes, so this "warm" start
  was a cold one.

## Stale output

After each start, the compiled output (`frontend/resources/public/js` and
`css`, `exporter/target`, without source maps) was copied, and each warm
start's output compared with a cold start's at the same commit
(`spike.py same`). Two cold builds of one commit are not byte for byte
equal: about half the files differ, by gensym numbers (`G__81734`,
`seq81732`), the hashes of gensym symbols, UUIDs the compile generates
(`cljs_env.js`, the fonts catalogue), and the order of fields those
numbers decide. `same` replaces the three and compares each file's tokens
as a multiset. With that, two cold builds of head are equal in all 2781
files, and a and b differ in 90 files, so the comparison sees real
changes.

| Warm start | Compared with | Files that differ |
|---|---|---|
| 02, 03 restart | 01, 04 cold head | 0 |
| 06 pull | 04 cold head | 0 |
| 08, 10 switch to b | 05 cold b | 1 |
| 09 switch to a | 07 cold a | 1 |

The one file, in every switch, is `app.util.simple_math.js`, whose source
is the same in a and b: the warm build writes the line and column numbers
of a piece of `cljs.spec` metadata as `(20)` where the cold build writes
`20`, the same value. No warm start left stale output.

`same.txt` holds the comparisons. The copies themselves stay out of the
repository. `aborted/` holds a first run of steps 05–10, which pdv refused
at the November commits (their `defaults.env` lacks a port pdv reads: pdv
now says so in one line, and the starts run from the branch's checkout),
and a step 05 stopped when the comparison needed copies of the output.

## Answer

A kept cache is safe in every case tried: nothing changed, a large pull
across a shadow-cljs update, and switches between branches with the same
dependencies. A warm restart opens the editor in under half the time.
Not tried: a dependency change that leaves shadow-cljs's version alone,
which C1's `auto` stamp clears for anyway.
