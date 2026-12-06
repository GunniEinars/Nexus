# Codex CLI non-interactive adapter groundwork (R2D)

Research note for mission R2 task D, accessed **2026-12-06**. Codex CLI is **not installed** on this host, so
nothing here was produced by running Codex: no `--help`/`--version`, no `codex exec`, no login, no network
provider call and no session. Every statement is labelled:

- **[source]** — read directly in the pinned open-source repository at the release tag below.
- **[documented]** — stated by the official OpenAI Codex documentation.
- **[inferred]** — a conclusion from the source or docs that was not exercised here and is not promised by
  either.
- **[blocked]** — cannot be established without installing Codex and completing a login on this host.

## 1. Version, source and release

| Item | Value |
|---|---|
| Repository | <https://github.com/openai/codex> (Apache-2.0) |
| Release | **0.174.0** |
| Tag | `rust-v0.174.0` |
| Commit | `2d42293d1d32079068f1e4ed8aa70fdbf146ec01` (annotated tag object `1aa9d8b4d3737552402b954ea6cd8a83e8307605`) |
| Published | 2026-12-04 |
| Event schema | <https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/exec/src/exec_events.rs> |
| JSONL emitter | <https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/exec/src/event_processor_with_jsonl_output.rs> |
| Exec flags | <https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/exec/src/cli.rs> and <https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/utils/cli/src/shared_options.rs> |
| Official docs | <https://developers.openai.com/codex/noninteractive>, <https://developers.openai.com/codex/developer-commands>, <https://developers.openai.com/codex/auth> |
| Docs access date | 2026-12-06 |

The documentation site is not versioned; the pinned tag is treated as authoritative for event names and flags,
with the docs used for intent and the sample stream. `docs/exec.md` in the repository is only a pointer to the
documentation site **[source]**.

## 2. Non-interactive mode

`codex exec [OPTIONS] [PROMPT]` runs one non-interactive session **[documented]**. `codex exec resume` and
`codex exec fork` are subcommands, and `codex exec review` reviews a diff **[source]**.

Key documented behaviour:

- The prompt is a positional argument. If it is absent, or `-`, instructions are read from stdin. If stdin is
  piped *and* a prompt argument is present, the stdin text is appended as a `<stdin>` block **[source]**.
- Without `--json`, progress goes to stderr and the final agent message to stdout **[documented]**.
- `--json` (alias `--experimental-json`) prints every exec event to stdout as JSON Lines **[source,
  documented]**.
- `-o/--output-last-message <FILE>` also writes the final agent message to a file **[source, documented]**.
- `--output-schema <FILE>` asks for a final response matching a JSON Schema **[source, documented]**.
- Codex refuses to run outside a Git repository unless `--skip-git-repo-check` is passed **[documented, source]**.
- `--ephemeral` runs without persisting session files; `--ignore-user-config` skips `$CODEX_HOME/config.toml`
  (auth still uses `CODEX_HOME`); `--ignore-rules` skips execpolicy rules; `--trust` persists project trust
  **[source]**.
- Local `codex exec` loads project configuration and project-defined hooks only for trusted projects, even in a
  writable sandbox; `--trust` saves trust **[documented]**.

## 3. JSONL event stream (`codex exec --json`)

The stream is one JSON object per line. `exec_events.rs` defines the complete top-level enum **[source]**:

| `type` | Required fields | Meaning |
|---|---|---|
| `thread.started` | `thread_id` | First event; the thread/session id used for resume |
| `turn.started` | none | A prompt turn began |
| `turn.completed` | `usage` | Turn reached a successful terminal state |
| `turn.failed` | `error: {message}` | Turn reached a failed terminal state |
| `item.started` | `item` | An item entered an in-progress state |
| `item.updated` | `item` | An item changed while running |
| `item.completed` | `item` | An item reached a terminal state |
| `error` | `message` | Unrecoverable error emitted directly by the stream |

A `ThreadItem` is `{id, type, ...type-specific fields}`. The item types and their serialized fields **[source]**:

| `item.type` | Fields |
|---|---|
| `agent_message` | `text` |
| `reasoning` | `text` (a reasoning summary; the source drops an empty summary) |
| `command_execution` | `command`, `aggregated_output`, `exit_code` (nullable), `status` |
| `file_change` | `changes: [{path, kind}]`, `status`; `kind` is `add`, `delete`, `update` |
| `mcp_tool_call` | `server`, `tool`, `arguments`, `result` (nullable), `error` (nullable), `status` |
| `collab_tool_call` | `tool`, `sender_thread_id`, `receiver_thread_ids`, `prompt`, `agents_states`, `status` |
| `web_search` | `id`, `query`, `action`, optional `results` |
| `todo_list` | `items: [{text, completed}]` |
| `error` | `message` (non-fatal error surfaced as an item) |

Status vocabularies **[source]**: command execution `in_progress | completed | failed | declined`; file change
`in_progress | completed | failed`; MCP tool call and collab tool call `in_progress | completed | failed`.
`item.started`/`item.updated` are emitted for command and tool items; `agent_message` and `reasoning` appear only
as `item.completed`; `file_change` is documented in source as emitted only as completed. The emitter also turns
config warnings/deprecations into `item.completed` `error` items and model reroutes into error items **[source,
inferred mapping detail]**.

`turn.completed.usage` fields **[source]**: `input_tokens`, `cached_input_tokens`,
`cache_write_input_tokens` (serde default), `output_tokens`, `reasoning_output_tokens`. The emitter fills it from
the **last cumulative `ThreadTokenUsage` total**, so it is not necessarily a per-turn delta **[inferred from
source]**. No cost or currency is present.

The official non-interactive page gives this sample **[documented]**:

```json
{"type":"thread.started","thread_id":"0199...-81c0-7800-8...-bbab2a035a53"}
{"type":"turn.started"}
{"type":"item.started","item":{"id":"item_1","type":"command_execution","command":"bash -lc ls","status":"in_progress"}}
{"type":"item.completed","item":{"id":"item_3","type":"agent_message","text":"Repo contains docs, src, and examples directories."}}
{"type":"turn.completed","usage":{"input_tokens":24763,"cached_input_tokens":24448,"output_tokens":122,"reasoning_output_tokens":0}}
```

Event lines carry **no timestamp** in the schema **[source]**, so a consumer must stamp ingestion time.

## 4. Thread/session ids and resume

- `thread.started.thread_id` is the session identity; the source comment says it "can be used to resume the
  thread later" **[source]**. Exec item ids (`item_N`) are per-run and are not session ids **[source]**.
- `codex exec resume [--last] [SESSION_ID] [PROMPT]` continues a previous non-interactive session; `--last`
  picks the newest recorded session and `--all` disables cwd filtering when selecting **[source, documented]**.
  A specific id can be a UUID or a thread name; UUIDs take precedence **[source]**.
- Resume reuses the saved working directory, workspace roots and sandbox; `-C/--cd` or `--sandbox` must appear
  before `resume` to override them, and `--add-dir` adds a workspace root to the saved set **[documented]**.
- `--ephemeral` avoids persisting session files **[documented, source]**.
- Sessions live under Codex state (`CODEX_HOME`, default `~/.codex`); the exact on-disk layout is version-specific
  and is **[blocked]** without an installation. The CLI is the supported resume interface, not direct file access.

## 5. Model and reasoning-effort flags

- `-m/--model <string>` overrides the configured model **[source, documented]**; example in the docs is a
  `gpt-…` model id **[documented]**.
- `-c/--config key=value` overrides configuration values; values parse as JSON when possible, otherwise remain
  strings **[source, documented]**. The reasoning-effort key is `model_reasoning_effort` **[source]**.
- `-p/--profile <name>` layers `$CODEX_HOME/<name>.config.toml` on the base config **[source]**.
- The source enum for reasoning effort contains `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`,
  `ultra`, `persistent`, plus a future `custom` value; `medium` is the enum default **[source]**. A given model
  may accept only a subset, and the docs do not promise every value for every model **[inferred]**.
- `--oss` / `--local-provider` select a local open-source provider **[source, documented]** and are outside the
  OpenAI adapter scope here.

Example, source-derived shape (not executed):

```
codex exec --json --sandbox workspace-write -m <model> -c model_reasoning_effort=high "task"
```

## 6. Sandbox and approval flags

Pinned source and docs agree on **[source, documented]**:

| Flag | Values / effect |
|---|---|
| `--sandbox, -s` | `read-only | workspace-write | danger-full-access`; selects the policy for model-generated shell commands. `codex exec` defaults to **read-only** **[documented]** |
| `--dangerously-bypass-approvals-and-sandbox`, alias `--yolo` | no approvals and no sandbox; only inside an externally sandboxed environment |
| `--approve-for-me`, alias `--not-so-yolo` | automatic approval review with `on-request` and `workspace-write`; conflicts with `--sandbox` and the bypass flag |
| `-C/--cd` | working root for the agent |
| `--add-dir` | extra writable directories alongside the primary workspace |
| `--trust` | persist project trust, including MCP commands outside the sandbox; does not override an explicitly untrusted project |
| `--dangerously-bypass-hook-trust` | run enabled hooks without persisted trust; only for automation that already vets hook sources |

`--full-auto` is **no longer supported**; the docs say to use `--sandbox workspace-write` (or
`--approve-for-me`) instead **[documented]**.

`--ask-for-approval, -a` with `on-request | never` is listed in the official CLI reference **[documented]** and
is defined on the interactive CLI in tag 0.174.0 **[source: `codex-rs/tui/src/cli.rs`]**. The same tag's shared
options used by `codex exec` expose `--sandbox`, `--approve-for-me`, the bypass flag, `--cd`, `--add-dir` and
`--worktree`, but not `-a` **[source: `codex-rs/utils/cli/src/shared_options.rs`]**. The safe statement is:
`-a` is documented and available interactively; whether `codex exec -a` parses in a particular build is
**[blocked]** until an installed binary is checked. For exec, the documented approval-relevant switches above
are sufficient for adapter design; an approval policy can also be set with
`-c approval_policy=...` **[source: config override path]**.

## 7. Cancellation and exit codes

- The pinned exec loop installs a `tokio::signal::ctrl_c()` handler. On Ctrl-C/SIGINT it sends an app-server
  `turn/interrupt` request for the current thread/turn, then continues reading events **[source]**.
- If the turn ends with `turn.status = interrupted`, the emitter shuts down and the exec loop sets
  `error_seen`, then calls `std::process::exit(1)` **[source]**. A failed turn does the same **[source]**.
- There is no explicit SIGTERM handler in the exec loop **[source]**; a SIGTERM therefore has the platform
  default effect **[inferred]**.
- On normal turn completion the process exits 0 after `client.shutdown()` and optional final-message output
  **[inferred from source]**. Fatal setup/auth errors call `exit(1)` at several sites **[source]**. No official
  exit-code table was found **[documented absence]**.
- Codex does not expose a stable in-band cancel command on stdout; cancellation is the OS signal handled by the
  CLI **[inferred]**. For NEXUS this means the D34 owned-job mechanism can stop a Codex run it started, but the
  adapter must not assume a graceful `cancel.state=acknowledged` equivalent.

Windows-specific signal delivery and whether Ctrl-C reaches the handler when stdin/stdout are redirected are
**[blocked]** without a live run.

## 8. Authentication modes and credential locations

Two sign-in methods are documented **[documented]**:

1. **ChatGPT login** — the default browser flow (`codex login`), using an eligible Plus, Pro, Business, Edu or
   Enterprise plan. Usage follows the workspace plan and its data controls.
2. **API key** — pipe the key to `codex login --with-api-key` (`printenv OPENAI_API_KEY | codex login
   --with-api-key`). Usage is billed at standard OpenAI API rates and follows the API organisation's retention
   settings. For a single run the docs also show setting `OPENAI_API_KEY` inline for that invocation.

There is also a ChatGPT **access-token** path (`codex login --with-access-token`, token from stdin) for trusted
non-interactive workspace workflows **[documented, source]**.

- `codex login status` shows the active method; `codex logout` clears credentials **[documented, source]**.
- Cached credentials live in **`CODEX_HOME/auth.json`** (default `~/.codex/auth.json`) or, when configured, an
  OS credential store. `CODEX_HOME` changes the Codex state directory; auth still uses it even with
  `--ignore-user-config` **[source, documented]**.
- `cli_auth_credentials_store` controls the store: `file` (`CODEX_HOME/auth.json`, default), `keyring` (fail if
  unavailable), `auto` (keyring if available, else file), `ephemeral` (memory only) **[source,
  documented]**. Treat `auth.json` as a password: it contains access tokens **[documented]**.
- `forced_login_method = "chatgpt" | "api"` and `forced_chatgpt_workspace_id` can enforce a method or workspace
  **[documented]**.
- The auth file and OS keyring are **not** read by this research or by the normalizer, and must never be
  committed or copied into NEXUS state.

Billing and account choice are owner decisions: the two methods have different billing and data-handling
consequences **[documented]**.

## 9. What the normalizer implements

`src/command_center/normalize_codex.py` maps one parsed line to DCC v1 events through
`contracts.RunContext`:

| Codex event/item | DCC events |
|---|---|
| first `thread.started` | `session.started`; set `ctx.session_id` from `thread_id` |
| later `thread.started` with a different id | `session.resumed`; update `ctx.session_id` |
| `turn.started` | nothing |
| `turn.completed` | `step.completed` (`reason: turn_completed`) + `usage.observed` (`cost_basis: unknown`, token fields from `usage`) |
| `turn.failed` | `error.provider` (`category: turn_failed`, message as content) + `step.completed` (`reason: turn_failed`) |
| `item.started/updated/completed` + `agent_message` | completed: `message.final` (`role`, `chars`, text as content) |
| same + `reasoning` | completed: `reasoning.observed` (`chars` only; reasoning text not copied) |
| same + `command_execution` | `tool.started` / `tool.progress` / `tool.completed` (`tool: command_execution`, `call_id`, `status`, `exit_code` on completion); command and output never copied |
| same + `file_change` | tool events (`tool: file_change`, `status`, bounded `paths` only) |
| same + `mcp_tool_call` | tool events (`tool: mcp_tool_call`, `server`, `mcp_tool`, status); arguments/results/errors never copied |
| same + `collab_tool_call` | tool events (`tool: collab_tool_call`, `collab_tool`, status); prompt/messages never copied |
| same + `web_search` | tool events (`tool: web_search`, status, `query_chars` only); query/results never copied |
| same + `error` | `error.provider` (`category: item_error`, message as content) |
| same + `todo_list` or unknown item type | bounded `provider.unknown` |
| top-level `error` | `error.provider` (`category: provider_error`, message as content) |
| unknown top-level `type` | bounded `provider.unknown` (`provider_type`, sorted key names) |

Deliberate limitations: event lines have no timestamps, so `observed_at_utc` is ingestion time; no cost/currency
is emitted because Codex reports tokens only; no tool input/output, MCP arguments/results, web queries, collab
prompts or reasoning text is copied; `todo_list` is reported, not interpreted.

## 10. Blocked by the missing installation/login, and owner approvals needed

**Blocked here [blocked]:**

- No installed Codex binary, so `--help`, `--version`, actual flag parsing (especially `codex exec -a`), model
  catalogue, default model, and the exact Windows signal/exit behaviour were not observed.
- No login and no billed/provider call, so ChatGPT vs API-key flows, credential file contents/location after
  login, token refresh, and real billing/usage metadata were not exercised.
- No session created, so the on-disk session/rollout layout, resume output and `--ephemeral` effects were not
  observed.
- JSONL fixtures are documentation/source-derived, not captured. Real event ordering, extra item types,
  warnings and error shapes may differ.

**Owner approval NEXUS would need before an adapter can go live:**

1. **Install source and version.** Preferred: the official standalone installer for Windows (or the pinned
   GitHub release asset) rather than a global package manager; pin **Codex 0.174.0 / commit
   `2d42293d1d32079068f1e4ed8aa70fdbf146ec01`**, record the asset URL and SHA-256, and install user-space
   without elevation (AGENTS rule 2).
2. **Login method and billing.** Choose ChatGPT-plan login or an API key, and explicitly authorize the
   resulting billing/usage (ChatGPT plan vs standard API rates). Decide whether credentials live in the OS
   keyring or `CODEX_HOME/auth.json`, and require `CODEX_HOME` isolation for NEXUS runs.
3. **Network and model policy.** Approve network egress, the model id, `model_reasoning_effort`, and whether
   Codex may be used as a worker and/or principal.
4. **Sandbox/approval/cancellation policy.** Approve the sandbox mode (`workspace-write` vs read-only), approval
   mechanism (`--approve-for-me`, config `approval_policy`, or none), whether `--skip-git-repo-check` is needed,
   and confirm that NEXUS may cancel only a run it started through its owned job (D34), never by PID.
5. **Data handling.** Confirm that Codex's provider-side retention differs between ChatGPT login and API key, and
   that no raw transcript, `auth.json`, or session store is ever committed or ingested into NEXUS events.

## 11. Follow-ups for registry integration (outside R2D scope)

- Add `"codex"` to `contracts.SOURCES` and `normalize.NORMALIZERS` with a version bump and a registry test.
- Decide the exec launch command and prompt delivery (argument vs stdin), `--json`, `-C` to the worktree,
  `--sandbox`, `--ephemeral`, and event-vs-stderr handling in the ingester.
- Add captured fixtures after an approved installed run and compare them with the documentation-derived ones.
- Record the adapter decision in `docs/DECISIONS.md`; R2D's write scope excludes that file.
