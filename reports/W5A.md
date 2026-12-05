# W5A — Connection and team model helpers (pure functions)

Mission W5, task 1 of 3. TypeScript only; no React, DOM, I/O, Python, Rust, npm dependency, or change to
`api/types.ts` / `api/bridge.ts`. W5B and W5C import this module; the exported names below are stable.

## Files changed

- `apps/desktop/src/connections/model.ts` (new) — the pure model helpers.
- `apps/desktop/src/connections/model.test.ts` (new) — 30 tests for the required cases.
- `reports/W5A.md` — this report.

No other file was touched. `node_modules` is the linked worktree copy; nothing was installed.

## Exported API (`apps/desktop/src/connections/model.ts`)

- `HARNESS_NAMES` — display-order name map keyed by the real `tools` keys read from
  `config/discovery.json`: `claude` → "Claude Code", `kilo` → "Kilo", `codex` → "Codex", `gemini` → "Gemini",
  `opencode` → "opencode", `ollama` → "Ollama", `lms` → "LM Studio", `git` → "git". The real discovery keys
  present in this repository are exactly those eight (the harness ids are `claude-code`, `kilo`, `codex`, `gemini`,
  `opencode`, as declared in that file).
- `HarnessRow` and `harnessRows(profile: HostProfile | null): HarnessRow[]`.
- `RuntimeRow` and `runtimeRows(profile: HostProfile | null): RuntimeRow[]`.
- `ToolRow` and `toolRows(profile: HostProfile | null): ToolRow[]`.
- `HardwareSummary` and `hardwareSummary(profile: HostProfile | null): HardwareSummary | null`.
- `Role = "principal" | "worker"`, `WORKER_PROVIDERS = ["deepseek", "ollama", "lmstudio"]`.
- `validateModelId(role, model): string | null`.
- `isLocalWorkerModel(model): boolean`.
- `staleness(discovered_utc, now): { text: string; stale: boolean }`.
- `shortHostId(id): string`.

Behaviour details follow the contract: harness rows include not-found rows for the known harnesses and append unknown
harness keys after them; runtime rows always include Ollama and LM Studio; `reachable` is null when `service` is
absent; GPU `gpu_note` is kept verbatim; model validation mirrors the server's common/principal/worker rules and
texts; staleness is stale strictly after 24 h; untrusted strings are passed through unchanged.

## Decisions made alone

1. **`HARNESS_NAMES` is a single ordered map for all three roles.** The contract puts local runtimes and `git` under
   the same heading; one map serves harness, runtime and tool name lookup, while internal key arrays keep harness and
   runtime display order.
2. **A null profile yields no rows for `runtimeRows` and `toolRows` too.** "Ollama and LM Studio always present"
   applies to a discovered profile; with no profile at all the Connections view shows its empty state, so synthetic
   not-installed rows there would contradict "not discovered yet".
3. **`installed` means a selected executable (`selected !== null`).** This matches `found` for harnesses; a shim-only
   runtime is reported (via its row) but not treated as installed/auto-runnable.
4. **`deepseek/` returns the worker-route text with provider `deepseek`.** The contract's only worker failure text is
   the route explanation and requires a non-empty model part, so an empty model after an allowed provider uses the
   same text (the backend command regex alone would let it through, but the task explicitly requires it to fail).
5. **RAM parts are formatted independently.** Both values → `"31.7 GB total, 12.4 GB free"`; a missing part →
   `"unknown total"` / `"unknown free"`; both missing → `"unknown"`. One decimal for RAM; GPU memory uses the
   discovered number as given (`"12 GB"`, not `"12.0 GB"`).
6. **Staleness boundary is `age > 24 h`.** Exactly 24 h is not stale and reads `"discovered 1 day ago"`; 24 h + 1 s
   is stale. Future and sub-minute ages read `"discovered just now"` with `stale: false`.
7. **`isLocalWorkerModel` requires a non-empty model part**, mirroring `localroute.split_model`; `"ollama"` and
   `"ollama/"` are false.
8. **Validation trims before the common regex**, as the task specifies, even though `commands.py` tests the raw arg.

## Commands and results

Run from `apps/desktop`, on the final head:

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no diagnostics.
- `node node_modules/vitest/vitest.mjs run src/connections/model.test.ts` — 1 test file passed; 30 tests passed,
  0 failed, 0 skipped.
- `node node_modules/vitest/vitest.mjs run` — 45 test files passed; 499 passed, 0 failed, 1 skipped (500 total).

## Limitations / open questions

- The helpers are a client-side mirror only: the server remains authoritative and its rejection text is what W5C
  must display after a submit.
- No hidden integration with W5B/W5C was possible from this task; the exported names and shapes follow the contract
  exactly so those tasks can import them unchanged.
- `harnessRows` treats a known key present with a non-harness role as missing (it does not duplicate it as a harness);
  the shipped discovery file never produces that shape.
