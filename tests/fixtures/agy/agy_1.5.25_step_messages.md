# `agy_1.5.25_step_messages.jsonl` — step kinds seen on real runs

**shape from NEXUS provider.unknown records, content invented**

This is not a captured transcript and contains no real run data. The *set of step kinds* and the *envelope shape*
(`{"event": "step_update", "step_update": {...}, "conversation_id": "...", "duration_seconds": n}`) come from
NEXUS `provider.unknown` records of agy 1.5.25 runs; every value (`conversation_id`, step indexes, texts, codes) is
synthetic. No raw log was read to build this file.

## Coverage

- Enveloped (`{"event": ..., ...}`) and flat (`{"type": "step_update", ...}`) variants of the same step kinds.
- `error_message`: a `text_delta` + `code` line (enveloped) and an `error` string line with no code (flat).
- `system_message`: a `text` line (flat) and a text-free DONE line (flat).
- An unknown `step_type` (`tool_call_progress`) with a marker value that must appear only as a `shape` type, never
  as a value.
- A final `result` line so the session has a documented terminal event.

The message texts (`STEP-ERROR-TEXT-NOT-IN-PAYLOAD`, `SYSTEM-NOTICE-TEXT-NOT-IN-PAYLOAD`) and the unknown-step marker
(`UNKNOWN-STEP-MARKER-NOT-IN-SHAPE`) exist only to prove that text does not leak into payloads.
