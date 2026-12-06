# R7A — Pi lightweight harness adapter (no installation)

Mission R7 (goal G-R7-breadth), task R7A. Worktree `wt-r7a-pi-adapter`, branch `r7a-pi-adapter`, from `main`.
Nothing was installed and no agent CLI or provider was called. Pi is not installed on this workstation.

## What changed

All files are new and within the task's write scope.

| File | Purpose |
|---|---|
| `src/command_center/pi_adapter.py` | `build_argv`, `prompt_text`, `child_env`, `route_check`, `detect` for Pi v1.8.0 `--mode json` |
| `src/command_center/normalize_pi.py` | Pure `(obj, line_no, ctx)` normalizer for the documented Pi JSONL stream |
| `config/adapters/pi.json` | Draft `nexus.exec-capabilities/1` manifest, `qualified: false`, pinned URLs/version |
| `tests/test_pi_adapter.py` | argv, safety, environment stripping, route refusals, detect, manifest |
| `tests/test_normalize_pi.py` | fixture mapping, field fidelity, leak test, adversarial input |
| `tests/fixtures/pi/README.md` | Pinned upstream URLs/version and the documentation-derived label/table |
| `tests/fixtures/pi/pi_1.8.0_run.jsonl` | Successful tool-using run |
| `tests/fixtures/pi/pi_1.8.0_tools.jsonl` | Tool start/update/error-end, toolResult, queue event, unknown event |
| `tests/fixtures/pi/pi_1.8.0_failures.jsonl` | Retry, provider error, extension error, aborted settle |
| `reports/R7A.md` | This report |

`profiles.py` and `normalize.py` were **not** touched, as required. `contracts.py` was not modified; the normalizer
uses the same import-time additive `contracts.SOURCES.add("pi")` stopgap as `normalize_codex` and `normalize_agy`.

## Pinned upstream source

- Repository: `earendil-works/pi`, release **v1.8.0** (2026-12-03), tag `v1.8.0`, commit
  `867444aa64f64a5dd69efe74a620530fa5fd37ea` (from `docs/research/lightweight-harnesses.md` §2.1).
- CLI and stdin behaviour:
  `https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/cli.md`
- JSONL event stream:
  `https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/json.md`
- Message/content/usage types:
  `https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/message-types.md`
- Provider key variables:
  `https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/providers.md`
- Process variables:
  `https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/environment-variables.md`
- Access date: **2026-12-06**. Web access worked in this session, so the flags, event names and provider-key names
  above were read directly, not inferred from the repository notes.

## Decisions made alone (and why)

1. **One-shot JSON mode, prompt on stdin.** `build_argv` emits `pi --mode json`, never an initial prompt argument.
   The docs say piped stdin is prepended to the first prompt, which satisfies the "never as an argv string that Git
   Bash could rewrite" rule. `prompt_text()` reads a caller-supplied `Path` only when a path-like object is passed;
   a plain `str` is prompt text. A prompt is never validated as a path and never inserted into argv.
2. **`cwd` is validated but not an argv flag.** Pi documents no `--cd`/working-directory option; its working
   directory controls project discovery and session grouping. The launcher must start the process in `cwd`. The
   manifest records this instead of inventing a flag.
3. **Safe launch defaults.** `--no-approve`, `--no-context-files`, `--no-skills`, `--no-prompt-templates`,
   `--no-extensions`, `--no-mcp`, `--no-themes`, `--offline` and the four-tool allowlist are on by default, matching
   the research note's launch sketch. `--no-approve` is the documented opposite of `--approve`; `--approve`/`-a`,
   `--yolo` and the other danger flags are refused and never emitted.
4. **`--system-prompt` accepts a path only.** Upstream accepts text or a path. Restricting the adapter to a path
   keeps arbitrary instruction text out of argv; the owned worker prompt file is the intended input.
5. **Route refusal reason codes.** `route_check` returns `None` or one of `missing_model`, `provider_required`,
   `missing_route`, `route_not_authorized`. A bare model is refused (`provider_required`) because Pi would choose a
   provider itself, mirroring the D72 rule for bare Kilo models. Only `deepseek` (with an explicit existing-route
   entry) and local providers (`ollama`, `lmstudio`, `llamacpp`, `llama.cpp`, `local`) are accepted; any other
   provider is refused even if the caller's table mentions it.
6. **Environment list.** `child_env` removes the eight common NEXUS selectors plus every provider-key variable in
   the v1.8.0 `providers.md` table and the documented ambient credential families (Azure, AWS, Cloudflare, Vertex,
   Anthropic OAuth/federation). Removal is case-insensitive and exact-name, so unrelated variables and names that
   merely contain a credential name survive. `AWS_CONTAINER_CREDENTIALS_*` is removed by prefix. No key is added.
7. **`usage.observed` with `cost_basis: "unknown"`.** Pi exposes catalogue-derived `cost`, but the research note
   says the local route has no billing basis; the normalizer reports token counters and never copies cost/currency.
8. **Normalizer event choices.** `message_end` is authoritative for assistant text/usage/error; streaming
   `message_update` deltas are ignored to avoid duplication. `turn_end` is `step.completed` (reason from
   `stopReason`), `agent_settled` is `session.ended` (completed/aborted), `agent_end`/`turn_start`/`message_start`
   and queue/compaction/retry-scheduling events are ignored like Codex's `turn.started`. Unknown event types become
   bounded `provider.unknown`. User/system/toolResult text, tool args/results/partial results and images are never
   copied; error message text goes to `content`, matching the Codex pattern.
9. **Fixtures are documentation-derived.** Each fixture line uses documented event/field names with synthetic values;
   the README states this and its table labels every file. No Pi run was captured.

## Commands and results (this session, this worktree)

All Python commands used the interpreter on `PATH` (`Python 3.12.10`).

- `python -m pytest tests/test_pi_adapter.py tests/test_normalize_pi.py -q`
  → `163 passed in 7.34s`, exit code **0**. Re-run after the implementation commit (`77eb039`):
  `163 passed in 0.47s`, exit code **0**.
- Whole suite (from the repo root, with `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset):
  `unset DCC_DATA_ROOT ADCC_ROLE ADCC_TASK_ID; python -m pytest -q`
  → `1160 passed, 1 warning in 546.79s (0:09:06)`, exit code **0**.
  This ran on the same working-tree content that became commit `77eb039`; no source or test file changed afterwards.
  The warning is the pre-existing `SyntaxWarning` in `tests/test_profiles.py:143`; no Pi test warned.
- `python -m py_compile src/command_center/pi_adapter.py src/command_center/normalize_pi.py tests/test_pi_adapter.py tests/test_normalize_pi.py`
  → exit code **0**.
- `python -c "import json; json.load(open('config/adapters/pi.json')); print('manifest ok')"`
  → printed `manifest ok`, exit code **0**.
- Earlier in the session, before the final fixes, the two Pi test files produced `3 failed, 160 passed`; the three
  failures were test/implementation expectation mismatches (tools in the omitted-defaults argv, a 200-character
  session-id boundary, and a Pi-specific list assertion). They were fixed and the final run above is green.

**Heavy-lane note (honesty):** the whole suite took 9:06, above the 5-minute heavy-lane threshold. I attempted
`python C:/Users/goe/.dcc/runtime/50b7f0bcfe0f/src/command_center/orch.py heavy acquire --package R7A ...` **after**
the run; the content-free guard refused the call ("this call touches a protected location ... inside a script the
command runs"). Per the privacy rules I did not try an alternate spelling or workaround. The green suite above
therefore ran without the heavy lane. The principal should re-run under the lane if the host policy requires it.

## Limitations / unverified

- Pi is not installed. No `pi --help`, `--version`, model call or JSON stream was observed. The adapter and
  normalizer are documentation-derived; `qualified` stays `false`.
- `--thinking` is passed only when requested; Pi clamps it to model capability, and the JSON stream exposes no
  effective-thinking field. Confirmation is recorded as unknown.
- JSON mode has no in-band cancel; the manifest records RPC `abort`/`agent_settled{aborted:true}` as the eventual
  in-band mechanism and the Job Object as the boundary. This adapter does not implement RPC mode.
- The adapter is not wired into dispatch, `profiles.py`, `normalize.py` or `contracts.SOURCES`; that is deliberate
  for R7A.
- No cost is reported even when Pi prints a catalogue cost; this is a conservative local-route choice, not a claim
  that hosted Pi cost is unavailable.
- Fixture timestamps and token counts are synthetic. A captured Pi stream should replace them after a qualified probe.

## Wiring requests (for the principal; do not implement here)

1. `contracts.py`: add `"pi"` to `SOURCES` (the normalizer currently adds it additively at import time, as R2D/R4D
   and R4E do).
2. `normalize.py`: register `normalize_pi.normalize` in `NORMALIZERS` when Pi is qualified.
3. `profiles.py`: add a `pi` harness profile and dispatch wiring only after a bounded, owner-authorized v1.8.0 probe
   verifies the JSON stream, version probe, cancellation and the NEXUS-owned agent directory/guard extension.
4. `adcc_settings.py`/dispatch: use the owner's existing `allowed_worker_providers` and the `route_check` table
   before a Pi launch; do not add a new provider policy.
5. The launch layer must set the process working directory to the task worktree (Pi has no `--cd`), pipe
   `prompt_text(...)` to stdin, and place the child under the existing Job Object.
6. The heavy-lane acquire command was refused by the content-free guard from this worker; the principal may need to
   adjust the allowed command shape for worker runs.

## Open questions

- Which Pi model references the owner will authorize for DeepSeek (e.g. `deepseek/<model-id>`) and which local
  provider id (`lmstudio`, `ollama`, `llamacpp`) the probe will use. `route_check` accepts any provider-local model
  the route table names.
- Whether Pi's JSON mode emits the session header before the first `message_start` in every failure path; the
  normalizer tolerates a missing header.
