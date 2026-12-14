# Spike 0.12, 2026-12-14: rootless Docker on the reference machine

Whether `ref/pdv`'s write-access grant is all rootless Docker needs, run
on a rootless daemon beside the machine's rootful one. The answer is in
`plans/new-devenv.md`, section 9.

## Setup

| | |
|---|---|
| Daemon | Docker 29.10.1 in rootless mode, `moby/moby` `contrib/dockerd-rootless.sh` at tag `docker-v29.10.1`, run by hand as the host user |
| Pieces | rootlesskit 3.4.0, slirp4netns 1.3.8 (Arch `extra`), `/etc/subuid` and `/etc/subgid`: `alotor:100000:65536` |
| Storage, cgroups | overlayfs (containerd snapshotter), `~/.local/share/docker`; cgroup v2 with cpu, memory and pids delegated |
| Socket | `unix:///run/user/1000/docker.sock` |
| Image | `penpotapp/devenv:latest` copied from the rootful daemon (`docker save \| docker load`, 2 min) |
| Rootful daemon | untouched, except its infra stopped during the runs: both publish ports 1080, 9000–9001, 10389 and 10636 |
| Container user | `penpot`, uid 1000 inside, host uid 100999 |
| Trees | ws2, a copy on `develop` at `2b9ec9ec35`; ws3, a slot linking to a git worktree of ws2 at the same commit. ws0 not run |

`manage.sh` drops `DOCKER_HOST` from its compose calls, so the runs
reached the rootless daemon through a wrapper first on `PATH`:

```sh
#!/bin/sh
DOCKER_HOST=unix:///run/user/1000/docker.sock exec /usr/bin/docker "$@"
```

`ref/pdv` at `e58008e`, from inside each tree:

```sh
PENPOT_REPO=$TREE PATH=$WRAPPER_DIR:$PATH ref/pdv/test/parity.sh --live --fast --ws N --repo $TREE
```

## Results

| Run | Result |
|---|---|
| `ref/pdv` live harness, ws2 (copy) | 8 of 9 (`ref-pdv-parity-ws2.log`) |
| `ref/pdv` live harness, ws3 (worktree) | 8 of 9 (`ref-pdv-parity-ws3.log`) |
| `scripts/devenv-parity check --ws 2`, `--cmd manage` and `--cmd pdv`, plain | ok, ok |
| `scripts/devenv-parity check --ws 2 --cmd pdv --agentic` | ok |
| the same, plain, with `DOCKER_HOST` set and no wrapper | ok (pdv with D36) |
| pdv start of ws1, no grant | `penpot` cannot write the tree; `frontend watch` and `frontend storybook` fail with `EACCES` |
| ws3 under `ref/pdv`, inside the container | `penpot` writes the tree (`user:100999:rwx`); git fails, the worktree's `.git` names a host path |

The failing check in both harness runs is the status of a cleanly
stopped instance: it expects exit 143 and `docker stop` gives 137, as on
the rootful daemon (spike 0.13).
