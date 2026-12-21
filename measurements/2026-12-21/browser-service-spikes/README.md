# 2026-12-21: spikes 0.24 to 0.26, the `browser` service and the e2e report

On ws5 (`develop` at `f308e8b4db`), started with `pdv ws start --ws 5
--services frontend:static,backend`, on the 62 GiB, 16-thread machine of
`2026-12-18`. Rootful Docker; the container's address was `172.18.0.7`,
its public URI `https://localhost:53449`. Everything below was done by
hand in that container and undone by its next recreate; nothing in the
image or in Penpot's files changed. A throwaway user,
`spike-0-24@example.com`, was made with `backend/scripts/manage.py
create-profile` in the shared database.

## 0.24: a headless Chromium in the container renders Penpot

The browser is the image's Chrome for Testing 151.0.7922.34, from
`playwright install` (`~/.cache/ms-playwright/chromium-1234/`), started
as `penpot`:

```sh
chrome --headless=new --remote-debugging-port=9222 \
  --user-data-dir=/tmp/spike-browser --no-first-run --no-default-browser-check \
  --disable-dev-shm-usage \
  --ignore-certificate-errors-spki-list=7eAn8ng/rlQHU19vmMcROSnVTXKZjJA2oyvwgRMT5dk=
```

`spike024.js` connects to it with the frontend's Playwright
(`connectOverCDP`), logs in, makes a draft through the API, opens it,
reads the WebGL2 renderer, draws a 200×160 rectangle with the `r` tool
and takes `1-headless-draws.png`: the rectangle on the wasm canvas, its
layer and its size in the design tab.

- **WebGL2 works with no GPU flag**: `ANGLE (Google, Vulkan 1.3.0
  (SwiftShader Device (Subzero)), SwiftShader driver)`, software
  rendering. No `--enable-gpu`, no `--enable-unsafe-swiftshader`, no
  virtual display.
- **`--disable-dev-shm-usage` is needed.** Without it every request of the
  first page failed with `net::ERR_INSUFFICIENT_RESOURCES` and the login
  form never appeared: the container's `/dev/shm` is Docker's default
  64 MiB, half of it in use.
- **The public URI has to answer inside the container.** At
  `https://localhost:3449` the application loads, but it builds its
  websockets from the public URI (`wss://localhost:53449/...`), which
  fail inside the container (shadow-cljs's relay showed "Reconnecting").
  With Caddy also listening on `localhost:53449` (one site address added,
  `caddy reload` of a copy of `/home/Caddyfile`), the same run had no
  console error. Section 5.13's detail 2.
- **The certificate key flag works headless**: no warning, and no
  `--ignore-certificate-errors`.
- Times: login page 2.5 s after the tab opened, the dashboard 2.3 s
  later, the workspace ready 8.5 s after the file was made.

Memory, the proportional set size (PSS) of every Chrome process (RSS
counts shared pages once per process):

| State | PSS | RSS | Processes |
|---|---|---|---|
| Started, no page | 0.50 GiB | 1.51 GiB | 15 |
| One Penpot file open | 2.09 GiB | 3.25 GiB | 16 |
| 20 s after the tab closed | 1.37 GiB | 2.33 GiB | 14 |
| Later, before the next run | 0.50 GiB | 1.51 GiB | 15 |

A first measurement read 3.5–4.3 GiB: it counted a tab left on the
login page by the failed run, and listed each process twice. The table
is from a fresh profile, one tab, processes listed once.

## 0.25: the debugging port from the host

- Chrome 151 ignores `--remote-debugging-address=0.0.0.0` (tried on a
  second instance on 9230): it still listens on `127.0.0.1`, which a
  published port cannot reach.
- A plain TCP forwarder in the container is enough: `fwd.py`, 15 lines
  of Python asyncio, listening on `0.0.0.0:59222` (`9222 + 10000·5`, the
  plan's per-workspace port) and connecting to `127.0.0.1:9222`. On the
  host, `socat TCP-LISTEN:59222,bind=127.0.0.1,fork TCP:172.18.0.7:59222`
  stood in for a published port without recreating the container.
- The `Host` header needs no rewrite. Chrome accepts `localhost:59222`
  and `127.0.0.1:59222` and builds its WebSocket links from them
  (`ws://localhost:59222/devtools/browser/...`), right on the host when
  the published port has the same number; it refuses a host name
  (`penpot-devenv-ws5-main:59222`: "Host header is specified and is not
  an IP address or localhost").
- nginx cannot do the forward without an image change: the image's
  nginx (1.26.3) is built with `--with-stream=dynamic`, but the module
  is not installed. A `location` in Penpot's server block would put the
  port on the public, all-interfaces address.
- `spike025.py`, on the host, with nothing but the published port: it
  opened a tab (`/json/new`), received 224 screencast frames in 12 s
  (`Page.startScreencast`, what `chrome://inspect`'s live view uses),
  and a double click (`Input.dispatchMouseEvent`) reached the page: it
  landed on the onboarding dialog and selected its first word
  (`2-driven-from-host.png`).
- `chrome://inspect` in the developer's Chrome, with `localhost:59222`
  added under Configure: the tab was listed, **inspect** showed it live,
  and a click on an answer of the onboarding dialog reached the page
  (read back over CDP: `work` checked). The dialog's **Next** was out of
  reach: a tab of a headless Chrome started with no size has a 780×437
  page, too small for Penpot. The service gives the browser a window
  size (`--window-size=1440,900`).

## 0.26: the HTML report under a sub-path

One real visual test of the `default` project,
`text-editor.spec.js:230`, run with the frontend's own configuration and
its e2e server through a throwaway config (deleted after) that adds the
HTML reporter and points the snapshots at a copy in `/tmp/spike026/`,
where the expected image was a solid blue 1920×1080 PNG. The test
failed with "2072650 pixels (ratio 1.00 of all image pixels) are
different"; the run wrote expected, actual and diff images, a video and
a trace; the report was 5.5 MB.

nginx served it with one line in the throwaway container's
`/etc/nginx/nginx.conf`, after the server's `root`:

```nginx
location /playwright-report/ { alias /tmp/spike026/playwright-report/; }
```

There is no Content-Security-Policy in the devenv's headers, so the
report's inline script runs. Every file answered 200 with its type; the
video answered a range request with 206.

`spike026.js`, in the container's headless Chrome (which trusts the
certificate): the report's index listed the failed test; its page showed
the Diff, Actual, Expected, Side by side and Slider views
(`3-report-failed-test.png`); the video loaded (13.7 s); **View Trace**
opened `/playwright-report/trace/index.html?trace=...`, whose service
worker registered with scope `/playwright-report/trace/` and replayed
the test (`4-report-trace-viewer.png`). No request failed and no console
error.

`spike026host.py`, a fresh headless Chrome on the host with no
certificate flag:

- `http://localhost:53450/playwright-report/trace/...` (Caddy's plain
  HTTP port 3450, already published): the service worker registered, the
  trace loaded. `localhost` is a secure context over HTTP.
- `https://localhost:53449/...` with certificate errors ignored through
  CDP, as after a click on Proceed: `SecurityError: Failed to register
  a ServiceWorker ... An SSL certificate error occurred`, and an empty
  trace viewer.

A side finding for Penpot's tests: the two first attempts used another
snapshot of the same spec (`letter-spacing` for `font-size`), then one of
another spec, as the expected image; both passed. The test compares the
whole 1920×1080 canvas with `maxDiffPixelRatio: 0.001`, about 2,070
pixels, more than the area this text covers.

## Files

| File | What |
|---|---|
| `spike024.js` | 0.24: log in, make a draft, open it, read WebGL, draw, screenshot (`HOLD=ms` keeps the tab open for a measurement) |
| `fwd.py` | 0.25: the TCP forwarder run in the container |
| `spike025.py` | 0.25: from the host over CDP: a tab, a screencast, a double click, a screenshot |
| `spike026.js` | 0.26: the report and its trace viewer in the container's browser |
| `spike026host.py` | 0.26: the trace viewer in a host Chrome, over HTTP and over HTTPS without trust |
| `1-headless-draws.png`, `2-driven-from-host.png`, `3-report-failed-test.png`, `4-report-trace-viewer.png` | The screenshots |
