# New devenv, phase 4E: browse for agents in the container, and `pdv browser`

Execution plan for items 4E.1 and 4E.5 of `new-devenv.md` (section 7,
phase 4E). The design is section 5.13; the decisions are D25, D65, D72
and D73 in `decisions.md`; spike 0.33 is the ground it stands on
(`measurements/2026-12-21/browse-spike/`). Items 4E.2 to 4E.4, the
headless `browser` service, its screenshot and `test e2e`, wait for
spikes 0.24 to 0.26 and get their own plan.

## Outcome

- `pdv browser --ws N` opens the developer's Chrome with a folder of
  pdv's own for the workspace. The first time, the developer clicks
  **Add to Chrome** once and nothing else: pdv pairs the extension with
  the workspace's relay by link. Later runs open the workspace's Penpot
  in that window.
- An agent the developer runs in the container (opencode, Claude Code,
  Codex, installed in the home volume) has browse among its MCP servers,
  on the workspace's relay, and drives Penpot in that window: tabs of
  its own, screenshots, hand-offs for a login.
- Two workspaces do this at the same moment, each in its own window.
- A skill tells an agent how to run a pull request's user-level test
  suite with browse.
- Nothing changes for an agent on the host: it uses a browse installed
  on the host, paired with the developer's own profile (section 5.13).

## Choices this plan makes (D73)

| Question | Choice | Why |
|---|---|---|
| Is the relay's port published on every start, or on request? | Every start pdv makes, like the nREPL (item 1.32): `127.0.0.1:P:P` with `P = 19990 + N`, from a compose file of pdv's own | it costs nothing until used; a workspace that needs it later would need a `--recreate`; manage.sh's starts are unchanged, and the parity harness learns it as one more thing pdv adds |
| When is browse installed in the container? | By `pdv browser`, the first time it runs for a workspace, into the home volume (`~/.local/bin/browse`), at the version pdv pins; in the image with the image release (D48) | a start stays free of downloads; only workspaces that use it pay; the home volume keeps it across starts and recreations |
| How is it installed? | browse's install script with `--version V --no-setup --no-modify-path`, which checks the binary against npm's published SHA-512 | browse's own path, pinned and checked; `--no-setup` writes no agent configuration |
| Where does the port come from in the container? | The compose file sets `OPENCODE_BROWSER_PORT=P` and `OPENCODE_BROWSER_AUTO_UPDATE=off` in the container's environment | every process started in the container, an agent's `browse mcp` included, inherits them; nothing written in a configuration can drift from the published port |
| How does an agent in the container get browse's MCP entry? | `pdv browser` runs `browse install -a <clients found in the container> --no-open --no-wait` as `penpot`: the user-level configuration of each client in the home volume. A client whose configuration is the developer's own folder mounted from the host (`[container] opencode_config`) is left out, with a note that prints the entry | browse's own writer, which keeps each file's format and comments; Penpot's `.devenv/shared` and `.devenv/templates` serve the host too, where the entry would start the host's browse on the container's port, and they are Penpot's files (D53) |
| Where is the Chrome folder? | `browser/wsN` beside the workspaces folder (`~/.local/share/penpot-devenv/browser/wsN`) | pdv's data, next to the rest of it; removed by hand, like a slot's folder (D71) |
| Which browsers? | Google Chrome, then Chromium, found on the `PATH` (`google-chrome`, `google-chrome-stable`, `chromium`, `chromium-browser`) or at the macOS application path; `--chrome EXE` names another Chromium-family one | the extension is Chromium's; Firefox's support is in beta |
| How is the certificate handled? | B5 tries `--ignore-certificate-errors-spki-list` with the key of the image's certificate (`/home/selfsigned.crt`, which Caddy serves, from `docker/devenv/files/` in Penpot; valid to 2036), which Chrome honours only with a user data folder of its own. If Chrome takes it, the window opens Penpot with no warning; if not, the first visit is a hand-off (D72) | the flag trusts that one key in that one folder, not every certificate; the developer's other profiles are untouched |

## Tasks

| # | Task | Where | Done when |
|---|---|---|---|
| B1 | The relay's port and environment: `devenv/pdv/compose/browse.yml`, a file of pdv's own (`ports: 127.0.0.1:${PDV_BROWSE_PORT}:${PDV_BROWSE_PORT}`; `OPENCODE_BROWSER_PORT`, `OPENCODE_BROWSER_AUTO_UPDATE=off`), added to every instance call; `Instance.browse_port`; `print_info` shows it | `compose.py`, `instance.py`, `context.py`, `ws_start.py`, `pdv/compose/` | unit tests: the compose call carries the file and the port for ws0 and ws5; a running container without the port gets one line naming `--recreate`, and the start goes on |
| B2 | The parity harness accepts the browse overlay as it accepts the nREPL's (`PDV_ADDS`); the recordings stay manage.sh's | `scripts/devenv-parity` | `scripts/devenv-parity check --cmd pdv --ws N` passes with the overlay, and `--cmd manage.sh` passes unchanged |
| B3 | browse in the workspace: a pinned `BROWSE_VERSION`; install when absent or at another version, through the install script with `--version --no-setup --no-modify-path`; then `browse set hostname 0.0.0.0` and `browse update --mode off`, as `penpot`, through the container | `pdv/browse.py` | unit tests of the commands it runs and of the version check; live: a second run installs nothing |
| B4 | The agents' MCP entry: `browse install -a <clients>` as `penpot` for the clients on the container's `PATH`; the host-mounted opencode folder left out, with the entry printed | `pdv/browse.py` | unit tests: which clients are named, and the mounted folder left out; live: `claude mcp list` in the container shows `browse` |
| B5 | `pdv browser [--ws N] [--chrome EXE]`: refuses a workspace that is down; runs B3 and B4; finds Chrome; starts it detached with `--user-data-dir=<folder>`, `--no-first-run` and, when it works, the certificate flag; with no extension in the folder, opens its Web Store page and waits (up to 10 minutes) for the folder to have it; with no browser paired (`browse pair --list`), runs `browse pair` in the container, reads the code, opens `chrome-extension://<id>/welcome.html#code=<code>&port=<P>` and waits for `Paired`; then opens the workspace's URI | `commands/browser.py`, `pdv/browse.py` | unit tests for each branch (no Chrome, workspace down, no extension, not paired, paired); live: the "browser is one command" check |
| B6 | The certificate flag: the SHA-256 of the public key of `/home/selfsigned.crt`, the certificate Caddy serves, computed by the container's `openssl`, passed to Chrome | `pdv/browse.py` | live: a new folder opens `https://localhost:<port>` with no warning, and another site's bad certificate still warns. If Chrome ignores the flag, B5 drops it and the skill keeps the hand-off |
| B7 | The skill for pull-request tests: open tabs in a group named after the task, hand over logins and warnings, draw with drags of 40 steps, a screenshot per failure, a pass or fail per case; a second skill in pdv's plugin, and its text under `pdv help agents` | `pdv/agents/skills/pr-tests/SKILL.md`, `skill.py`, `cli.py` | the skill test also checks it names only real commands and flags; Claude lists `pdv:pr-tests` |
| B8 | `pdv ws status` shows the relay's port and whether a browser is paired | `ws_status.py` | unit tests |
| B9 | Docs and the suite: both READMEs, section 5.13, phase 4E's status; `scripts/devenv-system` gains a `browse` step: the port is published, `/version` answers on the host's loopback after B3, the container's environment has the port | | the suite's `browse` step passes on a free slot |

B1 and B2 come first and go in together: they change every start, so
the parity check runs before anything else lands (AGENTS.md).

## Checks (section 7, phase 4E)

| What | How | State |
|---|---|---|
| The browser is one command | `pdv browser --ws 1` on a machine that never ran it: after one click on **Add to Chrome**, ws1's relay lists the browser as connected with nothing typed; a second run opens ws1's Penpot in the same window and asks for nothing; the developer's own Chrome profiles are unchanged | live on ws5, 2026-12-21: one click, `paired`, Penpot opened; the second run printed one line and opened Penpot |
| A fresh profile gets past the certificate | with B6 working, the new window opens Penpot with no warning; without it, the agent's first tab stops on Chrome's warning, the agent hands it over, and after Proceed and a login it goes on | B6 works on Chrome 159: headless, ws5 loaded with the flag and failed without it, badssl.com's self-signed certificate still failed with it; in the window, browse opened ws5's login page with status 200 |
| An agent in the container drives your browser | opencode in ws1, through `pdv browser --ws 1`'s window: it opens ws1's Penpot in a background tab, logs in after you take over and hand the tab back, opens a file and edits a shape; the screenshot shows the shapes | browse's tools from the container, in that window, as in spike 0.33; `claude mcp list` in ws5 shows browse. Open: an agent session in the container, which needs the agent's credentials there |
| A suite runs end to end | given a short user-level test suite for a pull request, the agent runs every case with the B7 skill and reports each as passed or failed, with a screenshot for each failure | open; Claude lists `pdv:pr-tests` |
| Two workspaces keep their tabs apart | agents in ws1 and ws2, each in its own window from `pdv browser`, each drives only the tabs it opened; both work at the same moment | spike 0.33 showed two profiles on two relays at once; through `pdv browser`, open |
| Starts are unchanged | the parity harness passes on a slot, and `./manage.sh run-devenv` gives the same container as before | `devenv-parity check --cmd pdv --ws 5` passes with no configuration; manage.sh never adds the file |

## Migration and rollback

A stopped workspace gets the port at its next `pdv ws start`: compose
sees the new configuration and recreates the container, keeping its
volumes. A running one keeps its ports until `pdv ws start --recreate`;
`pdv browser` says so. manage.sh's starts never add the file. browse
lives in the home volume and the Chrome folder beside the workspaces;
going back is checking out the previous pdv and starting with
`--recreate`, which drops the published port. The binary and the pairing
stay in the home volume, and the Chrome folder beside the workspaces,
until removed by hand.

## Left for later

- browse in the image at the pinned version, with the image release
  (D48); B3 then checks the version and installs nothing.
- Firefox, through browse's WebExtension or WebDriver BiDi, once browse
  calls it stable.
- Windows and WSL: Chrome runs on Windows there, and the folder and the
  pairing link cross the boundary; not tried.
- A remote workspace (`ssh -L` for the relay's port, or Tailscale):
  the port is the same on both ends, so `ssh -L P:localhost:P` keeps
  the pairing proof; written up with remote control
  (`new-devenv-later.md`).
- Items 4E.2 to 4E.4, after spikes 0.24 to 0.26.
