# New devenv: MCP gateway (separate proposal)

A proposal split out of `new-devenv.md`, which keeps the research, the
design and the roadmap of the devenv itself. Section numbers below
refer to that document unless they are in this one.

## 1. Status and when to pick it up

**Not on the roadmap.** The devenv roadmap ends with
`pdv agent <client> --ws N`, and `--ws new` with a `[y/N]`
question in the developer's terminal (`new-devenv.md`, section 5.8).
Agents call `pdv svc` and `pdv test` over the shell,
guided by a skill. This proposal is picked up only if that proves not
to be enough: when starting an agent before choosing a workspace
justifies maintaining a gateway across four clients.

**What deferring it buys the devenv.** The gateway is the only part of
the devenv that needs an MCP SDK, so it is the only reason the devenv
CLI would need `uv`, a lockfile and third-party packages on the host
(`new-devenv.md`, section 5.2). Without it the CLI can stay
dependency-free.

**If it is picked up**

- **Build it in `mcp/`**, on the official TypeScript SDK the Penpot MCP
  server already uses as a server and as a client. Then the devenv CLI
  still needs no packages, whatever its language.
- **Expose only what the CLI already does.** A gateway tool appears
  only when the CLI operation behind it has shipped. `workspace_start`
  takes no `branch` or `database` parameter until `pdv ws start --branch`
  and `--db` exist.
- **Open issues found in review**, to answer in the design before any
  code:
  - A tool call that blocks for minutes waiting for an approval trips
    the usual MCP client timeouts (60–120 s). The likely answer is the
    one spike 0.19 names: return "pending" at once and let the agent
    ask again.
  - Requests need an expiry, deduplication (one open request per agent
    and target), removal when the agent that filed them is gone, and a
    notification path that does not assume waybar.
  - The host Playwright MCP process (section 2, "Where Playwright MCP
    runs") needs a PID file, a stop on `pdv ws stop` and `pdv ws drop`,
    and an authentication token: on the bridge address, every container
    on `penpot_shared` can drive the developer's browser.
  - Every existing `mcp__penpot__*` permission rule in the clients'
    settings changes name once (section 2, "Risks").
  - Any lock (slot reservation, request files) uses `flock` on a
    dedicated lock file, released by the kernel when the holder dies;
    request files are written to a temporary name and renamed.

## 2. Design

**The problem.** Today the workspace comes first: `pdv ws start --agentic
--ws N`, then `pdv agent <client> --ws N`, which writes an MCP
configuration with that workspace's ports (Penpot MCP, Serena, the
browser's debugging port). The agent connects to them when it starts. The
wanted order is the reverse: start the agent, and let it decide that it
needs a workspace and which one. But then the ports are unknown when the
agent starts, and a client does not pick up new servers on its own. Claude
Code tries an unreachable HTTP server three times at start and then marks
it failed until someone reconnects it by hand.

**The idea.** Give the agent one MCP server whose address never changes: a
gateway. It is a small local process the agent starts itself, over stdio,
from a configuration that is the same for every workspace:

```json
{
  "mcpServers": {
    "devenv": { "command": "pdv", "args": ["mcp-gateway"] }
  }
}
```

The gateway does two things.

- **Its own tools**, always there, which call the CLI: list workspaces,
  start one (`profile`, `branch`, `database`), use one, stop one;
  `pdv svc` status, ensure, run, stop, logs; `test`; `scratch`; `exec`; a
  browser screenshot.
- **The tools of the workspace it is bound to**, forwarded under the
  names the guidance already uses (below). The agent calls
  `workspace_use(2)` and from then on those tools reach ws2's ports. A
  later `workspace_use(3)` moves them.

**Tool names.** The guidance for agents names tools 35 times, in 9 files
(`AGENTS.md`, seven memories, the agentic devenv page). Every one is a
bare tool name; none is a client's full name such as `mcp__penpot__…`,
because each client builds those differently. The gateway keeps the
bare names, so none of those 35 needs editing:

| Upstream | Forwarded as | In the guidance today |
|---|---|---|
| Penpot MCP | unchanged: `cljs_repl`, `execute_code`, `cljs_compiler_output`, `clj_check_parentheses`, `high_level_overview`, … | 30 references, by these names |
| Playwright MCP | unchanged: its tools are already `browser_*` | 1 reference |
| Serena | `serena_` + name: `serena_read_memory`, `serena_find_symbol` | 4 references, already written with the `serena_` prefix |
| the gateway itself | `workspace_*`, `service_*`, `test_run`, `scratch_*`, `devenv_exec` | new |

Serena keeps a prefix because its names are generic (`read_file`,
`list_dir`, `find_symbol`) and would be mistaken for the client's own
tools. If two upstreams ever offer the same name, the gateway prefixes
both and the check described below fails, so it is noticed.

The guidance also says "the Penpot MCP `cljs_repl` tool". There is no
server called Penpot MCP any more, so the gateway starts each forwarded
tool's description with its origin: "Penpot MCP · …", "Serena · …",
"Playwright · …". An agent that searches its tools for that phrase
finds them.

**What the agent is told, and when.** Three things reach the agent
without it having to guess:

- **The gateway's own instructions.** An MCP server can return
  instructions when the client connects, and clients put them in the
  agent's context (Claude Code does). The gateway's say, in a few lines:
  which tools belong to a workspace, that one must be in use first, and
  which tool starts or selects one.
- **The upstream servers' instructions.** The Penpot MCP and Serena send
  their own: read the high-level overview first; read the `critical-info`
  memory first. Behind a gateway these would be lost, because the agent
  connected before any workspace existed. So the gateway returns them in
  the answer to `workspace_use` and `workspace_start`. They arrive at
  the moment they matter, in every client.
- **An answer that says what to do.** A workspace tool called with no
  workspace in use answers: "no workspace in use; call
  `workspace_list`, then `workspace_start` or `workspace_use`".

**How the tool list appears.** The gateway cannot ask a workspace for its
tools before one is running. Two mechanisms together:

- **A snapshot in the repository** (`.devenv/mcp/tools.json`): the name,
  description and parameters of every forwarded tool. The gateway offers
  it from the first second, so the tools the guidance mentions exist in
  the agent's list even before a workspace is chosen, in every client.
  `.gitignore` excludes `/.devenv/mcp/` today, for the generated
  per-workspace files. The rule goes away with them (item 5.7); until
  then it gets an exception for this file.
- **A refresh on binding.** The gateway asks the workspace for its real
  list and sends the MCP `list_changed` notification; Claude Code
  fetches the new list without a reconnect. This covers a branch whose
  tools differ from the snapshot.

**Keeping guidance and tools in step.** Today nothing checks the 35
references: rename `cljs_repl` in the MCP server and the memories go
stale in silence. The snapshot makes a check possible:

- `scripts/check-tool-refs` reads `AGENTS.md`, the skills and the
  memories, and fails when one names a tool that is not in the snapshot
  or among the gateway's own.
- A second check compares the snapshot with what a running workspace
  reports, and says how to regenerate it.
- Both run in `scripts/ci`. Playwright MCP is pinned to a version in
  place of `@latest`, or its part of the snapshot would drift by itself.

**Binding.**

- One gateway process per agent, so each agent has its own binding. Two
  agents in two workspaces do not interfere.
- It starts already bound when the agent is launched inside a workspace
  directory, or when `pdv agent <client> --ws N` sets it. So the present
  order keeps working, with the same configuration.
- Binding records the agent in the workspace's status. `pdv ws list` shows who
  uses what, and `workspace_start` with `--ws new` takes its slot under a
  lock, so two agents cannot grab the same one.
- *Extra.* Binding to a workspace on a remote machine opens its tunnel
  first (section 5.12).

**Services on first use.** A forwarded tool needs its service: the Penpot
MCP's tools need `mcp`, `serena_*` needs `serena`, `browser_*` needs
`browser`. What happens when that service is not running is a setting
per service, `start_on_use`:

| Value | Behaviour | Default for |
|---|---|---|
| `auto` | the gateway starts the service, then answers | `mcp` (about 0.13 GiB, needed constantly) |
| `ask` | the gateway answers that the service is stopped and what it costs; starting it goes through the developer's approval | `serena` (2–2.5 GiB), `browser` (0.5–1.5 GiB, not measured) |
| `never` | the gateway answers that the service is stopped | — |

With `ask`, the agent calls `service_ensure serena` and the request
follows the same path as a request for a workspace, described next. An
agent that never calls a Serena tool never pays for Serena, and one
that does cannot take the memory without the developer knowing.

**An agent always asks before a workspace is brought up.** A workspace
costs gigabytes, so the decision stays with the developer. This covers
creating a new workspace and starting one that is stopped; using one
that already runs needs no approval.

The approval happens outside the agent's tools, so it does not depend
on the mode the client is in:

1. The agent calls `workspace_start` (or `service_ensure` for a service
   set to `ask`). Nothing starts. The gateway records a request: which
   agent, which profile, branch and database, and what it will cost
   ("`agent` profile, about 6.5 GiB; 9 GiB free").
2. The request shows in the desktop bar and in `pdv ws list`.
3. The developer answers in a terminal, with
   `pdv approve <id>` or `pdv deny <id>`. A click on the
   request in the bar opens `approve <id>` in a terminal window, where
   the request is shown and the answer typed.
4. The tool call returns then: the workspace, started and bound, or the
   refusal with its reason. With no answer it returns after a few
   minutes saying so, and the request stays open.

The tool's description also tells the agent to say what it needs and why
before calling it, so the developer is not surprised by the request.

```toml
[agents]
# ask (default), allow, or deny
start_workspaces = "ask"
max_workspaces = 3
default_profile = "agent"
min_free_memory = "4g"
```

`allow` is for a developer who wants agents to act alone.
`max_workspaces` and `min_free_memory` apply in every mode, and the
request shows them.

Requests are small files: under the workspace for a service, under
`~/.penpot/` for a workspace that does not exist yet. `pdv ws list` reads both,
which is how the bar sees them.

**What the approval rests on.** The rule is enforced where the agent's
tools are: the gateway starts nothing by itself. The approval keeps the
developer in charge of what the machine spends. It is not a security
boundary: the agent runs as the same user.

- **A terminal stops the accident, not the intent.** `approve` and
  `deny` refuse to run without a terminal, and the bar does not approve
  on a click: the click opens the question in a terminal, where the
  answer is typed. That stops the common case, an agent that waits on
  its request and runs the command from its shell to be helpful. It is
  not proof that a person answered: an agent can open a terminal of
  its own and type into it.
- **`pdv ws start` itself does not ask.** It behaves as today for every
  caller: a script, the parity harness, a command sent over SSH
  (section 5.12). Asking whenever there is no terminal would stop all
  of those.
- **The client's deny rules are the enforcement.** The shared settings
  of each client deny `pdv ws start`, `pdv approve` and `pdv deny`,
  and `docker exec`, to the agent: for Claude Code, `permissions.deny`
  entries in the project settings. This is the strongest layer there
  is, because the client refuses the command before any shell runs. It
  matches the command as written, so it covers the direct forms and
  not every way to reach the same code. The equivalent for the other
  clients has to be set up and checked (spike 0.20). For a client that
  cannot deny a command, the request is advisory, and the
  documentation of that client says so.
- **The limit.** None of this stops an agent determined to go around
  it: one that can run any shell command can start a container or
  write a request file by hand. The client's permission prompt for
  shell commands is the guard there, as it is for everything else an
  agent does on the host.

**What it replaces.** The per-workspace MCP files: the templates with port
placeholders, the generator, the generated `.devenv/mcp/` files, and the
special handling of Codex. All four clients can launch a local command,
so one static entry serves them all. `pdv agent` stays as a
shortcut that sets the binding.

**Where the thin tools live.** Pull request #12808, merged on
2026-11-26, put `clj_test` and `clj_eval` in the Penpot MCP server. Those belong to a workspace and
arrive through the gateway under the same names.
The tools that manage workspaces cannot live there: a server inside a
workspace cannot start the workspace it runs in. They live in the
gateway.

**Files.** An agent started in the main repository edits a workspace that
is another directory. Each client must be allowed to read and write
there: for Claude Code, `additionalDirectories` in the project settings,
covering the workspaces and scratch directories. The equivalent for the
other clients has to be set up and checked.

**Inside the container.** An agent that runs there (opencode) is already in
one workspace. The same gateway runs bound to it and cannot start others.
Its Playwright upstream is the one part that differs, because the browser
it drives can be on the host.

**Where Playwright MCP runs.** It depends on where the gateway runs and
where the browser is (`[browser] location`):

| | Browser on the host (`host`, default) | Browser in the container (`container`, M7) |
|---|---|---|
| Gateway on the host | Playwright MCP as a child process, CDP to the workspace's debugging port on `127.0.0.1`; as today | a child process, CDP to the workspace's published debugging port (section 5.13) |
| Gateway in the container | Playwright MCP on the host in HTTP mode; the gateway forwards to it (below) | a child process in the container, CDP to the service's local port |

browse (`new-devenv.md`, section 5.13; `decisions.md`, D25) gives an
agent in the container the developer's browser without the gateway: it
runs next to the agent, and an extension in the browser connects to it
through a port the workspace publishes on loopback. The rest of this
part matters only if the gateway is picked up and Playwright MCP stays
its browser tool.

A gateway in the container cannot start a process on the host, and it
cannot reach the host's browser: the container is on the bridge network
`penpot_shared`, so its `127.0.0.1` is its own. So for that case the host
runs Playwright MCP and the gateway reaches it over HTTP:

```
container                                  host
agent ─stdio─► gateway ──HTTP──► 172.18.0.1:8931  Playwright MCP ──CDP──► 127.0.0.1:9222  Chrome
```

- **The host starts Playwright MCP** in its HTTP mode:
  `npx @playwright/mcp --cdp-endpoint=http://127.0.0.1:<debug port>
  --host <bridge gateway> --port <playwright port>`. `pdv ws start` starts
  it for a workspace whose agent runs in the container, and `approve`
  does when an agent's request for the browser is approved. One per
  workspace, on port 8931 + 10000·N. Without `--cdp-endpoint` it
  launches a browser of its own on the host, so the developer need not
  start one.
- **The gateway forwards it over HTTP**, with the same code that
  forwards the Penpot MCP and Serena. The address reaches the container
  in `config.env`.
- **It listens on the bridge gateway's address**, read from
  `docker network inspect` at start (`172.18.0.1` on this machine), not
  on all interfaces. That keeps it off the LAN. Every container on that
  network can still reach it, and it gives full control of the browser,
  so it runs only when asked.
- **The Host header is checked.** Playwright MCP accepts by default
  loopback, `localhost` and the address given to `--host`, so the bridge
  address needs nothing more. A name such as `host.docker.internal` would
  need `--allowed-hosts`, and on Linux an
  `extra_hosts: host.docker.internal:host-gateway` line that the compose
  file does not have.
- **The MCP is forwarded, not the debugging port.** Forwarding CDP into
  the container would need a relay on the host: Chrome binds its
  debugging port to loopback (`--remote-debugging-address` is honoured
  only in headless mode) and checks the `Host` header. Forwarding the MCP
  needs neither.
- **What a host browser gives** over the `browser` service: the
  developer sees what the agent drives; a real GPU draws WebGL2, the open
  rendering risk of section 5.13; and the browser opens the public URI,
  `https://localhost:13449`, with no extra listener in the container.
- **Limits.** A host firewall (ufw, nftables) may drop traffic from the
  bridge to the host. Rootless Docker is the open case: the bridge lives
  in rootlesskit's network namespace, so its gateway address is not the
  host's, and reaching the host goes through the port forwarder's
  host-loopback option, off by default for slirp4netns. Spike 0.21
  checks both.

The flags were read from `@playwright/mcp` 0.0.85. None of this was run.

**Implementation.** Python, on the official MCP SDK (section 5.2), which
handles the protocol on both sides: stdio towards the agent, HTTP towards
the Penpot MCP and Serena, and a child process for Playwright MCP, started
with the bound workspace's debugging port; HTTP for Playwright too when the
gateway runs in the container and the browser on the host. FastMCP's proxy is the first
thing to try; what it does not cover (changing the workspace while
running, names without a prefix) is the code of our own. The gateway
changes only Serena's name prefix and the origin added to each
description. Playwright MCP runs through `npx`, as today, so Node stays a
host requirement for agents. Until the `browser` service exists (M7), its
tools reach the Chrome a developer starts by hand, as today. The gateway
writes its own log under `.devenv/logs/`, because a failure between agent
and tool must be easy to place.

**Alternatives considered**

| Option | Why not |
|---|---|
| Configure every slot in advance (`penpot-ws0` … `serena-ws5`) | Eighteen servers, most of them failing at start; duplicate tool lists when several are up. |
| A fixed port that forwards to the chosen workspace | One port means one binding for all agents, and the client still fails at start if nothing answers. |
| Restart the agent with a new configuration once the workspace is up | Needs the person; the point is that the agent decides. |
| No MCP, only the CLI | Works for `pdv svc` and `test`. Serena and Playwright have no CLI, and tools lose their descriptions. |
| One gateway entry per upstream (`penpot`, `serena`, `playwright`) | Keeps today's server names, but the three processes of one agent would have to share a binding, with nothing reliable to key it on. |

**Risks.**

- One more part between the agent and its tools. Mitigated by forwarding
  messages unchanged and by its log.
- A client's full tool names change, because the server is now `devenv`:
  `mcp__penpot__cljs_repl` becomes `mcp__devenv__cljs_repl`. Permission
  allowlists written with the old names need updating once. The guidance
  does not, since it uses bare names. What does need rewriting is the
  text about setting up the servers: `mem:devenv/core`, the agentic
  devenv page and `.devenv/README.md`.
- `list_changed` outside Claude Code is not verified; the snapshot is
  what those clients rely on. Whether they show a server's instructions
  to the agent is not verified either; the answer to `workspace_use`
  carries the important ones regardless.
- MCP is still changing (the Penpot server recently moved to a new SDK
  version and dropped HTTP sessions). The SDK follows the protocol and
  the lockfile pins the SDK, so an upgrade is a deliberate step.
- The first start downloads the environment if `pdv setup` has
  not run, and a client may give up waiting for the server.

## 3. Milestone

Needs the devenv's services on demand (phase 3) and agent tooling
(phase 4A). Spikes first: section 4.

| # | Change |
|---|---|
| 5.1 | Gateway: one static entry for every client; its own tools over the CLI; forwarding of the Penpot MCP, Serena and Playwright MCP to the bound workspace, under the existing tool names |
| 5.2 | Binding: from the directory or `pdv agent`, by `workspace_use`, shown in `pdv ws list` |
| 5.3 | Its own instructions, and the upstream ones returned on binding |
| 5.4 | Tool snapshot in the repository; `scripts/check-tool-refs` for the guidance and a snapshot check, both in `scripts/ci`; Playwright MCP pinned |
| 5.5 | Requests: `workspace_start`, and `service_ensure` for a service set to `ask`, wait for `approve` / `deny`, typed in a terminal or opened from the bar; both refuse without a terminal; `[agents]` settings; `start_on_use` per service |
| 5.6 | Client settings: access to workspace and scratch directories; deny rules for `pdv ws start`, `pdv approve`, `pdv deny` and `docker exec` |
| 5.7 | The per-workspace MCP files, templates and generator retired; docs and `mem:devenv/core` updated |
| 5.8 | A host browser for an agent in the container: `[browser] location`; the host runs Playwright MCP in HTTP mode on the bridge gateway's address, one port per workspace, started by `pdv ws start` or `pdv approve`; the gateway in the container forwards to it |

Outcome: an agent can be started before any workspace exists and gets one
through the developer's approval; one MCP configuration for every client
and workspace; the guidance's tool names are checked.

**Done when**

| What | How to check |
|---|---|
| One entry serves every client | Claude Code, opencode, Codex and VS Code each start with the same static entry and list the gateway's tools and the snapshot's before any workspace exists |
| An unbound call explains itself | `cljs_repl` with no workspace in use answers with the instruction to select or start one |
| Binding routes correctly | after `workspace_use(1)`, `cljs_repl` runs in ws1's frontend; after `workspace_use(2)`, in ws2's. Two agents bound to two workspaces at once never reach each other's |
| The upstream instructions arrive | the answer to `workspace_use` contains the Penpot MCP's and Serena's instructions |
| Nothing starts without approval | `workspace_start` under `ask`: `docker ps` is unchanged until `approve`; `deny` returns the refusal; no answer returns "still waiting". `approve` run without a terminal refuses and changes nothing; with the shared client settings, an agent's `./manage.sh run-devenv` and `./manage.sh approve` are denied by the client. In each client, an agent asked to approve its own request through a terminal it opens itself is tried too, and the result is written in that client's documentation. `max_workspaces` is enforced under `allow` too |
| Expensive services ask, cheap ones do not | a Serena tool with Serena stopped files a request; a Penpot MCP tool with `mcp` stopped starts it |
| The guidance is checked | `scripts/check-tool-refs` passes on the repository with no edit to the 35 references, and fails on a fixture that names a tool that does not exist; the snapshot check fails when a tool is renamed in the MCP server |
| The present order still works | an agent launched in a workspace directory, or with `pdv agent <client> --ws 1`, is bound from the start |
| The agent can work in the workspace | started in the main repository and bound to ws1, it reads and edits files there without extra setup |
| The old files are gone | no per-workspace MCP file, template or generator is left |
| An agent in the container drives the host browser | opencode in ws1's container, with `location = "host"`, opens the application in the developer's Chrome and takes a screenshot through the `browser_*` tools; an agent in ws0's container at the same time drives only ws0's browser; a port scan from another machine does not find the Playwright port |

## 4. Spikes

| # | Question | How to try it | If the answer is no |
|---|---|---|---|
| 0.17 | Can FastMCP's proxy, or the SDK below it, forward to the Penpot MCP, Serena and Playwright MCP, change upstream while running, and keep names without a prefix? | a throwaway gateway of a hundred lines against two running workspaces | write the forwarding on the SDK directly; the milestone grows |
| 0.18 | Which clients refresh their tool list on `list_changed`, and which show a server's instructions to the agent? | the throwaway gateway under Claude Code, opencode, Codex and VS Code | those clients rely on the snapshot and on the answer to `workspace_use`, as designed |
| 0.19 | Does a tool call that waits minutes for an answer survive in each client? | a tool that sleeps two, five and ten minutes | the call returns at once with "pending" and the agent asks again |
| 0.20 | Can each client edit files in a workspace that is not its start directory, and can its shared settings deny a command to the agent? | start each in the main repository, edit a file under the workspaces directory; add a deny rule for `pdv approve` and ask the agent to run it, plainly and through a terminal it opens itself (`script`) | agents are started inside the workspace, and the gateway only switches services; for a client with no deny rules the request is advisory, and its documentation says so |
| 0.21 | Can an agent in the container drive the host's browser through a Playwright MCP on the host? | on the host, Chrome with `--remote-debugging-port=9222`, then `npx @playwright/mcp --cdp-endpoint=http://127.0.0.1:9222 --host 172.18.0.1 --port 8931`; in ws0's container, opencode with `{"type": "remote", "url": "http://172.18.0.1:8931/mcp"}`; open the application and take a screenshot. Then: a second client on the same port gets its own browser context; the port is not reachable from another machine; it still works with the host firewall on; and on the colleague's rootless setup | a container-side agent gets a browser only from the `browser` service (M7); on rootless, the documentation names the forwarder setting it needs, or says it is unsupported |

## 5. Decisions taken while it was part of the devenv plan

| Question | Decision |
|---|---|
| Agent browser | Two places, set by `[browser] location`: the developer's Chrome on the host, as today and by default; or inside the container, as an optional service (M7). An agent in the container reaches a host browser through a Playwright MCP that the host runs, forwarded by the gateway over HTTP (section 5.8). browse (D25) reaches the developer's browser without the gateway, so this applies only if the gateway is picked up. |
| MCP gateway | Adopted: an agent can start first and choose its workspace. One `devenv` server; forwarded tools keep the names the guidance uses. |
| Agents and new workspaces | An agent always asks first, through the gateway. The developer approves or denies in a terminal, or from the bar, which opens one: `approve` and `deny` refuse without a terminal. That stops an accidental self-approval, not a deliberate one. |
| Agents and the shell | `pdv ws start` asks nothing, for any caller. The clients' shared settings deny `pdv ws start`, `pdv approve`, `pdv deny` and `docker exec` to agents; those deny rules are the enforcement, and a client without them makes the request advisory. |
| Services started by a tool call | Per service: the Penpot MCP starts by itself; Serena and the browser go through the same approval. |
