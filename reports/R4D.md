# R4D — Codex adapter without login (APPR4 §3; D90)

## Summary

Implemented the Codex CLI groundwork described by `docs/research/codex.md` §5, §6, §7, §8 and §11. The adapter
builds the documented `codex exec --json` argv, strips OpenAI credential selectors from a copied child
environment, classifies `codex login status` through an injected runner, detects the executable and version
through injected tools, and attributes the `codex` and `agy` executables to their harness ids. A draft adapter
manifest is included with `"qualified": false`.

No provider or agent CLI was run. Codex is not installed on this host; every adapter test injects `which`/`run`
stubs. No credential file is read, no credential value is accepted or returned, and no test launches Codex.

## Files changed

- `src/command_center/codex_adapter.py` (new) — `build_argv`, `child_env`, `auth_status`, `detect`.
- `src/command_center/profiles.py` — `harness_id` recognises `codex` and `agy`/`antigravity`, still by executable
  file name only; existing `kilo`/`claude-code` behaviour is unchanged.
- `src/command_center/normalize_codex.py` — behaviour unchanged; the import-time `contracts.SOURCES.add("codex")`
  stopgap remains because `contracts.py` is protected, with the wiring request repeated in the comment.
- `config/adapters/codex.json` (new) — unqualified draft manifest in the `nexus.exec-capabilities/1` shape, with
  the documented invocation, auth policy, stripped environment names and reasoning-effort enum.
- `tests/test_codex_adapter.py` (new) — 98 tests for argv, environment stripping, auth routes and detection.
- `tests/test_profiles.py` — Codex/agy attribution and the draft-manifest assertions (plus existing attribution
  assertions kept intact).
- `tests/test_normalize_codex.py` — asserts the import-time source registration and that Codex envelopes still
  validate.

## Behaviour

### `build_argv(model, effort, worktree, prompt_via_stdin=True, resume=None, ephemeral=False)`

Default output:

```text
codex exec --json --sandbox workspace-write -m <model> -c model_reasoning_effort=<effort> --cd <worktree> -
```

- Options precede `resume`, per the note's statement that `--cd`/`--sandbox` must appear before the subcommand to
  override the saved session values.
- `resume=<id>` appends `resume <id>`; `resume="--last"` is accepted as the exact documented selector.
- `ephemeral=True` appends `--ephemeral` before the `resume` subcommand.
- `prompt_via_stdin=False` omits the trailing `-`; the prompt text is never an argv element.
- The effort is checked against the note's source enum (`none`, `minimal`, `low`, `medium`, `high`, `xhigh`,
  `max`, `ultra`, `persistent`, `custom`). No value is translated to a "nearest" token.
- Invalid model, effort, worktree, resume or non-boolean switch raises `ValueError`.
- A defensive final check rejects any danger/bypass flag; the builder never emits
  `--dangerously-bypass-approvals-and-sandbox`, `--dangerously-bypass-hook-trust`, `--yolo`, `--full-auto` or
  `--danger-full-access`.

### `child_env(base_env)`

Returns an independent copy with `OPENAI_API_KEY`, `CODEX_API_KEY` and `OPENAI_BASE_URL` removed. Removal is
case-insensitive (mixed/lower case covered) and no key is ever added. A `None` input yields `{}`; the process
environment is never read.

### `auth_status(run)`

Calls `run(["codex", "login", "status"])` and returns exactly `{"route", "refusal"}`:

- a recognised ChatGPT login -> `chatgpt`, no refusal;
- an API-key login -> `api_key`, `refusal = "api_key_route_not_authorized"`;
- a recognised logged-out/no-credentials message -> `none`;
- anything else, a non-zero exit without a logged-out message, a malformed result or an `OSError` -> `unknown`.

The runner's output is never returned or stored (it can contain a key). An `auth.json` existence check is not
used because existence cannot distinguish the ChatGPT route from the API-key route; the note does not require it.

### `detect(which=shutil.which, run=...)`

`which("codex")` decides presence. When found, `run(["codex", "--version"])` supplies the version, parsed from
stdout or stderr. Not found -> `{"found": false, "path": null, "version": null}` and the runner is not called.
A found executable with unreadable output -> `found: true`, `version: null`. Tests inject both callables; the
default runner is a production boundary only.

### `profiles.harness_id`

Adds `codex` (including `codex-*`/`codex.*`) and `agy` (including `agy-*`/`agy.*`) to the existing file-name
attribution. `agy` returns the harness id `antigravity`, matching the R4E manifest filename and the research
draft's `harness.id`, so a later `profiles.load_manifest(harness_id(...))` resolves the right file. Directory
names still never affect attribution.

### `normalize_codex.py`

No mapping behaviour changed. The import-time `contracts.SOURCES.add("codex")` registration stays. `normalize.py`
still does not register a Codex normalizer; that is a protected-file wiring request below.

### `config/adapters/codex.json`

A draft with top-level `"qualified": false`, `harness.tested_version: null`, the exact documented invocation and
resume command, the ChatGPT-only auth policy, environment variable names to strip (no values), and the effort
enum. It contains no credential, token or secret.

## Decisions made alone and why

1. **`agy` maps to harness id `antigravity`.** The R4E write scope creates `config/adapters/antigravity.json`, and
   the research draft names the harness `antigravity` with executable `agy`. Returning `agy` would not resolve a
   manifest file. `antigravity` is also accepted as an executable name.
2. **All source-enum effort tokens are accepted, including `custom`.** The note lists it as the future/current
   source value; validation is lexical against the enum, and per-model support remains a native qualification
   item.
3. **`--ephemeral` is an exec option placed before `resume`.** The note documents options such as `--cd` and
   `--sandbox` before the resume subcommand; placing the exec-level switch there avoids subcommand ambiguity.
4. **`prompt_via_stdin=False` omits the `-` placeholder.** There is no prompt parameter in the required
   signature, so "false" cannot inject prompt text; the caller must supply the prompt another way.
5. **`--ignore-user-config` and `-o <file>` are not emitted.** The task's documented invocation does not include
   them even though the research draft recommends them. Adding them is a wiring/qualification decision, recorded
   below, not something this adapter should silently widen.
6. **`CODEX_ACCESS_TOKEN` is not stripped.** The task names exactly `OPENAI_API_KEY`, `CODEX_API_KEY` and
   `OPENAI_BASE_URL`; the research draft additionally suggests `CODEX_ACCESS_TOKEN`. This is recorded as a
   follow-up rather than adding an unrequested behaviour.
7. **Removal is case-insensitive on every platform.** Windows needs this; doing it everywhere means a leaked
   credential cannot survive on a case-sensitive host either.
8. **Auth classification is conservative and fail-safe.** Only a zero-exit, recognised ChatGPT status is
   `chatgpt`. API-key text is refused. "Not logged in"/"no credentials" is `none`; an unrecognised or failed
   result is `unknown` rather than a guessed route.
9. **No `auth.json` existence check.** Route classification needs `login status`; file existence alone cannot
   distinguish ChatGPT from API key, and the task says to add an existence check only if the note requires it.
10. **The manifest's controls are documentation-only for now.** The current `profiles.apply` model emits
    `[flag, value]`, while Codex needs `-c model_reasoning_effort=<value>`. The adapter builds that argument
    directly; `profiles.apply` support is part of the wiring request.

## Commands and results

All final commands were run with the supervisor's inherited variables unset, as the task requires:

```text
env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID -u ADCC_CONFIG python -m pytest tests/test_codex_adapter.py -q
98 passed in 0.23s
(exit code 0)
```

```text
env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID -u ADCC_CONFIG python -m pytest tests/test_profiles.py::test_set_execution_command_validates_stores_and_resets -q
1 passed in 1.22s
(exit code 0)
```

```text
env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID -u ADCC_CONFIG python -m pytest tests/test_codex_adapter.py tests/test_profiles.py tests/test_normalize_codex.py -q
135 passed in 4.52s
(exit code 0)
```

Whole suite:

```text
env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID -u ADCC_CONFIG python -m pytest -q
819 passed in 518.00s (0:08:37)
(exit code 0)
```

Environment-related failure observed before the prescribed clean runs: an initial targeted run inherited the
supervisor's `DCC_DATA_ROOT`/`ADCC_TASK_ID`/`ADCC_CONFIG`, and the existing
`test_set_execution_command_validates_stores_and_resets` failed with `KeyError`. The same test passed once those
variables were unset, which points to its child CLI resolving the supervisor's store rather than the test's store.
This is recorded as an environment artifact, not a code failure; every final receipt above unsets the variables.

Heavy lane: I attempted the prescribed `orch.py heavy acquire --package R4D` command before the whole suite, but
the privacy guard refused that call (`this call touches a protected location ... recursive enumeration ...`). I
did not work around the guard. The whole suite therefore ran directly and took 8 min 37 s, over the five-minute
threshold. This is recorded honestly.

## Limitations and unverified behaviour

- Codex is not installed. There is no observed `codex --version`, `codex login status`, `codex exec`, login,
  session, exit code, signal or sandbox behaviour. Auth strings are classified from documented/source intent,
  not from a live status line.
- The exact `codex login status` wording is unknown; the classifier only recognises conservative markers. A real
  installed run must be added to the evidence and the classifier revisited if the wording differs.
- The model catalogue and per-model effort subsets are provider-side and unverified; the adapter validates the
  documented enum lexically only.
- Windows Ctrl-C/SIGTERM delivery to a redirected `codex exec` and the owned-job fallback were not exercised.
- `--ignore-user-config`, `-o`, `--skip-git-repo-check`, `--add-dir`, approval-policy flags, app-server and
  `CODEX_ACCESS_TOKEN` stripping are intentionally outside this slice.
- The adapter is not wired into dispatch, `normalize.NORMALIZERS`, or the desktop.

## Wiring request for the principal

1. **`contracts.py` (protected):** add `"codex"` to `SOURCES`, then remove the import-time
   `contracts.SOURCES.add("codex")` stopgap from `normalize_codex.py`.
2. **`normalize.py` (protected):** register `"codex": _tokens_only(normalize_codex.normalize)` and bump
   `NORMALIZER_VERSION["codex"]`; add a registry/normalizer fixture test.
3. **Dispatch/runner (protected):** use `codex_adapter.build_argv(...)`, `codex_adapter.child_env(...)` and
   `codex_adapter.auth_status(...)`; refuse any route other than `chatgpt` with an auth hold and never fall back
   to an API key. Launch inside the owned job (D34); exec has no documented in-band cancel.
4. **`profiles.apply`:** add support for a config-override control template
   (`-c model_reasoning_effort=<value>`) or exclude Codex from `apply` until this is wired. The manifest currently
   documents the control but does not change `apply` behaviour.
5. **Qualification:** after an owner-authorized install and ChatGPT login, record the installed version, real
   `login status` wording, model/effort support, and native sandbox/cancellation evidence. Consider adding
   `--ignore-user-config`, `-o`, and `CODEX_ACCESS_TOKEN` stripping at that point.
