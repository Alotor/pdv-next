# 2026-12-21: spike 0.33, browse in the container driving Penpot in the developer's browser

On ws5 (`develop` at `f308e8b4db`), started with `pdv ws start --ws 5
--services frontend:static,backend`, on the 62 GiB machine of
`2026-12-18`. Rootful Docker; the container's address was `172.18.0.7`.
Chrome on the host, with the browse extension from the Chrome Web Store.

## What was run

browse 0.5.1 (stable) went into the container as `penpot`, with the
install script's `--no-setup`, which puts the binary in
`~/.local/bin/browse` and writes no agent configuration. Then, in the
container:

```sh
browse set hostname 0.0.0.0      # the extension link on every interface; restarts the relay
browse update --mode off         # D25: a pinned version, updates off
OPENCODE_BROWSER_PORT=20005 browse restart
browse pair                      # a one-time code for the extension
```

The publish on loopback was done by hand on the host, without
recreating the container:

```sh
socat TCP-LISTEN:20005,bind=127.0.0.1,reuseaddr,fork TCP:172.18.0.7:20005
```

The agent's side was browse's CLI (`browse navigate`, `snapshot`,
`click`, `drag`, `handoff`, `screenshot`) run in the container. It calls
the same relay and the same tools as `browse mcp`, the MCP server an
agent starts; no agent configuration was written and no model was
involved.

A second relay ran in the same container, with its own state
(`HOME=/tmp/relay-b`) and `OPENCODE_BROWSER_PORT=20006`, published the
same way, to stand for a second workspace: to the extension a relay is
an address and a key, whichever container it is in.

## What was seen

| Step | Result |
|---|---|
| Relay on 19988 in the container, published as `localhost:20005` | pairing refused, `extension.rejected reason="wrong pairing code"` (`relay-a.log`). The handshake's proofs include the port: the relay signs with its own, the extension with the one it dialled |
| Relay pinned to 20005, published as `localhost:20005` | paired at once, `extension.connected browser=chrome-dusk` |
| Open `https://localhost:53449` in a profile that had used Penpot before | 200, the dashboard, logged in already |
| Open `https://127.0.0.1:53449` | `ERR_SSL_PROTOCOL_ERROR`: the workspace's web server serves `localhost` only |
| Create a draft and draw with `browse drag`, default 10 steps | Penpot took it as a click: a 100 × 100 rectangle where the drag started (`1-drag-10-steps.png`) |
| The same drag with `steps: 40` | the 180 × 160 rectangle asked for (`2-drag-40-steps.png`) |
| The canvas | Penpot's wasm renderer (`canvas#render`, "WebGL rendering"): the shapes are in every screenshot |
| Log out in the agent's tab, `browse handoff` | the card showed on Penpot's login page; logged in, clicked Continue: `outcome: continued` after 37 s, the agent back on the dashboard |
| Reopen the file | both rectangles there: the edits were saved |
| The same profile paired with the second relay (20006) | the first relay lost it: `extension.close reason="1000 Pairing changed"`, its agent tab detached. One profile follows one relay |
| A new Chrome profile paired with the first relay | both relays connected at once, `chrome-dusk-2` on 20005 and `chrome-dusk` on 20006 |
| Open `https://localhost:53449` in the new profile | `ERR_CERT_AUTHORITY_INVALID`: Chrome does not trust the workspace's certificate. A tab opened by `navigate` is closed on the error; a tab opened first with `tabs new` stays on Chrome's "Privacy error" page, which browse cannot attach to (`tab.unattachable`) |
| `browse handoff` on that tab | the person clicked Advanced, Proceed; the card appeared once Penpot loaded; then a second hand-off for the login |
| Both relays draw in the same file at once, one per profile | both rectangles drawn; Penpot shows two people in the file (`3-relay-a-fresh-profile.png`, `4-relay-b-old-profile.png`) |

## Files

| File | What it is |
|---|---|
| `relay-a.log` | the first relay's log, `~/.local/state/browse/logs/relay.log` in the container |
| `relay-b.log` | the second relay's log |
| `1-drag-10-steps.png` … `4-relay-b-old-profile.png` | screenshots taken by browse, in the order above |

The draft the spike made is "New File 7" in the shared database's
Drafts, with four rectangles.
