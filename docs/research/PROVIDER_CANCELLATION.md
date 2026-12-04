# Provider cancellation research (DCC-01 wave 1, package 6)

Research note, 2026-12-04. Scope: how DCC could stop an *active* `claude` or `kilo` run without terminating a
process (DECISIONS D1), and what observable evidence would distinguish the `cancel.state` values of
`docs/architecture/DCC-01_STATE_AND_EVENTS.md` §4 (`requested` / `acknowledged` / `terminated_confirmed` /
`unresolved`). No code and no tests are changed by this note.

### Evidence classification

Every claim below carries one of these labels:

- **[verified here]** — the exact help text or version was produced by a command in this research session.
- **[documented]** — an official CLI help page, official provider documentation/source, or a project record is quoted;
  the behaviour was not exercised here.
- **[third-party]** — a community protocol capture or issue tracker report is quoted; useful signal, not an official
  guarantee, and not exercised here.
- **[unknown]** — not established by help, source or documentation reachable here; must be verified live before DCC
  relies on it.

No provider session, server, background run, prompt or network API call was started. Only `--version`, `--help`,
`help <command>` and read-only documentation retrieval were used. Raw worker logs were not read.

---

## 1. Versions actually observed

Commands (paths abbreviated with `%USERPROFILE%`):

```
%USERPROFILE%\.local\bin\claude.exe --version
```

```
2.1.336 (Claude Code)
```

```
<trae extension>\kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe --version
```

```
7.8.40
```

Both commands exited `0`. **[verified here]** This matches `docs/operations/PROVIDER_CAPABILITIES.md` (Claude Code
2.1.336, Kilo CLI 7.8.40).

`kilo --help` also prints a startup banner and an `INFO ... version=7.8.40 ...` line before the help text. The
banner/`INFO` line contains a generated `run_id`; it is omitted from every excerpt in this note.

---

## 2. How DCC launches the two providers today

**Claude Code (headless architect).** `src/command_center/orch.py` `maybe_activate_architect()` builds

```
claude -p --model <model> --permission-mode <mode> --output-format stream-json --verbose
       [--advisor ...] [--add-dir <state>] [--add-dir <worktree parent>] [<configured extra args>]
       [--resume <session>]
```

and `runarchitect()` runs it with the **prompt file as stdin** (stdin reaches EOF after the prompt) and stdout
appended to `arch-logs/architect-<time>.jsonl`. There is no `--input-format stream-json`, no `--bg`, and no
long-lived control channel. **[verified here: repository source]**

**Kilo (worker).** `src/command_center/orch.py` `runworker()` builds

```
kilo run --format json --dir <worktree> -m <model> --title <task> #<attempt> [-s <session>] <prompt text>
```

inside a detached runner, with `stdin=subprocess.DEVNULL`, stdout/stderr redirected to the worker log, and no
`--attach` and no `--port`. The first JSON line carrying a `sessionID` is later scraped into the run record.
**[verified here: repository source]**

Consequences used throughout this note:

- Claude's current launch is a one-shot print-mode run with stdin already consumed; a control request can only be
  written if the launch is changed to `--input-format stream-json` and its stdin is kept open. **[verified here:
  source + `claude --help`]**
- Kilo's current launch does not name a server endpoint. Whether its embedded server is reachable over loopback is
  **[unknown]** and is the central live check for Kilo cancellation.
- Neither launch uses a background/agent feature of either provider. **[verified here: source]**

---

## 3. Claude Code 2.1.336

### 3.1 Mechanisms found

#### (a) Interactive interrupt (TUI)

The interactive TUI is documented to interrupt a running operation with `Ctrl+C`, and `app:interrupt` is the
keybinding action. **[documented]** Source: <https://code.claude.com/docs/en/interactive-mode> ("Ctrl+C —
Interrupt, or clear input — Interrupts a running operation") and
<https://code.claude.com/docs/en/keybindings> (`app:interrupt | Ctrl+C | Cancel current operation`).

DCC never starts the TUI, so this is **not available in DCC's launch**. Sending console key events to a hidden TUI is
also outside the provider's programmatic surface and is not recommended. **[documented + unknown for DCC]**

#### (b) Headless stream-json control request: `interrupt`

`claude --help` exposes the channel needed for this: **[verified here]**

> `--input-format <format>` Input format (only works with --print): "text" (default), or "stream-json" (realtime
> streaming input) (choices: "text", "stream-json")

> `--replay-user-messages` Re-emit user messages from stdin back on stdout for acknowledgment (only works with
> `--input-format=stream-json` and `--output-format=stream-json`)

Official documentation establishes an in-band interrupt for streaming input: **[documented]**

> "To stop a response partway through and keep the session open, call `interrupt()` on the object that runs the
> session." … "When you call `interrupt()` during a response, that response ends with an `error_during_execution`
> result."
> — <https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode>

> `interrupt()` — "Interrupts the query. Only available in streaming input mode. … `still_queued` lists the UUIDs of
> the user messages that were pending when the interrupt arrived …"
> — <https://code.claude.com/docs/en/agent-sdk/typescript>

The SDK's own types define the wire request as `SDKControlInterruptRequest` with
`subtype: Literal["interrupt"]`, carried inside `SDKControlRequest` (`type: "control_request"`, `request_id`,
`request`). **[documented]** Source:
<https://github.com/anthropics/claude-agent-sdk-python/blob/main/src/claude_agent_sdk/types.py>.

The raw stdin line is therefore of the form below. The exact envelope was **not produced by this session**; it is
documented by the Agent SDK types above and by SDK protocol captures. **[documented, not verified here]**

```json
{"type":"control_request","request_id":"<unique-id>","request":{"subtype":"interrupt"}}
```

The CLI answers with a `control_response` for the same `request_id`. The Agent SDK reference says a successful
interrupt ends the current response with `error_during_execution` and reports `terminal_reason` `aborted_streaming`
or `aborted_tools`; interrupt receipts exist only on CLIs advertising `interrupt_receipt_v1` (v2.1.205+), and
`cancel_queued: true` requires `interrupt_cancel_queued_v1` (v2.1.219+). 2.1.336 is above both floors, but the
capability array still has to be checked at runtime. **[documented]**

**Needs server/background mode:** no. It needs `--input-format stream-json` and a persistent stdin pipe.
**[documented]**

**Available in DCC's current launch:** no. The current launch uses text stdin from a file and closes it.
**[verified here: source]**

Known caveat that matters for `cancel.state`: a community bug report measured on 2.1.286 says an interrupt sent
immediately after a queued user message can be acknowledged with `success` and then ignored for every turn after
the first; sending it after that turn's `system/init`, or re-sending it, made it effective.
**[third-party]** Source: <https://github.com/anthropics/claude-code/issues/98713>. This is third-party evidence,
not an official statement, and it was not reproduced on 2.1.336 here. **[unknown for 2.1.336]**

#### (c) Background sessions and `claude stop`

`claude --help` lists the background-session commands: **[verified here]**

> `--bg, --background` Start the session in the background and return immediately. Prints the id that `claude
> attach`, `logs`, `stop` and `rm` take; `claude agents` lists them. With `--resume <session-id>`, continues that
> session in the background under the same ID, or starts a copy and says so when the session is already running

> `stop|kill <id>` Stop a background session. Its conversation is kept: `claude attach <id>` opens it again,
> `claude --resume` works once it is stopped

`claude stop --help` (exit 0): **[verified here]**

> `Usage: claude stop <id>` — "Stop a background session. Its conversation is kept; resume it later with `claude
> attach <id>`."

Related management commands (all need a background session, not `-p`): `claude agents --json` prints active sessions
including background sessions as a JSON array; `claude logs <id>` prints recent terminal output; `claude attach <id>`
opens the session and leaves it running; `claude rm <id>` removes an exited session and may delete its worktree;
`claude respawn <id>` restarts one. **[verified here: subcommand `--help`]**

The official CLI reference states that `--bg` **cannot be combined with `-p/--print`**. **[documented]** Source:
<https://code.claude.com/docs/en/cli-reference> ("Can't be combined with `-p`/`--print`"), and the command table
describes `claude stop <id>` as "Stop a background session. Also accepts `claude kill`".

**Needs server/background mode:** yes, a background session created with `--bg`. **Available in DCC's current
launch:** no; DCC uses `-p`, and `--bg` is incompatible with it. **[verified here + documented]**

**D1 concern:** the command is phrased as stopping a *session*, but its alias is `kill` and it stops the background
worker that executes the session. D1 forbids terminating processes. Whether the internal implementation is a
provider-level cancel or a process stop is **not observable from help**; treat this mechanism as blocked on an
explicit owner decision, not as a D1-compatible default. **[documented + unknown]**

#### (d) Bounded stopping: `--max-turns`

`--max-turns` is **not** in `claude --help` on 2.1.336. **[verified here]** The official CLI reference explicitly
says that is not proof of absence: **[documented]**

> "`claude --help` does not list every flag, so a flag's absence from `--help` does not mean it is unavailable."

> `--max-turns` — "Limit the number of agentic turns (print mode only). No limit by default. With `--input-format
> stream-json`, a message still queued when the limit ends a turn stays queued and starts a new turn with its own
> limit"
> — <https://code.claude.com/docs/en/cli-reference>

`docs/operations/PROVIDER_CAPABILITIES.md` records a DCC-side probe on 2.1.336: `--max-turns 2` returned
`result/error_max_turns` and exit 1. **[documented: project record, not re-run here]**

**Needs server/background mode:** no; print mode only. **Available in DCC's current launch:** the flag is available to
add, but DCC does not currently pass it. It is a *bound*, not an on-demand cancel. **[verified here: source]**

#### (e) Bounded stopping: `--max-budget-usd`

`claude --help` (2.1.336): **[verified here]**

> `--max-budget-usd <amount>` Maximum dollar amount to spend on API calls (only works with --print)

Official CLI reference: **[documented]**

> "Stop the run once estimated spend on API calls reaches this amount (print mode only) … Spend can pass the cap, so
> leave headroom."
> — <https://code.claude.com/docs/en/cli-reference>

**Needs server/background mode:** no; print mode only. **Available in DCC's current launch:** addable, not currently
passed. It bounds spend, not time or a requested stop; it is a soft client-side estimate. **[verified here +
documented]**

#### (f) Process signals (`SIGINT` / `SIGTERM`)

Official headless documentation: **[documented]**

> "If you stop a `claude -p` run with SIGTERM, for example with `kill` or from a process supervisor, Claude Code
> exits with code 143. Claude Code leaves the turn that was in progress unfinished and records no result for it. To
> end the turn instead, send SIGINT, or call the Agent SDK's `interrupt()`, before you stop the process."
> — <https://code.claude.com/docs/en/headless>

This is the cleanest description of why signalling is **forbidden here**: SIGTERM is process termination and is
covered by D1; SIGINT ends the turn but is still a signal to the process, and DCC's hard rule forbids signalling
processes it starts. Neither may be used. **[verified here: AGENTS.md/D1 + documented]**

### 3.2 Claude mechanism matrix

| Mechanism | Needs server/background? | Available in today's `claude -p --output-format stream-json` launch? | Notes |
|---|---|---|---|
| TUI `Ctrl+C` / `app:interrupt` | no (TUI) | no | DCC has no TUI. **[documented]** |
| `control_request {subtype: interrupt}` on `--input-format stream-json` | no | **no** — launch does not keep a control stdin | Real cancel; requires launch change. **[documented]** |
| `--bg` + `claude stop <id>` | **yes** (background) | no — `--bg` is incompatible with `-p` | Also a D1 question (alias `kill`). **[verified here + documented]** |
| `--max-turns N` | no | addable; not passed today | Bounded stop; result `error_max_turns`, exit 1. **[documented]** |
| `--max-budget-usd X` | no | addable; not passed today | Soft spend cap. **[verified here + documented]** |
| `SIGINT` / `SIGTERM` | no | n/a | Forbidden by D1. **[documented]** |

---

## 4. Kilo 7.8.40

### 4.1 Mechanisms found

#### (a) HTTP session abort: `POST /session/:sessionID/abort`

`kilo serve --help` (exit 0): **[verified here]**

> `kilo serve` — "starts a headless kilo server"
>
> `--port` port to listen on `[number] [default: 0]`
>
> `--hostname` hostname to listen on `[string] [default: "127.0.0.1"]`

`kilo attach --help` (exit 0): "attach to a running kilo server"; `kilo run --help` (exit 0) includes: **[verified
here]**

> `--attach` attach to a running kilo server (e.g., http://localhost:4096) `[string]`
>
> `--port` port for the local server (defaults to random port if no value provided) `[number]`
>
> `-p, --password` basic auth password (defaults to `KILO_SERVER_PASSWORD`) `[string]`
>
> `-u, --username` basic auth username (defaults to `KILO_SERVER_USERNAME` or `'kilo'`) `[string]`

The installed version's matching source tag (`v7.8.40`) defines the route and its handler: **[documented]**

> `abort: \`${root}/:sessionID/abort\`` … `HttpApiEndpoint.post("abort", SessionPaths.abort, { … success:
> described(Schema.Boolean, "Aborted session"), error: HttpApiError.BadRequest })` … summary "Abort session",
> description "Abort an active session and stop any ongoing AI processing or command execution."
> — <https://raw.githubusercontent.com/Kilo-Org/kilocode/v7.8.40/packages/opencode/src/server/routes/instance/httpapi/groups/session.ts>

> `const abort = … yield* promptSvc.cancel(ctx.params.sessionID, ctx.query.scope); return true`
> — <https://raw.githubusercontent.com/Kilo-Org/kilocode/v7.8.40/packages/opencode/src/server/routes/instance/httpapi/handlers/session.ts>

The same source defines the optional `scope` query parameter: **[documented]**

> `scope` — "Abort scope. Defaults to `tree`, which stops the session and all descendants. `session` stops the
> current agent and foreground work, but keeps asynchronous subagents and stores their results without resuming
> until the user continues."

So the call is `POST http://<host>:<port>/session/<sessionID>/abort[?scope=session|tree]` (query parameters are
also carried by the workspace-routing middleware; the source shows `directory` in that query family), and a
successful call returns JSON `true`. **[documented]** This handler cancels the prompt loop; it does **not** stop
the server process. That is the property that makes it interesting under D1. **[documented: handler source]**

The Kilo CLI runtime documentation describes how the endpoint is reached: **[documented]**

> "Headless run | `kilo run` | Uses daemon attach when available, then embedded server fetch fallback"
>
> "Attached run | `kilo run --attach <url>` | Targets explicit running `kilo serve` server"
>
> "Local daemon | `kilo daemon start` | Starts detached `kilo serve` child for reuse"
> — <https://kilo.ai/docs/contributing/architecture/cli-runtime>

The Kilo Cloud issue that migrated from stdin pipes to the server states the intent directly: "Agent abort →
`POST /session/:id/abort` (clean abort instead of SIGTERM)". **[documented]** Source:
<https://github.com/Kilo-Org/cloud/issues/305>.

**Needs server/background mode:** yes, a reachable HTTP server. The server can be an explicit `kilo serve`, the
local daemon, or (hypothetically) the server that `kilo run` starts on `--port`. **[documented + unknown for the
embedded case]**

**Available in DCC's current launch:** no endpoint is named. DCC does not pass `--attach` or `--port`, so the
run uses the embedded fallback with a random port, if it listens at all. Whether that loopback port is bound and
reachable is **[unknown]** and is the first live check below. **[verified here: source + help]**

#### (b) `kilo run --port` + abort (embedded server)

`kilo run --help` exposes `--port` with the description "port for the local server (defaults to random port if no
value provided)". **[verified here]** If the embedded server binds that port, DCC could keep the current
detached-run shape, add a chosen free port, read the `sessionID` from the first JSON event, and abort from a second
HTTP client. This is the least invasive Kilo option, but the binding is **not documented** and was **not verified
here**. **[documented for the flag; unknown for the binding]**

#### (c) `kilo run --attach` to a DCC-started `kilo serve`

This is documented to work: `kilo run --attach <url>` "Targets explicit running `kilo serve` server".
**[documented]** It gives DCC a known port and a clean place to call abort. The cost is lifecycle: `kilo serve`
runs until stopped, and D1 forbids DCC terminating it. A supervisor restart would leave the server (and its
sessions) behind, and the janitor only *detects* orphans. This option therefore needs an owner decision on how a
DCC-started server is allowed to end. **[verified here: D1/AGENTS; documented runtime]**

#### (d) Local daemon

`kilo daemon --help` (exit 0): **[verified here]**

> `kilo daemon` — "manage the local kilo daemon"
>
> Commands: `kilo daemon start`, `kilo daemon status`, `kilo daemon stop`, `kilo daemon restart`
>
> `--json` print daemon details as JSON
>
> `-f, --foreground` keep the command active until interrupted

`kilo daemon stop` stops the local daemon (the help text). The runtime documentation describes the daemon as a
detached `kilo serve` child reused by runs; stopping the server would end the sessions it hosts. That is process
termination under D1 (or at minimum a stop of processes DCC did not start). **Not recommended**; it is not a
per-session cancel. **[verified here: help; documented: runtime; D1]**

#### (e) ACP `session/cancel`

`kilo acp --help` (exit 0) says "start ACP (Agent Client Protocol) server". **[verified here]** The ACP specification
defines `session/cancel` as a baseline client notification: **[documented]**

> "`session/cancel` — Cancels ongoing operations for a session. This is a notification sent by the client to cancel
> an ongoing prompt turn. Upon receiving this notification, the Agent SHOULD: stop all language model requests as
> soon as possible; abort all tool call invocations in progress; send any pending `session/update` notifications;
> respond to the original `session/prompt` request with `StopReason::Cancelled`."
> — <https://agentclientprotocol.com/protocol/v1/schema>

**Needs server/background mode:** yes, an ACP server and an ACP client session. **Available in DCC's current
launch:** no; DCC uses `kilo run --format json`. Whether Kilo's 7.8.40 ACP server implements `session/cancel`
(and whether it speaks the v1 or v2 schema) is **[unknown]**; the ACP help only proves the server entry point
exists. **[verified here + documented + unknown]**

#### (f) `kilo session delete`

`kilo session --help` (exit 0) lists only `list` and `delete <sessionID>`; `kilo session delete --help` says "delete
a session". **[verified here]** Deleting a session is destructive and is not documented as aborting a busy session;
it cannot be used as a cancel. **Rejected.** **[documented: absence of a busy-session guarantee; destructive]**

#### (g) TUI interrupt / interactive split-footer

The interactive TUI is not part of DCC's launch and Kilo's `--help`/`help run` do not document an interrupt key or
a host-side cancel. **[unknown]** `kilo run --help` does list `-i, --interactive` ("run in direct interactive
split-footer mode"), but that is a human-facing mode inside the same foreground process; there is no documented
programmatic key or control channel, and DCC's launch is non-interactive with `stdin=DEVNULL`. Not available to
DCC. **[verified here: help + source]**

#### (h) Turn/timeout bounds

`kilo run --help` has no `--max-turns`, `--timeout` or deadline flag. **[verified here]** ACP defines a
`max_turn_requests` stop reason, but that is an agent-side limit, not exposed by `kilo run` help. There is no
verified bounded-stop flag for Kilo comparable to Claude's `--max-turns`. Any wall-clock deadline DCC enforces can
only stop *waiting*; it does not stop provider work. **[verified here + unknown]**

### 4.2 Kilo mechanism matrix

| Mechanism | Needs server/background? | Available in today's `kilo run --format json` launch? | Notes |
|---|---|---|---|
| `POST /session/:id/abort` on `kilo serve`/daemon | **yes** | no endpoint named | Clean prompt-loop cancel; returns `true`. **[documented]** |
| `kilo run --port` + `POST /session/:id/abort` | maybe (embedded server) | addable (pass `--port`) | Binding unknown. Best first live probe. **[verified here + unknown]** |
| `kilo run --attach <url>` + abort | **yes** (`kilo serve`) | requires launch change | Server lifecycle conflicts with D1. **[documented]** |
| ACP `session/cancel` via `kilo acp` | **yes** (ACP server) | no | Support in Kilo unverified. **[verified here + documented + unknown]** |
| `kilo session delete` | no | yes (CLI) | Destructive; not a cancel. **Rejected.** **[verified here]** |
| `kilo daemon stop` | yes (daemon) | n/a | Stops the daemon (and therefore its sessions); D1 conflict. **Rejected.** **[verified here: help; documented: runtime]** |
| TUI interrupt | no (TUI) | no | Undocumented for a host. **[unknown]** |
| Turn/timeout bound | n/a | none in help | No `kilo run` flag; deadline only stops DCC waiting. **[verified here]** |

---

## 5. Mapping mechanisms onto `cancel.state`

`cancel.state` values are defined by `docs/architecture/DCC-01_STATE_AND_EVENTS.md` §4: `state` ∈
`requested` / `acknowledged` / `terminated_confirmed` / `unresolved`, with a `mechanism` field. The rule used below
is deliberately strict: **an acknowledgement is not a termination**. For Claude this matters because an interrupt can
be acknowledged and then ignored (issue #98713, **[third-party]**); for Kilo it matters because the abort route
returns `true` from `promptSvc.cancel` without proving that the run loop and the CLI process have ended.

### 5.1 Claude Code

| State | Evidence that would justify it | Mechanism-specific caveat |
|---|---|---|
| `requested` | DCC records that it decided to cancel and wrote the control line to the session's stdin (or issued the bounded-stop launch). Evidence is DCC-side: the `cancel.requested` event and the exact request id / stdin write. | Writing the line is not provider evidence. Must not be recorded as `acknowledged`. |
| `acknowledged` | `control_response` on stdout whose `request_id` matches the interrupt request and whose `subtype` is `success`; with `interrupt_receipt_v1`, the receipt's `still_queued` / `cancelled` lists are provider evidence that the request was processed. | A success response does **not** prove the turn stopped (documented race). **[documented]** |
| `terminated_confirmed` | The turn's terminal `result` event shows `subtype: error_during_execution` and/or `terminal_reason` ∈ `aborted_streaming`, `aborted_tools`, **and** the run record's exit code is recorded after the process exits by itself (stdin closed/EOF or the provider chooses to exit). Optionally a subsequent session resume succeeds without the interrupted work continuing. | Exact exit code for 2.1.336 after an interrupt is **[unknown]**. A normal `result/success` after a success response means **not** terminated. |
| `unresolved` | No matching `control_response` before the deadline; or success response but a normal completion result follows; or the result never arrives and the process does not exit. Record `cancel.state=unresolved` and the observed evidence; do not retry with signals (D1). | An idle interrupt is reported to be acknowledged with an empty success and nothing else **[third-party]**; that is not a termination. |

Bounded stopping (`--max-turns`, `--max-budget-usd`) has no on-demand `requested`/`acknowledged` pair. When the
limit fires, the provider emits a terminal `result` (`error_max_turns` for turns; exact subtype for the budget cap
is **[unknown]**) and a non-zero or zero exit as documented. The state machine would record `requested` at launch,
`acknowledged` when the launch is confirmed, and `terminated_confirmed` only when the terminal result/exit is
observed; if the run continues past the deadline, `unresolved`.

### 5.2 Kilo

| State | Evidence that would justify it | Mechanism-specific caveat |
|---|---|---|
| `requested` | DCC records the HTTP request it issued (`POST /session/<id>/abort` with `scope`) and the target endpoint; DCC-side event only. | The request may 404 if the session id is unknown. |
| `acknowledged` | HTTP `200` with body `true` (the route's declared success), or a documented equivalent from the chosen transport. | `true` only means `promptSvc.cancel` returned; the issue #15001 report shows a session can stay `busy` and a pending permission request can remain after abort (7.8.8). **[third-party]** |
| `terminated_confirmed` | `GET /session/status` no longer reports the session as `busy` **and** the `kilo run` process has exited by itself with a recorded exit code, **and** the final worker log line(s) show no running tool. For subagents, `GET /session/:id/children` and their statuses. | The exact event that `kilo run` emits on abort in 7.8.40 is **[unknown]**; `GET /session/status` alone is insufficient (permission-blocked sessions). |
| `unresolved` | HTTP 4xx/5xx; no response; status still `busy` after the grace period; `kilo run` still alive after the grace period; or `step_finish`/`error` shows work continuing. Record and leave the process to exit by itself (D1). | Do not escalate to `kilo daemon stop`, `session delete`, `taskkill` or any signal. |

For the ACP path, `terminated_confirmed` would be the `session/prompt` response with `StopReason::Cancelled`
(plus the idle `state_update` in the v2 schema); the same rule applies: the notification is not proof until the
cancelled stop reason arrives. **[documented]**

---

## 6. Risks

- **Orphaned or lingering processes.** A cancel that stops only the model loop can leave the CLI process alive
  (especially with a persistent stream-json stdin). D1 forbids killing it. DCC must therefore treat "process still
  alive after the cancel deadline" as `unresolved`, keep the run record and worktree unusable for a fresh worker,
  and wait for the process to exit on its own; it must not escalate to a signal. **[verified here: D1 + source]**
- **Partial worktree state.** Aborting in the middle of a tool call can leave uncommitted edits, a staged index or
  a partially applied patch. The runner's completion path must record `git rev-parse HEAD` and dirty-file count and
  must not treat an interrupted run as worker success, even if the provider exits `0`. **[verified here: source
  records head/dirty]**
- **Billing continues or completes.** `--max-budget-usd` is a client-side estimate and can be overshot; an
  acknowledged-but-ignored Claude interrupt lets the turn run and bill in full (third-party race report); a Kilo
  abort propagates after the current provider request may already have been billed. Cancellation is best-effort,
  not a refund. **[documented + third-party + unknown for exact billing]**
- **Session store left "running".** Kilo's abort does not clear pending permission requests and a session can keep
  reporting `busy` (issue #15001, 7.8.8, **[third-party]**); Claude's session store may keep a session that never
  produced a result. A later resume must not assume the session is clean; the interrupted turn should be treated as
  a new attempt. **[documented + third-party + unknown]**
- **D1 conflicts.** `SIGINT`/`SIGTERM`, `taskkill`/`Stop-Process`, `claude stop|kill`, `kilo daemon stop` and any
  server shutdown are process termination. Only the provider-level cancellation surfaces (`control_request`
  interrupt, `POST /session/:id/abort`, ACP `session/cancel`) are candidates. `claude stop` is explicitly blocked
  on an owner decision because its help text says "Stop a background session" and its alias is `kill`.
  **[verified here: D1 + help]**
- **Server lifecycle.** Adding `kilo serve` or the daemon to reach abort means DCC owns a long-lived process it may
  not terminate. Supervisor restarts would orphan it; the janitor detects but never kills. This cost must be
  weighed against the `--port` embedded-server probe. **[verified here: D1 + source]**
- **Port/endpoint trust.** A loopback HTTP abort has no per-call authentication unless `KILO_SERVER_PASSWORD` is
  set (the `kilo run` help names that default). A random free port reduces, but does not eliminate, another local
  process calling abort. **[verified here: help]**

---

## 7. Recommendation for DCC

**Recommendation, in order:**

1. **Claude: prototype the stream-json `interrupt` control request first.** It is the only found mechanism that is
   an on-demand, provider-level cancel, needs no server/background mode, and does not signal a process. It fits the
   existing `--output-format stream-json` and requires only that the architect runner keep stdin open and send
   `{"type":"control_request","request_id":"…","request":{"subtype":"interrupt"}}` while reading
   `control_response` and the terminal `result`. Keep `--max-turns` as an independent bounded stop and add it now
   as cheap defence-in-depth. **[documented; not verified here]**

   Must be verified live on 2.1.336 before adoption:
   - the control request is accepted when the run is launched with `--input-format stream-json` and the prompt is
     sent as a stream-json user message (not as a text file);
   - `control_response` arrives with the matching id, and the turn ends with `error_during_execution` /
     `terminal_reason` `aborted_streaming` or `aborted_tools`;
   - the process then exits by itself after EOF/next result, and the exit code is recorded;
   - the early-interrupt race (issue #98713) is reproduced or ruled out, and whether a re-send after `system/init`
     is needed;
   - interrupt while a permission prompt is open;
   - no duplicate commits or partial files are treated as success.

2. **Kilo: prototype `kilo run --port <free>` + `POST /session/<id>/abort` first.** It keeps the current
   detached-run shape and avoids a long-lived server. **Not verified here:** that the embedded server binds the
   requested port on loopback, that a second process can reach it, that `sessionID` from the first JSON event is
   the right id, and that `kilo run` exits by itself after abort. If the embedded server is not reachable, the
   documented fallback is `kilo serve --port <n>` + `kilo run --attach http://127.0.0.1:<n>`, but that introduces a
   server lifecycle that D1 does not let DCC end; it needs an owner decision before implementation.
   **[documented + unknown]**

   Must be verified live on 7.8.40:
   - `kilo run --port N` actually listens on `127.0.0.1:N` (and with what host binding);
   - `POST /session/<id>/abort` returns `true` and which `scope` (`session` vs `tree`) is correct for workers
     that spawn subagents;
   - `GET /session/status` transitions out of `busy`, and what final JSON line(s) the run emits;
   - the `kilo run` process exits by itself, with which exit code, and how long after the abort;
   - behaviour when the session is waiting on a permission prompt (issue #15001);
   - behaviour with two concurrent workers on different worktrees but the same Kilo project id (the project id is
     the repository root commit), and with a random vs fixed port.

3. **Do not adopt** `SIGINT`/`SIGTERM`, `taskkill`/`Stop-Process`, `claude stop|kill`, `kilo daemon stop`,
   `kilo session delete`, or server shutdown as cancellation. They either terminate processes (D1) or are
   destructive rather than cancelling.

4. **Keep cancellation best-effort and observable.** Record `cancel.state` with the mechanism and the exact
   evidence, never infer `terminated_confirmed` from an acknowledgement, and leave an `unresolved` run to exit on
   its own. This is the only design consistent with D1 while the providers' abort semantics are unverified.

**Explicitly not verified here:** every provider-side effect in items 1 and 2. This session only produced `--help`,
`--version` and documentation evidence; no provider run, server, background session or abort call was executed.
**[verified here: scope statement]**

---

## 8. Evidence appendix

### 8.1 Provider commands run (all exit 0 unless stated)

| Command | Exit | What it established |
|---|---|---|
| `claude --version` | 0 | `2.1.336 (Claude Code)` |
| `kilo --version` | 0 | `7.8.40` |
| `claude --help` | 0 | flags/commands, including `--bg`, `stop\|kill`, `--input-format`, `--max-budget-usd` |
| `claude agents --help` | 0 | `--json`, `--all` |
| `claude stop --help` | 0 | stop text |
| `claude attach --help` | 0 | session keeps running |
| `claude logs --help` | 0 | recent terminal output |
| `claude rm --help` | 0 | destructive removal, `--discard-unpushed` |
| `claude respawn --help` | 0 | restart a background session |
| `kilo --help` | 0 | top-level commands (`serve`, `attach`, `session`, `daemon`, `acp`) |
| `kilo help` | 0 | full command list |
| `kilo run --help` / `kilo help run` | 0 | `--format`, `--attach`, `--port`, `--dir`, no cancel flag |
| `kilo serve --help` / `kilo help serve` | 0 | headless server entry, `--port`, `--hostname` |
| `kilo session --help` / `kilo help session` | 0 | only `list`, `delete` |
| `kilo attach --help` | 0 | attach to a server |
| `kilo daemon --help` | 0 | `start/status/stop/restart`, `--json`, `--foreground` |
| `kilo acp --help` | 0 | ACP server entry |
| `kilo help debug` | 0 | debugging commands (not used) |

Repository inspection (`ls`, `grep`, `git status`, `git rev-parse`) was read-only and exited 0 except for absent-path
`ls` probes (exit 2), which changed nothing.

### 8.2 Official sources cited

- Claude Code CLI reference: <https://code.claude.com/docs/en/cli-reference>
- Claude Code headless / programmatic: <https://code.claude.com/docs/en/headless>
- Claude Agent SDK streaming input: <https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode>
- Claude Agent SDK TypeScript reference (interrupt, capabilities): <https://code.claude.com/docs/en/agent-sdk/typescript>
- Claude Agent SDK Python wire types: <https://github.com/anthropics/claude-agent-sdk-python/blob/main/src/claude_agent_sdk/types.py>
- Claude Code interactive mode / keybindings: <https://code.claude.com/docs/en/interactive-mode>,
  <https://code.claude.com/docs/en/keybindings>
- Claude interrupt race report (third-party): <https://github.com/anthropics/claude-code/issues/98713>
- Kilo CLI runtime architecture: <https://kilo.ai/docs/contributing/architecture/cli-runtime>
- Kilo server session routes at v7.8.40:
  <https://raw.githubusercontent.com/Kilo-Org/kilocode/v7.8.40/packages/opencode/src/server/routes/instance/httpapi/groups/session.ts>
  and `.../handlers/session.ts`
- Kilo server migration issue (abort instead of SIGTERM): <https://github.com/Kilo-Org/cloud/issues/305>
- Kilo permission-prompt/busy issue: <https://github.com/Kilo-Org/kilocode/issues/15001>
- Agent Client Protocol `session/cancel`: <https://agentclientprotocol.com/protocol/v1/schema>,
  <https://agentclientprotocol.com/protocol/v1/prompt-turn>
- Project records: `docs/operations/PROVIDER_CAPABILITIES.md`, `docs/DECISIONS.md` D1/D14,
  `docs/architecture/DCC-01_STATE_AND_EVENTS.md` §4.
