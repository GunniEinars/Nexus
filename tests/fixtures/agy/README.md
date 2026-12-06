# Antigravity `agy` stream-json fixtures

**Documentation-derived, not a captured run.** The Antigravity CLI (`agy`) is not installed on this workstation and
no headless session was started. Nothing here was logged in, called, or measured against a provider. Every value
(`conversation_id`, step indexes, tool names, texts, token counts) is synthetic.

## Sources

- Research note: `docs/research/antigravity.md` §6.1 (invocation, stream events, step types, result statuses, usage),
  §6.5 (quota/credit/overage wording), §8.1 (event normalization table).
- Official pages named by that note, fetched 2026-12-06:
  - <https://antigravity.google/docs/cli/headless.md> — `init`, `step_update`, `result`; `step_type`
    `user_input|agent_response|tool|checkpoint`; `state ACTIVE/DONE`; `result.status`; cumulative `usage`;
    `--output-format stream-json`, `--print-timeout`.
  - <https://antigravity.google/docs/cli/reference.md> — `--model`, `--effort`, `--mode`, `--conversation`,
    `settings.json` keys (`modelProvider`, `useG1Credits`).
  - <https://antigravity.google/docs/cli/commands/effort.md> — `--effort low|medium|high|xhigh|max`.
  - <https://antigravity.google/docs/plans.md> — AI-credit overages ("Never"/"Always"), quota wording.

The public page documents the event **names and field names**, not a full JSON schema. These fixtures therefore use
exactly the documented field names with a small, synthetic NDJSON envelope (`"type": "init" | "step_update" |
"result"`). They must not be mistaken for measured provider output; a real capture would be added separately and
labelled as captured.

## Files

| Fixture | Derived from | What it covers |
|---|---|---|
| `agy_1.5.25_run.jsonl` | headless.md stream events; antigravity.md §6.1/§8.1 | One successful turn: `init` with `conversation_id`; `user_input`, `agent_response` (delta then done), `tool` (active then done), `checkpoint`; `result` with `SUCCESS` and cumulative `usage`. Also carries tool parameters/output and `result.response` text that must never be copied. |
| `agy_1.5.25_multi_turn.jsonl` | headless.md "one `result` per turn", cumulative usage; antigravity.md §6.1 | Two turns in one session so the normalizer can report per-turn usage **deltas** from the documented cumulative counters. |
| `agy_1.5.25_failures.jsonl` | headless.md `result.status` values and `tool_info.error`; antigravity.md §6.1 | A failed tool, `result` `ERROR` (with usage), `CANCELED`, `INVALID`, and an undocumented `step_type` that must become a bounded `provider.unknown`. |

## Deliberately absent

- No `AGY_ADC_AUTH`, `GEMINI_API_KEY`, credential, token, session id or account data appears in any fixture.
- No timestamps: the documented stream-json shape does not name one, so DCC uses the ingestion time.
- No `control_request` line: headless mode rejects it; `classify_exit` covers the documented error text instead.
