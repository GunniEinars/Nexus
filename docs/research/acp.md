# Agent Client Protocol (ACP) — research note (R1D)

Research note for mission R1 task D. Accessed **2026-12-06**. This note records the official protocol, what the
installed harnesses on this host expose, the local project evidence, and exactly which part of ACP the NEXUS
client (`src/command_center/acp.py`) implements and which it refuses. No provider session, prompt, login, server
or network API call was made for this note; only `--help` on installed CLIs and read-only documentation retrieval
were used.

## 1. Official specification and repository

- Specification: <https://agentclientprotocol.com/> (the protocol pages begin at
  <https://agentclientprotocol.com/protocol/v1/overview>).
- Repository: <https://github.com/agentclientprotocol/agent-client-protocol> (Apache-2.0).
- Schema artifacts: `schema/v1/schema.json` and `schema/v2/schema.json` in that repository.
- Protocol version described here: **v1**, the stable version. The repository README says, accessed
  2026-12-06: "The current stable ACP protocol version is `1`." The site also publishes a v2 preview; NEXUS
  implements v1 only.

### Transport

ACP is JSON-RPC 2.0. The only currently defined transport is **stdio**
(<https://agentclientprotocol.com/protocol/v1/transports>):

- the client launches the agent as a subprocess;
- the agent reads JSON-RPC messages from `stdin` and writes them to `stdout`;
- messages are UTF-8, delimited by `\n`, and **must not** contain embedded newlines;
- one message per line, no length-prefix framing;
- the agent may log to `stderr`; it **must not** write non-ACP data to `stdout`.

A remote Streamable HTTP transport is still an RFD. Kilo's `acp --help` also exposes `--port` / `--hostname`
(below), but NEXUS uses the spec's stdio transport only.

## 2. Protocol surface

### Client → agent methods

| Method | Purpose | NEXUS client |
|---|---|---|
| `initialize` | Negotiate `protocolVersion` and exchange `clientCapabilities` / `agentCapabilities`; both sides send `clientInfo` / `agentInfo`. | **Implemented** for version 1. |
| `session/new` | Create a session from an absolute `cwd` and a list of MCP servers; returns `sessionId`. | **Implemented** (`mcpServers: []`). |
| `session/prompt` | Send a prompt (`ContentBlock[]`) and wait for a stop reason while `session/update` notifications stream. | **Implemented** for one text block. |
| `session/cancel` | Notification that cancels the ongoing turn; the agent must answer the original `session/prompt` with `cancelled`. | **Implemented**. |
| `session/load`, `session/resume`, `session/close`, `session/set_mode`, `authenticate`, `logout` | Optional session/auth methods behind advertised capabilities. | Not implemented (out of scope for R1D). |
| `session/set_config_option`, `session/set_model` | Optional session configuration. | Not implemented. |

Stop reasons defined by v1: `end_turn`, `max_tokens`, `max_turn_requests`, `refusal`, `cancelled`.

### `session/update` notifications

The `params.update.sessionUpdate` field selects the variant. The complete v1 set documented at
<https://agentclientprotocol.com/protocol/v1/prompt-turn> is: `user_message_chunk`, `agent_message_chunk`,
`agent_thought_chunk`, `subagent_update`, `session_message`, `session_message_chunk`, `tool_call`,
`tool_call_update`, `plan`, `plan_update`, `plan_removed`, `available_commands_update`, `current_mode_update`,
`config_option_update`, `session_info_update`, `usage_update`, `notice`, `compaction_update`,
`compaction_summary_chunk`.

- Message chunks carry a `content` ContentBlock; text is `{"type": "text", "text": "..."}`.
- `tool_call` carries `toolCallId`, `title`, optional `name`, `kind`, `status`, `content`, `locations`,
  `rawInput`, `rawOutput`. `tool_call_update` carries `toolCallId` and any changed fields; statuses are
  `pending`, `in_progress`, `completed`, `failed`.
- `plan` carries `entries[]` with `content`, `priority` and `status`.

### Agent → client requests

| Method | Purpose | NEXUS client |
|---|---|---|
| `session/request_permission` | Ask the user/client to select one of the offered permission options (`allow_once`, `allow_always`, `reject_once`, `reject_always`); the response is `{"outcome": {"outcome": "selected", "optionId": ...}}` or `{"outcome": {"outcome": "cancelled"}}`. | **Implemented**: answered by an injected policy; default denies. |
| `fs/read_text_file`, `fs/write_text_file` | Client-side file access. | **Refused** with JSON-RPC `-32601`; no `fs` capability is advertised. |
| `terminal/create`, `terminal/output`, `terminal/wait_for_exit`, `terminal/kill`, `terminal/release` | Client-side command execution. | **Refused** with JSON-RPC `-32601`; no terminal capability is advertised. |
| `elicitation/create` | Structured user input. | Out of scope; also refused. |

All client-side file-system and terminal methods are optional capabilities. NEXUS advertises
`clientCapabilities.fs.readTextFile=false`, `fs.writeTextFile=false`, `terminal=false`, so a conforming agent
must not call them; if one does anyway, the client still refuses with a JSON-RPC error rather than executing
anything.

## 3. What the installed harnesses expose on this host

Only `--help` was run, with the exact executable paths already installed here. No login, prompt, server,
provider call or installation was involved. The Kilo help banner contains a generated `run_id`; it is omitted.

| Exact command | Exit | Result |
|---|---|---|
| `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe --help` | 0 | Banner reports `version=7.8.40`; the command list includes `kilo acp   start ACP (Agent Client Protocol) server`. |
| `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe acp --help` | 0 | "`kilo acp` — start ACP (Agent Client Protocol) server". Options include `--print-logs`, `--log-level`, `--pure`, `--port` (default `0`), `--hostname` (default `127.0.0.1`), `--mdns`, `--cors`, `--cwd`. This entry point is the ACP agent. |
| `C:/Users/goe/.local/bin/claude.exe --help` | 0 | 312 lines; no `acp`, `agent client protocol` or ACP entry point is listed. Claude Code's version is not printed by `--help`; the project record (`docs/operations/PROVIDER_CAPABILITIES.md`) says 2.1.336, but that was not re-measured here because this task restricted the probes to `--help`. |

**Conclusion:** of the two qualified harnesses on this host, only **Kilo 7.8.40** exposes an ACP server entry
point. Claude Code 2.1.336's CLI help does not advertise one.

## 4. Local project evidence (not re-run here)

These versioned local records are the reason the ACP path is being implemented:

- `docs/operations/probes/kilo_acp_cancel_probe.py` spawns `kilo acp` with binary `stdin`/`stdout` pipes and
  speaks newline-delimited JSON-RPC: `initialize` with `protocolVersion: 1` and
  `clientCapabilities.fs` false / `terminal: false`, then `session/new` with `cwd` and `mcpServers: []`, then
  `session/prompt`, then `session/cancel` after the first matching update, and finally reads the prompt's
  `stopReason`. That is the wire shape `acp.py` implements, with an injected launcher instead of `kilo acp`.
- `docs/research/PROVIDER_CANCELLATION.md` §4.1(e) records `kilo acp --help` and the ACP `session/cancel`
  contract from the official schema (cancel is a notification; the turn must end with `StopReason::Cancelled`).
- `config/adapters/kilo.json` records the 2026-12-05 ACP qualification: `protocol_version: 1`,
  `cancel.method: session/cancel`, `result: stopReason=cancelled`, measured latency 293 ms / 425 ms, and
  `session/load` retaining model/effort/history. `remote_stop_confirmed` is false, so cancellation is best
  effort as in the rest of DCC.
- The probe's permission handling answered `{"outcome": {"outcome": "cancelled"}}`; `acp.py` generalises that
  into the configurable deny-by-default policy described above.

**What remains unknown:** whether Kilo 7.8.40's ACP implementation is fully v1-conformant beyond the fields the
probe exercised, how it behaves with multiple concurrent sessions, and whether every optional update variant in
the v1 table above is emitted. The NEXUS client treats unmapped variants as bounded `provider.unknown` events,
so new variants cannot crash a turn.

## 5. Implementation decisions in `src/command_center/acp.py`

- **Transport:** one JSON object per line over binary pipes; a background reader thread feeds a queue; requests
  are matched by JSON-RPC id. Writes are UTF-8 and newline-terminated.
- **Bounds:** a stdout line longer than `max_message_bytes` (default 1 MiB) is discarded without unbounded
  buffering, counted in `oversize_lines`, emitted as an `error.provider` event with category
  `oversize_message` when an event sink is active, and raised as `AcpMessageTooLargeError`.
- **Malformed input:** invalid JSON lines are skipped and counted in `invalid_json_lines`; unexpected response
  ids are ignored and counted.
- **Failure paths:** a response timeout raises `AcpTimeoutError`; agent EOF mid-call raises `AcpClosedError`
  with the exit code when known. Neither path can hang the caller.
- **Permissions:** `permission_policy(request)` returns an offered `optionId` to select or `None`. The default
  `deny_all` returns `None`; the client selects a reject option if the agent offered one and otherwise answers
  `cancelled`. A policy that returns an id the agent did not offer is treated as a denial (it cannot be used to
  invent approval).
- **Client-side methods:** every `fs/*`, `terminal/*` and unknown client request is answered with JSON-RPC
  error `-32601`; no file or command is touched.
- **Normalized events:** built with `contracts.RunContext` and the same kinds/payload names as
  `normalize_kilo.py` (`message.final`, `reasoning.observed`, `tool.started`, `tool.progress`,
  `tool.completed`, `error.provider`, `provider.unknown`). `contracts.KINDS` has no `plan` kind and
  `contracts.py` is outside this task's write scope, so a `plan` update maps to `reasoning.observed` carrying
  the entry count and total text length, never the plan text. Tool output, `rawInput` and `rawOutput` are never
  copied.
- **Process lifecycle:** the caller injects the launcher; `acp.py` never starts, signals or terminates any
  process it did not start through that launcher. `close()` closes stdin and ends only the injected agent
  process, which is the object the caller handed in.

## 6. Sources

- Protocol overview: <https://agentclientprotocol.com/protocol/v1/overview>
- Transports: <https://agentclientprotocol.com/protocol/v1/transports>
- Initialization: <https://agentclientprotocol.com/protocol/v1/initialization>
- Session setup: <https://agentclientprotocol.com/protocol/v1/session-setup>
- Prompt turn and stop reasons: <https://agentclientprotocol.com/protocol/v1/prompt-turn>
- Tool calls and permission requests: <https://agentclientprotocol.com/protocol/v1/tool-calls>
- File-system methods: <https://agentclientprotocol.com/protocol/v1/file-system>
- Terminal methods: <https://agentclientprotocol.com/protocol/v1/terminals>
- Repository / schema: <https://github.com/agentclientprotocol/agent-client-protocol>
- Local: `docs/operations/probes/kilo_acp_cancel_probe.py`, `docs/research/PROVIDER_CANCELLATION.md`,
  `config/adapters/kilo.json`, `docs/operations/PROVIDER_CAPABILITIES.md`.
