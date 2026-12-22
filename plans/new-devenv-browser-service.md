# New devenv, phase 4E: the `browser` service, its screenshot and `test e2e`

Execution plan for items 4E.2 to 4E.4 of `new-devenv.md` (section 7,
phase 4E). The design is section 5.13; the decisions are D25, D73, D74
and D75 in `decisions.md`; spikes 0.24 to 0.26 are the ground it stands
on (`measurements/2026-12-21/browser-service-spikes/`). Items 4E.1 and
4E.5, browse and `pdv browser`, are `new-devenv-browser.md`.

## Outcome

- `pdv svc ensure browser` starts a headless Chrome in the workspace's
  container: the image's Chrome for Testing, drawing Penpot's canvas in
  software, with a profile that lasts across starts. It is off by
  default, and `pdv svc status` shows its memory.
- From the host, `chrome://inspect` on `localhost:<port>` shows its tabs
  live and takes clicks; the port is the workspace's own, so two
  workspaces have two browsers.
- An agent in the container reaches it at `127.0.0.1:9222`, the address
  Penpot's shared Playwright MCP entry already names; an agent that
  `pdv agent` starts on the host gets that entry pointed at the
  workspace's port while the service runs.
- `pdv svc browser screenshot [URL]` saves a PNG under the checkout's
  `.devenv/screenshots/` and prints its path, for an agent to open.
- `pdv test e2e --grep "text editor"` runs the frontend's Playwright
  suite in the workspace, prints each failed test with its expected,
  actual and diff images, and the address of the HTML report, which
  the workspace's nginx serves with its trace viewer working in any
  browser.

## Choices this plan makes (D75)

| Question | Choice | Why |
|---|---|---|
| Which port is published? | `9223 + 10000·N` on the host's loopback, the same number inside, from a compose file of pdv's own, on every start pdv makes, like browse's relay (D73) | 9222 on the host is the developer's own Chrome, which Penpot's shared MCP entry names and the developer starts by hand: publishing ws0's browser there would fail the start while that Chrome runs. The same number on both sides keeps Chrome's WebSocket links right (spike 0.25). It fits up to ws5, the last slot. A start that needs it later would need a `--recreate` |
| Where does Chrome listen inside? | `127.0.0.1:9222`, where it always listens; a forwarder from `0.0.0.0:P` to it | Chrome ignores `--remote-debugging-address`; agents in the container find it where Penpot's MCP entry looks; the forwarder runs only while the service runs |
| What forwards? | A short Python script of pdv's (`browser-forward`), started by the service's script and stopped with it | the image has Python and no `socat` or nginx `stream` module; an image change is not needed for 15 lines (D74) |
| Which Chrome, which flags? | The newest Chrome for Testing under `~/.cache/ms-playwright/chromium-*/`, `--headless=new --remote-debugging-port=9222 --disable-dev-shm-usage --window-size=1440,900 --no-first-run --no-default-browser-check --ignore-certificate-errors-spki-list=<key of /home/selfsigned.crt>`, profile in `~/.local/share/pdv/browser` | what spikes 0.24 and 0.25 needed; the profile in the home volume keeps an agent's login across starts and recreations |
| How does the browser open the public URI? | The service's script reloads Caddy with a copy of `/home/Caddyfile` whose `localhost:3449` site also lists `localhost:<public port>`; nothing for ws0 | the application builds its websockets from the public URI (spike 0.24); the image's file is not changed, and a container restart goes back to it until the service starts again |
| How does an agent on the host get it? | `pdv agent` rewrites the Playwright entry's `--cdp-endpoint` in the files it writes (and in Codex's options) to `http://127.0.0.1:P` when the `browser` service is ready, and says which browser the agent gets | the generated files are pdv's output (D53 forbids changing Penpot's, not this); with the service down the entry stays on the developer's own Chrome, as today |
| What takes the screenshot? | A Node script of pdv's (`browser-screenshot`) with Node 22's own `WebSocket` and `fetch`, speaking CDP: with a URL, a new tab, the load, two seconds, the picture, the tab closed; without, the first page tab | no dependency on the frontend's `node_modules`, which exist only after its setup |
| Does the screenshot start the browser? | No: with the service down it exits 1 and names `pdv svc ensure browser` | the service costs 0.5–2.1 GiB and gives full control of a browser; the developer starts it (section 5.13) |
| Where does the report go? | `.devenv/run/playwright-report/` of the workspace's checkout, whichever checkout or worktree runs the tests; the JSON reporter beside it, which pdv reads | one fixed folder for nginx, independent of the checkout `pdv serve` selects; `.devenv/` is pdv's |
| How does nginx serve it? | pdv adds `location /playwright-report/ { alias /home/penpot/penpot/.devenv/run/playwright-report/; }` to the container's `nginx.conf` after its `root` line, tested with `nginx -t` and reloaded, as `backend:remote` rewrites it; only when the line is missing | the image's nginx has no include for it; the rewrite is the one pdv already does; a recreate removes it and the next `test e2e` adds it back |
| Which address is printed? | `http://localhost:<public HTTP port>/playwright-report/` (13450 for ws1) | the trace viewer's service worker needs a trusted origin: over HTTPS a browser that does not trust the certificate refuses it (spike 0.26) |
| What does `test e2e` need running? | The frontend, in either mode: `services.ensure` of `frontend` keeps the running mode. The e2e server serves `frontend/resources/public`, which both modes write | the suite mocks the backend (section 5.13); no backend needed |
| How does it run? | `run-tests` gains an `e2e` module: `./scripts/setup`, then `./scripts/e2e-lock npx playwright test --project=<P> --reporter=list,html,json`, with `PLAYWRIGHT_HTML_OUTPUT_DIR`, `PLAYWRIGHT_HTML_OPEN=never` and `PLAYWRIGHT_JSON_OUTPUT_FILE` set (Playwright 1.65's names); `--project default` unless named; `--grep` and anything after `--` passed on | Penpot's own lock and setup, as `frontend/scripts/test-e2e` does; pdv's exit statuses (`pdv test`) |

## Tasks

| # | Task | Where | Done when |
|---|---|---|---|
| S1 | The browser's port: `devenv/pdv/compose/browser.yml` (`ports: 127.0.0.1:${PDV_BROWSER_PORT}:${PDV_BROWSER_PORT}`, `PDV_BROWSER_PORT` in the environment), added to every instance call beside `browse.yml`; `Instance.browser_port`; `print_info` shows it; a running container without it gets the `--recreate` note | `compose.py`, `instance.py`, `context.py`, `ws_start.py`, `pdv/compose/` | unit tests for ws0 (9223) and ws5 (59223) |
| S2 | The parity harness accepts the port as it accepts the relay's (`{browser}` in the capture) | `scripts/devenv-parity` | `devenv-parity check --cmd pdv --ws N` passes |
| S3 | The service's scripts: `browser-start` (the key, Caddy's public port, the forwarder in the background with a trap, then `exec` Chrome) and `browser-forward`; installed with pdv's other scripts | `pdv/scripts/`, `recipes.py` | unit tests of the arguments; live: `curl 127.0.0.1:P/json/version` on the host |
| S4 | `browser` in `pdv svc`: a known service, its window `browser`, its start line, a readiness probe on `http://127.0.0.1:9222/json/version`; not in a plain start; `--services` takes it | `services.py`, `readiness.py` | unit tests of start, status and stop; live: `pdv svc ensure browser` then `pdv svc status` shows it ready with its memory; `pdv svc stop browser` leaves no Chrome and no forwarder |
| S5 | `pdv agent`: the Playwright entry on the workspace's port while the service is ready, one line saying which browser | `agents.py`, `commands/agent.py` | unit tests for each client, service up and down |
| S6 | `pdv svc browser screenshot [--ws N] [URL] [--full-page]` and its script | `commands/svc_browser_screenshot.py`, `pdv/scripts/browser-screenshot` | unit tests (service down, a URL, none); live: a picture of a Penpot file shows its shapes |
| S7 | `pdv test e2e [--ws N] [--project P] [--grep G] [--json] [-- ARGS]`: the `e2e` module of `run-tests`, the frontend ensured, the report folder, the failed tests from the JSON report with their image paths on the host, the report's address | `commands/test.py`, `pdv/scripts/run-tests` | unit tests of the arguments and of reading the JSON report; live: a passing test exits 0; one made to fail exits 1 and prints its three images |
| S8 | The report served: the nginx `location`, added when missing, tested and reloaded | `pdv/report_nginx.py` or beside `remote_backend.py` | unit tests of the rewrite (added once, kept with `backend:remote`'s); live: the printed address opens the report, its trace viewer works in a browser that does not trust the certificate |
| S9 | Docs, the skill and the suite: both READMEs, section 5.13 and phase 4E's status; the pdv skill's "Penpot in the browser" section names the service, the screenshot and `test e2e`; `scripts/devenv-system` gains a `browser` step (ensure, `/json/version` on the host's port, a screenshot of the public URI, stop) and an `e2e` step (one `--grep` that passes, the report's address answers 200 over HTTP) | | the suite's two steps pass on a free slot |

S1 and S2 go in together: they change every start, so the parity check
runs before anything else lands (AGENTS.md).

## Checks (section 7, phase 4E)

| What | How | State |
|---|---|---|
| The browser service renders Penpot | `pdv svc ensure browser`, `pdv svc browser screenshot <a file's URL>`: the picture shows the shapes, so WebGL2 works | live on ws5, 2026-12-22: a draft with a rectangle drawn in the service's browser; the screenshot shows it, with "WebGL rendering" |
| Each workspace has its own browser | two workspaces with the service: two ports, and an agent in each drives only its own | open; the ports differ by construction (`9223 + 10000·N`) |
| A headless browser can be watched | `chrome://inspect` on the workspace's port shows the page live and accepts a click | through the service on ws5: `/json/version` on the host's 59223 with links on that port, and the suite's `browser` step; `chrome://inspect` itself was seen in spike 0.25, through the same forward |
| A failed visual test can be inspected | `pdv test e2e` with a test made to fail prints a URL; the page shows expected, actual and diff, the video and the trace, in a browser that does not trust the certificate | live on ws5: exit 1, the three images, video and trace printed with host paths; the trace viewer at the printed address worked in a host Chrome with no certificate trust |
| Starts are unchanged | the parity harness passes on a slot; `./manage.sh run-devenv` never adds the file | `devenv-parity check --cmd pdv --ws 5` passes with no configuration |

## Migration and rollback

As with browse's relay (D73): a stopped workspace gets the port at its
next `pdv ws start`, which recreates the container and keeps its
volumes; a running one keeps its ports until `pdv ws start --recreate`,
and `pdv svc ensure browser` says so. The Caddy and nginx changes live
in the running container only. Going back is checking out the previous
pdv and starting with `--recreate`; the profile in the home volume and
the reports under `.devenv/run/` stay until removed by hand.

## Left for later

- Caddy's public-port site in the image's `Caddyfile`, and `socat` or
  nginx's `stream` module, with the image release (D48).
- The Playwright MCP entry for agents installed in the container: they
  reach the service at `127.0.0.1:9222`, and the skill says so; writing
  the entry into each client's configuration, as `browse install` does,
  waits for a need.
- The `render-wasm` and `ds` projects through `test e2e`: they run with
  `--project`, but their timings and memory are not measured.
- A remote workspace: `ssh -L P:localhost:P` keeps the links right,
  written up with remote control (`new-devenv-later.md`).
