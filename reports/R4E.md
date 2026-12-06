# R4E — Antigravity adapter with the billing-route guard

Mission R4, task E (APPR4 §2; D90). Worktree `wt-r4e-agy-adapter`, branch `r4e-agy-adapter`, based on `main`
`82efe95`.

## What changed

| File | Change |
|---|---|
| `src/command_center/normalize_agy.py` (new) | Pure `normalize(obj, line_no, ctx) -> list[dict]` for the documented `agy --output-format stream-json` events (`init`, `step_update`, `result`). Registers `agy` in `contracts.SOURCES` at import time (protected file untouched). |
| `src/command_center/agy_adapter.py` (new) | `build_argv`, `child_env`, `route_check`, `classify_exit`. No process launch, no file or credential read, no provider call. |
| `config/adapters/antigravity.json` (new) | Draft `nexus.exec-capabilities/1` manifest, `"qualified": false`, `headless` (stream-json) and `acp` transports both unqualified, no credential values. |
| `tests/fixtures/agy/agy_1.5.25_run.jsonl` (new) | One successful turn: init, user_input, agent_response delta/done, tool start/done, checkpoint, result SUCCESS with usage. |
| `tests/fixtures/agy/agy_1.5.25_multi_turn.jsonl` (new) | Two turns with cumulative usage, for per-turn delta checks. |
| `tests/fixtures/agy/agy_1.5.25_failures.jsonl` (new) | Failed tool, result ERROR/usage, CANCELED, INVALID, undocumented `step_type`. |
| `tests/fixtures/agy/README.md` (new) | Per-fixture source URL/section and the explicit “documentation-derived, not a captured run” label. |
| `tests/test_normalize_agy.py` (new) | 49 tests: ordered kinds/fields, unknown/malformed, privacy, statuses, overflow, envelope-failure degradation. |
| `tests/test_agy_adapter.py` (new) | 41 tests: argv flags/validation, environment stripping, every `route_check` reason plus the compliant path (D26), `classify_exit`, manifest loading. |

## Mapping

- `init` -> `session.started` (or `session.resumed` when `conversation_id` changes); sets `ctx.session_id`.
- `step_update`:
  - `agent_response` with `text_delta` -> `message.final` (`content` only; `chars` in payload).
  - `agent_response` DONE without a delta -> `step.completed(reason=agent_response)`.
  - `tool` -> `tool.started`/`tool.completed` with `tool`, `call_id` (`step-<step_index>`), `status`, and
    `error: true` on a failed tool. Parameters/output/error text are never copied.
  - `checkpoint` DONE -> `step.completed(reason=checkpoint)`.
  - `user_input` DONE -> `step.completed(reason=user_input)`; prompt text is never copied.
  - unknown `step_type` -> bounded `provider.unknown` (`step.<token>`).
- `result`: `SUCCESS`/`CANCELED`/`INTERRUPTED`/`WAITING` -> `step.completed(reason=<status lower>)`;
  `ERROR`/`INVALID` -> `error.provider` + `step.completed`; `RUNNING` -> no step event. A `result.usage` dict becomes
  `usage.observed` with `cost_basis: unknown`.
- Anything else -> bounded `provider.unknown` whose `provider_type` is a token (arbitrary text becomes `non_token`).

## Decisions made alone (and why)

1. **`result.response` is not copied.** The documented `agent_response.text_delta` steps already stream the same text;
   copying the result response would duplicate it (and could show a stale/combined turn). Only `chars`-style metadata
   is kept for the deltas.
2. **`step_update.usage` is not emitted.** The documented `result.usage` is the cumulative per-session record; emitting
   both would double count. `result.usage` is converted to per-turn deltas using a private cursor on `ctx`, because the
   note says to take deltas, “never the raw total”. A decrease is treated as a reset and reported as-is.
3. **Status vocabulary.** `RUNNING` is not terminal, so it emits nothing; the other six documented statuses map as in
   the research note’s §8.1 table. `CANCELED`/`INTERRUPTED` become `step.completed`, not `cancel.state`, because the
   provider is reporting a result status, not a NEXUS cancellation acknowledgement.
4. **`provider.unknown.provider_type` is a token.** R3’s principal audit requires enum-like fields to be tokens; the
   normalizer therefore collapses non-token text to `non_token` before it reaches a payload.
5. **`build_argv` signature.** `build_argv(model, effort, *, mode="accept-edits", print_timeout_s=900, prompt=None,
   resume=None)`. `mode="default"` omits `--mode`, because the docs select the default by omitting the flag. `model` is
   a per-account slug, so it is shape-validated, not whitelisted; an embedded effort (`…-xhigh`) must agree with
   `--effort`. Always emits `--output-format stream-json` and `--print-timeout <n>s`; the dangerous flag is rejected
   as a value and asserted absent from the final argv.
6. **Environment stripping is wider than the three required names.** `child_env` also removes
   `GOOGLE_GEMINI_BASE_URL`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_QUOTA_PROJECT` and `GOOGLE_CLOUD_LOCATION`, matching
   research note §8.1, and sets `AGY_CLI_DISABLE_AUTO_UPDATE=true`.
7. **`route_check` semantics.** Settings are a caller-supplied dict; the module never opens `settings.json`. Keys are
   read case-insensitively, and `auth`/`status` objects are flattened. Because conflicting selectors are possible, the
   guard is conservative: **any** selector naming a forbidden route (Gemini/API-key, ADC, credits, overages) or a
   logged-out status refuses. `None` requires a positive login indication **and** verifiable personal-OAuth evidence.
   An empty/insufficient dict returns `entitlement_unverified`; an explicit logged-out signal returns `not_logged_in`.
8. **`classify_exit` refusal names** are `authentication_required`, `quota_exhausted`, `entitlement_exhausted`,
   `permission_soft_denied` (exit 0), `permission_denied` (non-zero) and `in_band_control_rejected`. The raw stderr is
   not copied into the result (only its bounded length), so a message cannot leak through the classifier.
9. **Manifest shape.** Top-level `"qualified": false` and a `transports` object with `headless` and `acp`, both
   explicitly `"qualified": false`; no credential value is present. `transports` is a new grouping not used by the
   existing kilo/claude manifests, chosen to make “headless draft / ACP unqualified” explicit.

## Commands and results (all run from the worktree root, `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset)

| Command | Result |
|---|---|
| `python -m pytest tests/test_normalize_agy.py tests/test_agy_adapter.py -q` | `90 passed in 0.19s`, exit 0 (0 failed, 0 skipped, 0 errors) |
| `python -m pytest -q` | `808 passed, 1 warning in 529.06s (0:08:49)`, exit 0 (0 failed, 0 skipped, 0 errors); the warning is a pre-existing `SyntaxWarning` in `tests/test_profiles.py:143` |

The whole suite took 8:49, longer than the 5-minute heavy-lane threshold. I attempted the required acquire:

```
"C:/Users/goe/AppData/Local/Microsoft/WindowsApps/PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0/python.exe" \
  C:/Users/goe/.dcc/runtime/22b01bf21d5c/src/command_center/orch.py heavy acquire --package R4E --summary "whole-suite pytest for agy adapter"
```

The privacy guard refused the call (CONTENT-FREE GUARD workflow 4.2: protected location / user-profile enumeration).
Per AGENTS rule 3 I did **not** work around the refusal; the suite therefore ran without the heavy lane. This is a
process deviation to record, not a test failure.

## Wiring requests (protected files)

1. **`contracts.py`:** move `contracts.SOURCES.add("agy")` into the source set. Today `normalize_agy` adds it at import
   time, exactly as R2D did for `codex`.
2. **`normalize.py`:** register `"agy": _tokens_only(normalize_agy.normalize)` in `NORMALIZERS` and add an
   `NORMALIZER_VERSION["agy"]` entry so `dcc store reprocess` can re-derive events.
3. **`profiles.py` (`harness_id`):** recognise the `agy` executable file name as `antigravity`.
4. **`orch.py`:** before a launch, call `agy_adapter.route_check(settings_dict, env)` and
   `agy_adapter.classify_exit(...)`; build the process with `agy_adapter.build_argv(...)` and
   `agy_adapter.child_env(...)`. The adapter deliberately does not launch, so this wiring is required for effect.
5. **agy installation/qualification (principal):** install the pinned binary (no `irm | iex`), record `agy --version`
   and refuse unqualified versions per D46; wire the ACP transport in the protected modules.
6. **Per-run settings design:** the documented `settings.json` is global (`~/.gemini/antigravity-cli/settings.json`).
   The adapter checks a dict but does not own/guard that file; a decision is needed before real runs so NEXUS does not
   have to mutate a shared user file.

## Limitations

- No live `agy` run: every shape is documentation-derived. The public page names events and fields but not a full JSON
  schema, so the fixture envelope (`"type": "init" | "step_update" | "result"`) and values are synthetic. The README
  says so for every file.
- `classify_exit` is a bounded substring classifier over documented wording; undocumented provider phrasings will fall
  through with `refusal: None` and only the exit code (a plain failure, never a success claim).
- `route_check`’s key vocabulary (e.g. `auth_route`, `logged_in`, `aiCreditOverages`) is this adapter’s convention;
  the caller must supply the dict. There is no verifiable entitlement until a real status source is wired.
- Usage deltas depend on `RunContext` order. A single full ingest is stable; re-ingesting a log from the middle of a
  session starts its first delta from zero, which is a documented consequence of the per-context cursor.
- The heavy-lane acquire was refused by the privacy guard (above).

## Open questions

- Exact JSON nesting of real `step_update` events (research note gives field names, not a captured sample).
- Whether a real `step_update.usage` is identical to the cumulative `result.usage`; if it is not, the normalizer may
  need a separate mapping after a real capture.
- Whether `--mode default` should ever be passed instead of omitted (the note says omit; this adapter omits).
- Per-run settings isolation for `settings.json` (wiring request 6).
