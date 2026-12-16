#!/usr/bin/env bash
# Spike 0.8: can several workspaces share one cache volume at the same moment?
#
# Two devenv containers, each with its own fresh tree and home, mount one
# volume by subpath at every cache path, and run a start's installs and builds
# at once. A third container, with no network, then checks what they left.
#
#   spike.sh prepare             clone the two trees, create and seed the volumes
#   spike.sh up                  start containers a and b
#   spike.sh race RUN            a and b run a start's installs and builds at once
#   spike.sh check RUN [PARTS]   offline integrity checks of the shared cache
#   spike.sh repeat KIND N       N targeted races of one cache, each checked
#   spike.sh warm RUN            one container, cleaned tree, warm cache
#   spike.sh down                remove the containers, volumes and trees
#
# KIND and PARTS: maven, cargo, playwright, pnpm, emscripten, rustup.
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
IMG=penpotapp/devenv:latest
SRC=/home/alotor/projects/pdv-next/ref/penpot
BRANCH=alotor-pdv-changes
TREES=$HOME/.penpot/spike-0.8
CACHE=pdv_spike08_cache
P=pdv-spike08
ALL_PARTS="maven cargo playwright pnpm emscripten rustup"

# Subpath in the shared volume, then the path it is mounted at.
SHARED=(
  m2:/home/penpot/.m2
  gitlibs:/home/penpot/.gitlibs
  cargo-registry:/home/penpot/.cargo/registry
  cargo-git:/home/penpot/.cargo/git
  cargo-home:/home/penpot/.cargo-shared
  playwright:/home/penpot/.cache/ms-playwright
  pnpm-cache:/home/penpot/.cache/pnpm
  pnpm-home:/home/penpot/.local/share/pnpm
  npm:/home/penpot/.npm
  emscripten:/opt/emsdk/upstream/emscripten/cache
  rustup:/opt/rustup
)

now() { date +%s.%N; }
sub() { awk "BEGIN { printf \"%.1f\", $1 - $2 }"; }

# Runs a root shell with the whole cache volume at /cache.
admin() {
  docker run --rm -u 0 --entrypoint bash --mount "type=volume,src=$CACHE,dst=/cache" "$IMG" -c "$1"
}

# Seeds the subpaths: emscripten and rustup from the image, the rest empty;
# emscripten-empty is the emscripten subpath, left empty. Each is emptied in
# place, since running containers stay mounted on it.
seed() {
  local parts=" $* " dirs=${*//-empty/}
  admin "set -e; cd /cache
    for s in $dirs; do mkdir -p \"/cache/\$s\"; find \"/cache/\$s\" -mindepth 1 -delete; done
    case '$parts' in *' emscripten '*) cp -a /opt/emsdk/upstream/emscripten/cache/. emscripten/ ;; esac
    case '$parts' in *' rustup '*) cp -a /opt/rustup/. rustup/ ;; esac
    case '$parts' in *' cargo-home '*) cp -a /opt/cargo/bin /opt/cargo/env cargo-home/ ;; esac
    chown -R 1000:1000 /cache"
}

# Starts container NAME on TREE, with its own home, on network NET.
container() {
  local x=$1 tree=$2 net=$3 m=() s
  for s in "${SHARED[@]}"; do
    m+=(--mount "type=volume,src=$CACHE,dst=${s#*:},volume-subpath=${s%%:*}")
  done
  docker rm -f "$P-$x" >/dev/null 2>&1
  docker volume rm "pdv_spike08_home_$x" >/dev/null 2>&1
  docker run -d --name "$P-$x" --network "$net" \
    --mount "type=volume,src=pdv_spike08_home_$x,dst=/home/penpot" \
    --mount "type=bind,src=$tree,dst=/home/penpot/penpot" \
    "${m[@]}" -e PENPOT_DEVENV=true -e JAVA_OPTS=-Xmx1152m -e SHADOW_SERVER_URL=http://localhost:3449 \
    "$IMG" sleep infinity >/dev/null || return 1
  # The entrypoint copies the shell setup and the cargo home before sleep runs.
  for _ in $(seq 1 60); do
    docker exec "$P-$x" test -f /home/penpot/.cargo/bin/cargo 2>/dev/null && return 0
    sleep 1
  done
  echo "container $x did not come up" >&2; return 1
}

# Runs CMD as penpot in DIR of container X, with the devenv's shell setup.
ex() {
  local x=$1 dir=$2; shift 2
  docker exec -u penpot -w "/home/penpot/penpot/$dir" "$P-$x" bash -ic "$*" 2>&1 | grep -v "no job control\|cannot set terminal process group"
  return "${PIPESTATUS[0]}"
}

# Runs one timed step and appends it to RUN's steps.csv.
step() {
  local run=$1 x=$2 name=$3 dir=$4 cmd=$5 t0 t1 rc
  t0=$(now)
  ex "$x" "$dir" "$cmd" > "$HERE/$run/$x-$name.log" 2>&1; rc=$?
  t1=$(now)
  echo "$x,$name,$rc,$(sub "$t0" "$T0"),$(sub "$t1" "$t0")" >> "$HERE/$run/steps.csv"
}

# What a start installs and builds: the setups in order, then the windows at once.
start_of() {
  local run=$1 x=$2
  step "$run" "$x" fe-setup frontend ./scripts/setup
  step "$run" "$x" ex-setup exporter ./scripts/setup
  step "$run" "$x" fe-build frontend 'pnpm run build:wasm && clojure -M:dev:shadow-cljs compile main' &
  step "$run" "$x" ex-build exporter 'pnpm run build:wasm && clojure -M:dev:shadow-cljs compile main' &
  step "$run" "$x" be-deps backend 'clojure -P -M:dev' &
  wait
}

new_run() {
  mkdir -p "$HERE/$1"
  echo "container,step,rc,start_s,secs" > "$HERE/$1/steps.csv"
  T0=$(now)
}

cache_sizes() {
  admin "cd /cache && du -sh * | sort -k2" > "$HERE/$1/cache-du.txt"
}

check() {
  local run=$1; shift
  local parts=${*:-$ALL_PARTS}
  mkdir -p "$HERE/$run"
  container c "$TREES/a" none || return 1
  local script
  script="PARTS='$parts'; $(cat "$HERE/check.sh")"
  case " $parts " in *" emscripten "*) script+=$'\n'"( $(cat "$HERE/em-test.sh") )" ;; esac
  ex c . "$script" > "$HERE/$run/check.txt" 2>&1
  docker rm -f "$P-c" >/dev/null
  grep -E "^(OK|FAIL)" "$HERE/$run/check.txt"
}

# One targeted race of KIND in a and b, with what it needs wiped first.
race_kind() {
  local run=$1 kind=$2 x
  case $kind in
    maven)
      seed m2 gitlibs
      for x in a b; do rm -rf "$TREES/$x"/{backend,frontend,exporter,common}/.cpcache; done
      for x in a b; do
        step "$run" "$x" be-deps backend 'clojure -Sforce -P -M:dev' &
        step "$run" "$x" fe-deps frontend 'clojure -Sforce -P -M:dev:shadow-cljs' &
        step "$run" "$x" ex-deps exporter 'clojure -Sforce -P -M:dev:shadow-cljs' &
      done ;;
    cargo)
      seed cargo-registry cargo-git
      for x in a b; do
        step "$run" "$x" fetch render-wasm 'cargo fetch' &
      done ;;
    cargo-home)
      seed cargo-home
      for x in a b; do
        step "$run" "$x" fetch render-wasm 'export CARGO_HOME=/home/penpot/.cargo-shared; cargo fetch' &
      done ;;
    emscripten-empty)
      seed emscripten-empty
      for x in a b; do
        step "$run" "$x" link . "$(cat "$HERE/em-test.sh")" &
      done ;;
    playwright)
      seed playwright
      for x in a b; do
        step "$run" "$x" install frontend 'pnpm exec playwright install chromium firefox && cd ../exporter && pnpm exec playwright install chromium' &
      done ;;
    emscripten)
      seed emscripten
      for x in a b; do
        step "$run" "$x" link . "$(cat "$HERE/em-test.sh")" &
      done ;;
    rustup)
      for x in a b; do
        step "$run" "$x" install . 'rustup toolchain install 1.98.0 --profile minimal --target wasm32-unknown-emscripten --component clippy,rustfmt' &
      done ;;
  esac
  wait
}

case ${1:-} in
  prepare)
    mkdir -p "$TREES"
    for x in a b; do
      [ -d "$TREES/$x" ] || git clone -q --local -b "$BRANCH" "$SRC" "$TREES/$x"
    done
    docker volume create "$CACHE" >/dev/null
    seed m2 gitlibs cargo-registry cargo-git cargo-home playwright pnpm-cache pnpm-home npm emscripten rustup
    git -C "$SRC" rev-parse --short HEAD > "$HERE/commit.txt" ;;
  up)
    container a "$TREES/a" bridge && container b "$TREES/b" bridge ;;
  race)
    new_run "$2"
    start_of "$2" a & start_of "$2" b & wait
    cache_sizes "$2" ;;
  check)
    shift; check "$@" ;;
  repeat)
    kind=$2
    for i in $(seq "${4:-1}" $(( ${4:-1} + $3 - 1 ))); do
      run="repeat-$kind-$i"
      new_run "$run"
      race_kind "$run" "$kind"
      check "$run" "${kind%-empty}"
      if [ "$kind" = rustup ]; then ex a . 'rustup toolchain uninstall 1.98.0' > /dev/null 2>&1; fi
    done ;;
  warm)
    run=$2
    docker rm -f "$P-a" "$P-b" >/dev/null 2>&1
    git -C "$TREES/a" clean -fdxq
    container a "$TREES/a" bridge || exit 1
    new_run "$run"
    start_of "$run" a
    cache_sizes "$run" ;;
  down)
    docker rm -f "$P-a" "$P-b" "$P-c" >/dev/null 2>&1
    docker volume rm "$CACHE" pdv_spike08_home_a pdv_spike08_home_b pdv_spike08_home_c >/dev/null 2>&1
    rm -rf "$TREES" ;;
  *)
    sed -n '2,17p' "$0"; exit 2 ;;
esac
