# Pi `--mode json` fixtures

**Documentation-derived, not captured runs.** Pi (`earendil-works/pi`) is not installed on this workstation. No `pi`
invocation, login, provider call or session was made. Every value (`id`, timestamps, tool names, texts, token counts,
cost) is synthetic. The event **names and field names** come from the pinned upstream documentation; these files must
not be mistaken for measured provider output.

## Pinned source

- Repository: <https://github.com/earendil-works/pi>
- Release: **v1.8.0** (2026-12-03), tag `v1.8.0`, commit `867444aa64f64a5dd69efe74a620530fa5fd37ea`
- JSON mode and event stream:
  <https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/json.md>
- CLI flags and stdin prompt:
  <https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/cli.md>
- Message/content/usage types:
  <https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/message-types.md>
- Provider key variables:
  <https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/providers.md>
- Process variables:
  <https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/environment-variables.md>
- Repository research note: `docs/research/lightweight-harnesses.md` §2 and
  `docs/research/harnesses/lightweight-harness-source-study.md` §2.8/§5
- Access date for all of the above: **2026-12-06** (web access worked in this session)

## Files

| Fixture | Derivation (documentation-derived) | What it covers |
|---|---|---|
| `pi_1.8.0_run.jsonl` | `docs/json.md` "Event sequence" and "Message events"; `docs/message-types.md` `AssistantMessage`/`Usage`/`ToolCall` | One successful tool-using run: session header, `agent_start`, `turn_start`, user messages (ignored), assistant `message_end` with text/thinking/tool call/usage, `tool_execution_start/end`, `turn_end`, final assistant text, `agent_end`, `agent_settled` |
| `pi_1.8.0_tools.jsonl` | `docs/json.md` "Tool execution events" and "Queue and state events" | `tool_execution_start/update/end` with an error and `durationMs`, a `toolResult` message, a `queue_update`, and an undocumented event type; args/result text must never be copied |
| `pi_1.8.0_failures.jsonl` | `docs/json.md` "Retry events"; `docs/message-types.md` `stopReason: "error"` and `errorMessage`; `docs/json.md` "RPC-only events" `extension_error` | `auto_retry_start`, failed `auto_retry_end`, assistant `stopReason: "error"`, `turn_end`, `extension_error`, `agent_settled {aborted:true}` |

Each row above is labelled documentation-derived; the README is the fixture-source label of record. The files contain
no `AGENTS.md`, credential, token, account or session data.

## Deliberately absent

- No `PI_*` credential/provider variable value appears anywhere.
- No timestamps are used by the normalizer; DCC uses the ingestion time (the fixture timestamps are synthetic and
  ignored except as passthrough data).
- No `message_update` text or thinking deltas are used as the authoritative message: `message_end` is authoritative,
  so the fixtures omit delta-only text where duplication would obscure the mapping.
- No MCP event: the adapter launches with `--no-mcp`; MCP output is not part of this draft.

If a real Pi run becomes available, captured fixtures should be added separately and labelled as captured.
