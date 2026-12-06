# Codex CLI exec JSONL fixtures

These files are **documentation-derived**, not captured provider runs. Codex CLI is not installed on this host,
so no `codex exec` invocation, login, network request or session was made. Each line's shape comes from the
pinned open-source schema or the official non-interactive documentation, and every value (`thread_id`, item ids,
commands, texts) is synthetic.

## Pinned source

- Repository: <https://github.com/openai/codex>
- Release: **0.174.0**, tag `rust-v0.174.0`, published 2026-12-04
- Commit: `2d42293d1d32079068f1e4ed8aa70fdbf146ec01`
- Event schema: <https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/exec/src/exec_events.rs>
- JSONL emitter: <https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/exec/src/event_processor_with_jsonl_output.rs>
- Official docs: <https://developers.openai.com/codex/noninteractive> (event names and sample stream) and
  <https://developers.openai.com/codex/developer-commands> (flags)
- Access date for all of the above: **2026-12-06**

The official non-interactive page's sample stream supplies the `thread.started`, `turn.started`,
`item.started`/`item.completed` (`command_execution`, `agent_message`) and `turn.completed` sequence reproduced
in `codex_0.174.0_run.jsonl`. Field names and the remaining item types are taken from `exec_events.rs`.

## Files

| Fixture | Derived from | What it covers |
|---|---|---|
| `codex_0.174.0_run.jsonl` | Non-interactive docs sample stream; `exec_events.rs` `ThreadStartedEvent`, `TurnStartedEvent`, `ItemStartedEvent`, `ItemCompletedEvent`, `CommandExecutionItem`, `AgentMessageItem`, `ReasoningItem`, `TurnCompletedEvent`, `Usage` | Basic `codex exec --json` run: thread start, command execution start/completion, assistant message, reasoning, turn completion with usage |
| `codex_0.174.0_tools.jsonl` | `exec_events.rs` `FileChangeItem`, `McpToolCallItem`, `WebSearchItem`, `CollabToolCallItem`, `TodoListItem`; `event_processor_with_jsonl_output.rs` item mapping | File changes, MCP tool calls, web search, collab tool calls, and the known-but-unmapped `todo_list` item |
| `codex_0.174.0_resume.jsonl` | Non-interactive docs "Resume a non-interactive session"; `exec_events.rs` | A resumed session stream (`codex exec resume --last` or `codex exec resume <SESSION_ID>`): the same `thread.started`/turn/item/completion shape |
| `codex_0.174.0_failures.jsonl` | `exec_events.rs` `ThreadErrorEvent`, `ErrorItem`, `TurnFailedEvent` | Top-level `error`, item-level `error`, and `turn.failed` |

## Deliberately absent

`item.updated` is emitted by the source only for running to-do lists, and the normalizer maps that item type to
`provider.unknown`; no fixture line is needed to establish the mapping. No fixture contains a timestamp because
the `exec_events.rs` schema has none: DCC uses the ingestion time for `observed_at_utc`.

If a real Codex run becomes available, captured fixtures should be added separately and labelled as captured so
these documentation-derived files are never mistaken for measured provider behaviour.
