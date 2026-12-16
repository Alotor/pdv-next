# Offline integrity checks of the shared cache, run by spike.sh in a container
# with no network. PARTS names the caches to check. Each check prints a line
# starting with OK or FAIL, then its details.
set +e
has() { case " $PARTS " in *" $1 "*) return 0 ;; esac; return 1; }
verdict() { if [ "$2" = 0 ]; then echo "OK   $1"; else echo "FAIL $1"; fi; }

if has maven; then
  n=0; bad=0
  while read -r j; do
    n=$((n + 1)); unzip -tqq "$j" > /dev/null 2>&1 || { bad=$((bad + 1)); echo "  bad jar: $j"; }
  done < <(find ~/.m2 -name '*.jar')
  verdict "maven: $n jars open, $bad damaged" "$bad"

  n=0; bad=0
  while read -r s; do
    f=${s%.sha1}; [ -f "$f" ] || continue
    n=$((n + 1))
    [ "$(cut -c1-40 "$s")" = "$(sha1sum "$f" | cut -c1-40)" ] || { bad=$((bad + 1)); echo "  sha1 mismatch: $f"; }
  done < <(find ~/.m2 -name '*.jar.sha1' -o -name '*.pom.sha1')
  verdict "maven: $n checksums, $bad mismatched" "$bad"

  left=$(find ~/.m2 \( -name '*.lastUpdated' -o -name '*.part' -o -name '*.tmp' -o -name '*.lock' \) | wc -l)
  find ~/.m2 \( -name '*.lastUpdated' -o -name '*.part' -o -name '*.tmp' -o -name '*.lock' \) | head -5 | sed 's/^/  left: /'
  verdict "maven: $left partial or lock files" "$left"

  bad=0
  for m in "backend -M:dev" "frontend -M:dev:shadow-cljs" "exporter -M:dev:shadow-cljs"; do
    set -- $m
    if (cd ~/penpot/$1 && rm -rf .cpcache && clojure -Spath $2 > /dev/null 2> /tmp/err); then
      echo "  $1: classpath resolved offline"
    else
      bad=$((bad + 1)); echo "  $1: failed"; tail -3 /tmp/err | sed 's/^/    /'
    fi
  done
  verdict "maven: classpaths resolve offline, $bad failed" "$bad"

  n=0; bad=0
  for d in ~/.gitlibs/libs/*/*/*/; do
    [ -d "$d" ] || continue
    n=$((n + 1)); sha=$(basename "$d")
    head=$(git -C "$d" rev-parse HEAD 2> /dev/null)
    dirty=$(git -C "$d" status --porcelain 2> /dev/null | wc -l)
    case $head in "$sha"*) ;; *) bad=$((bad + 1)); echo "  wrong head: $d ($head)"; continue ;; esac
    [ "$dirty" = 0 ] || { bad=$((bad + 1)); echo "  dirty: $d"; }
  done
  for r in $(find ~/.gitlibs/_repos -name HEAD -maxdepth 5 -printf '%h\n' 2> /dev/null); do
    git -C "$r" fsck --no-dangling > /dev/null 2>&1 || { bad=$((bad + 1)); echo "  fsck: $r"; }
  done
  verdict "maven: $n gitlibs worktrees and their repositories, $bad bad" "$bad"
fi

if has cargo || has cargo-home; then
  if has cargo-home; then export CARGO_HOME=/home/penpot/.cargo-shared; fi
  n=0; bad=0
  for d in "$CARGO_HOME"/registry/src/*/*/; do
    [ -d "$d" ] || continue
    n=$((n + 1))
    [ "$(cat "$d/.cargo-ok" 2> /dev/null)" = '{"v":1}' ] || { bad=$((bad + 1)); echo "  not extracted: $d"; }
  done
  verdict "cargo: $n crates extracted, $bad incomplete" "$bad"
  # A build needs no dev-dependencies, so the check is an offline build, not a fetch.
  (cd ~/penpot/render-wasm && . ./_build_env frontend > /dev/null && cargo build --offline > /tmp/err 2>&1)
  rc=$?; [ $rc = 0 ] || grep -B2 -A4 "^error" /tmp/err | head -12 | sed 's/^/  /'
  verdict "cargo: render-wasm builds offline" "$rc"
fi

if has playwright; then
  bad=0
  for b in ~/.cache/ms-playwright/*/; do
    case $b in *.links*) continue ;; esac
    [ -f "$b/INSTALLATION_COMPLETE" ] && echo "  complete: $(basename "$b")" || { bad=$((bad + 1)); echo "  incomplete: $b"; }
  done
  verdict "playwright: browser directories, $bad incomplete" "$bad"
  bad=0
  for m in "frontend chromium firefox" "exporter chromium"; do
    set -- $m; mod=$1; shift
    out=$(cd ~/penpot/$mod && node -e '
      const pw = (() => { try { return require("playwright"); } catch (e) { return require("@playwright/test"); } })();
      (async () => { for (const n of process.argv.slice(1)) {
        const b = await pw[n].launch(); console.log(n, b.version()); await b.close(); } })()
        .catch(e => { console.log("FAIL", e.message.split("\n")[0]); process.exit(1); });' "$@" 2>&1)
    rc=$?; echo "$out" | sed "s/^/  $mod: /"
    [ $rc = 0 ] || bad=$((bad + 1))
  done
  verdict "playwright: browsers launch, $bad modules failed" "$bad"
fi

if has pnpm; then
  out=$(node -e '
    const fs = require("fs"), path = require("path");
    let n = 0, bad = 0;
    const walk = d => { for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else if (p.includes("metadata")) {
        // "pnpm-meta-v1 H I": a header of H bytes, an index of I bytes with the offset and
        // length of every version, then the versions.
        n++; try { const buf = fs.readFileSync(p); const nl = buf.indexOf(10);
          const [tag, h, i] = buf.subarray(0, nl).toString().split(" ");
          if (tag !== "pnpm-meta-v1") throw new Error("tag");
          const start = nl + 1 + +h + +i;
          JSON.parse(buf.subarray(nl + 1, nl + 1 + +h));
          const index = JSON.parse(buf.subarray(nl + 1 + +h, start));
          let end = start;
          for (const [, [, off, len]] of Object.entries(index.versions)) {
            JSON.parse(buf.subarray(start + off, start + off + len)); end = Math.max(end, start + off + len); }
          if (end !== buf.length) throw new Error("length"); }
        catch (e) { bad++; console.log("  bad: " + p + " " + e.message); } } } };
    walk(process.env.HOME + "/.cache/pnpm"); console.log(n, bad);' 2>&1)
  echo "$out" | head -5
  set -- $(echo "$out" | tail -1)
  verdict "pnpm: $1 metadata files, $2 unreadable" "$2"
fi

if has emscripten; then
  bad=0
  for a in $(find /opt/emsdk/upstream/emscripten/cache/sysroot/lib -name '*.a'); do
    /opt/emsdk/upstream/bin/llvm-ar t "$a" > /dev/null 2>&1 || { bad=$((bad + 1)); echo "  bad archive: $a"; }
  done
  verdict "emscripten: system libraries readable, $bad damaged" "$bad"
  locks=$(find /opt/emsdk/upstream/emscripten/cache -name '*.lock' -newer /opt/emsdk/emsdk 2> /dev/null | wc -l)
  echo "  lock files: $locks"
fi

if has rustup; then
  rustup show 2>&1 | sed 's/^/  /'
  bad=0
  for t in $(rustup toolchain list | awk '{print $1}'); do
    rustup run "$t" rustc --version > /dev/null 2>&1 || { bad=$((bad + 1)); echo "  rustc fails: $t"; }
    rustup component list --installed --toolchain "$t" 2>&1 | sed "s/^/  $t: /"
  done
  verdict "rustup: toolchains run, $bad broken" "$bad"
fi
