# Spike 0.30: does a `penpotFlags` change in `config.js` take effect with a reload?

Date: 2026-12-22. Workspace ws5, its copy at `f308e8b4db` (develop),
started with `--services frontend:static,backend,browser` (and `mcp`, from
the developer's `enable-mcp`). The page was driven through the `browser`
service with Playwright's `connectOverCDP`, from inside the container.

**Answer: yes for the page, and the worker never reads the file.** A
reload is enough for everything the page decides. The web worker does
not load `config.js` at all, so a flag read in worker code stays at
Penpot's default whatever the line says.

## What was done

`spike030.js` logs in, opens the dashboard and reads, in the page and in
each of its workers, the parsed flag set `app.config/flags`:
`dashboard-templates-section`, `render-wasm-dpr` (read by
`app.render-wasm.api`, which the worker loads) and `mcp`. It also fetches
`/js/config.js` to read its `Cache-Control`. `reload030.js` keeps one
tab open, rewrites `config.js` under it, reads the flags, reloads with
`page.reload()`, reads them again, then puts the file back and reloads.

The changed line:

```js
var penpotFlags = "enable-mcp disable-dashboard-templates-section disable-render-wasm-dpr";
```

## Results

| | `penpotFlags` | templates section | `render-wasm-dpr` | `mcp` | flags parsed |
|---|---|---|---|---|---|
| page, before (`enable-mcp`) | `enable-mcp` | on, shown | on | on | 37 |
| worker, before | undefined | on | on | **off** | 36 |
| page, open tab after the file changed, no reload | `enable-mcp` | on | on | on | |
| page, after a reload | the new line | **off**, not shown | **off** | on | 35 |
| worker, after a reload | undefined | on | **on** | off | 36 |
| page and worker, file restored and reloaded | as before | | | | |

- `/js/config.js` is served with `Cache-Control: no-store` by the
  image's nginx (`location ~* \.(js|css|wasm)$`), so a reload always
  fetches it, and a fresh tab gets it too. A tab left open keeps its
  flags until it is reloaded: Penpot parses them once, when `app.config`
  loads.
- The worker (`/js/worker/main.js`) imports only `render.js`
  (`:prepend-js` in `shadow-cljs.edn`); `app.main.worker/init!` sends it
  the public URI, the build date and the version, not the flags. Its
  `app.config/flags` is Penpot's `flags/default` plus the devenv's
  defaults, and `enable-mcp` was already missing from it before any
  change.
- The screenshots `spike030-before.png` and `spike030-after.png` show the
  dashboard with and without the templates section.

## Which flags the worker gets wrong

Of the 440 namespaces in ws5's worker build (`js/worker/cljs-runtime/`),
three places read `cf/flags`:

| Flag | Where | What the worker does with it |
|---|---|---|
| `google-fonts-provider` | `app.main.fonts` | loads the Google fonts list when on |
| `render-wasm-dpr` | `app.render-wasm.api` (`use-dpr?`) | the device pixel ratio of what the worker renders |
| `render-wasm-info` | `app.render-wasm.api` | the renderer's info output |

All three are on in Penpot's defaults, so turning one off in `config.js`
changes the page and not the worker's thumbnails and exports. This is
Penpot's behaviour, not the devenv's: the production image writes the
same `config.js`, and its worker does not read it either. pdv cannot fix
it; the fix is Penpot's (send the flags in `:configure`, or
`importScripts` the file).

## What it means for 4B

- Writing `config.js` and asking for a reload is enough for the
  frontend: no restart of the watch or of nginx.
- `pdv svc ensure mcp`, and any change of the `flags` key, needs a
  reload of open tabs; pdv says so.
- The three worker flags are documented as Penpot's limit.

The backend reads `PENPOT_FLAGS` once, at start (`app.config/flags`, a
`defonce`), so it needs a restart; that was the design already
(section 5.3) and was not part of the question.
