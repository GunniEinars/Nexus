# Test isolation from live NEXUS resources (R16A)

Status: implemented in `tests/conftest.py`; regression in `tests/test_isolation_audit.py`.
Owner mandate: GROQ §7. Decision record: D110 (test runs are hermetic against live NEXUS state).

## Why

D110 found that a suite run started from a NEXUS runner or principal inherited the supervisor's environment. The
tests then resolved the live data root and changed live slot files while workers were running. Clearing the
supervisor variables was the first fix; this requirement closes the other ambient paths: the user profile
(`Path.home()`), the Windows application-data folders, live configuration pointers, provider credentials, the live
API endpoint and one reasoned exception for a test that genuinely needs the owner's installed runtime.

## What the autouse fixture does

`tests/conftest.py::_hermetic_nexus_env` runs for every test and:

1. Creates a disposable home under the system temp directory and points `USERPROFILE`, `HOME`, `APPDATA` and
   `LOCALAPPDATA` at it. `Path.home()` and `os.path.expanduser("~")` therefore resolve there, and so do all
   production helpers that derive `~/.dcc`, `~/.nexus-tools`, `~/.nexus-agents`, `~/.codex`, `~/.local/share/kilo`,
   `~/.config/kilo` and `~/.ollama`.
   - The folder is created beside the system temp directory rather than under pytest's `tmp_path`. The privacy
     guard treats any path containing `pytest` as an in-repo test fixture (`content_free._inside_repo_fixtures`), so
     a home under `pytest-of-…` would silently disable the guard's source-document refusal. The fixtures' own
     synthetic `tmp_path / "home"` directories also keep working.
   - The folder is removed when the test finishes.
2. Removes the supervisor runtime variables (`NEXUS_RUNTIME_VARS`, D110), the live configuration pointers
   (`ADCC_CONFIG`, `ADCC_PRIVACY_CONFIG`, `KILO_CONFIG`, `CLAUDE_CONFIG_DIR`) and the user-folder selectors
   (`OneDrive`, `OneDriveConsumer`, `OneDriveCommercial`).
3. Removes every provider credential and route selector in `pi_adapter.CREDENTIAL_ENV` (the authoritative provider
   table), plus `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX`, `CLAUDE_CODE_MESSAGING_TOKEN` and any
   `AWS_CONTAINER_CREDENTIALS_*` variable. Only names are inspected; values are never read or printed.

### The `real_home` opt-out

A test that genuinely needs the owner's home opts out with a mandatory reason:

```python
@pytest.mark.real_home("needs the owner's provisioned ~/.nexus-tools/python runtime")
def test_...():
    ...
```

The marker is registered in `tests/conftest.py`. A missing/empty reason fails the test. Credentials and supervisor
variables are still removed on the opt-out path.

The one host-dependent test that needs the opt-out now carries the marker itself:
`tests/test_mode1_preview.py::test_adopted_runtime_is_what_low_agents_run_and_rollback_restores` asserts the owner's
provisioned dedicated runtime (D83) and skips itself when that runtime is absent. R19C moved the runtime path from an
import-time `Path.home()` into the test body, so the module import no longer touches the real home and the opt-out is
declared where it is used. The central `REAL_HOME_NODE_IDS` registry in `tests/conftest.py` was removed once it became
empty; the marker mechanism is unchanged.

## Audit: every path found

Status values are **isolated** (no ambient path derives it; tests use `tmp_path` explicitly), **isolated by fixture**
(the autouse fixture is what closes it) and **exposed** (reachable from the ambient environment; no in-scope change
closes it).

| Surface | Reached through | Status | Evidence / notes |
|---|---|---|---|
| User home | `Path.home()`, `os.path.expanduser("~")` | isolated by fixture | `USERPROFILE`/`HOME` point at the disposable home. |
| Data root `~/.dcc` | `dcc.data_root()`: `DCC_DATA_ROOT` else `Path.home()/".dcc"` | isolated by fixture | `DCC_DATA_ROOT` removed; home is disposable. |
| Cross-project slots `<data root>/slots` | `orch.acquire_global_slot` via `orch._data_root()` | isolated by fixture | `_data_root()` returns `None` without `DCC_DATA_ROOT`; the D110 variable is cleared. Regression below. |
| Live API endpoint `<data root>/api/endpoint.json` | `terminal_host`, API/CLI paths | isolated by fixture | Derived from the data root, which is not live. |
| Live discovery/global config `<data root>/config.json` | `host.discover`, slot cap | isolated by fixture | Same data root. |
| `~/.nexus-agents` (previews, terminals) | `lowpreview.py`, `terminal_host.py`, `orch.py` default `agents_root` | isolated by fixture | `Path.home()` is disposable; tests that need a root pass `agents_root` explicitly. |
| `~/.nexus-tools` (agent git/python, agy, codex) | `agentgit.py`, `agentpython.py`, `orch.py`, `host.py` | isolated by fixture, except one reasoned opt-out | The disposable home has no `~/.nexus-tools`. The opt-out is the D83 runtime test listed above. |
| `~/.codex` | `transcripts.py` default provider stores | isolated by fixture | Default home is disposable; tests pass an explicit home. |
| `~/.local/share/kilo`, `~/.config/kilo` | `transcripts.py`, guard marker | isolated by fixture | `Path.home()` is disposable; `guard_loaded_marker` (`~/.config/kilo/...`) expands under it. |
| `~/.ollama/models` | `localmodels.py` | isolated by fixture | Only read when a local model route is configured; tests pass explicit roots. |
| `%LOCALAPPDATA%`, `%APPDATA%` | child processes and provider stores | isolated by fixture | Both are redirected into the disposable home and created. |
| Provider credentials (`DEEPSEEK_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, …) | `os.environ` in adapters, guards and child environments | isolated by fixture | Full Pi provider table plus Claude/Bedrock/Vertex selectors and AWS container prefixes. Regression below. |
| `ADCC_CONFIG`, `ADCC_PRIVACY_CONFIG`, `KILO_CONFIG`, `CLAUDE_CONFIG_DIR` | settings, privacy guard, child environments | isolated by fixture | Pointers to the live installation/registry are removed. |
| `OneDrive*` selector variables | `privacy_rules._user_roots` | isolated by fixture | Removed; the temporary home has no `OneDrive*` folders. |
| Live worktrees | `main_checkout`, `worktree_parent`, tasks | isolated | Tests build synthetic repositories under `tmp_path`; no default derives from the ambient environment. |
| Real `kilo`, `claude`, `codex`, `agy` executables | inherited `PATH`, `host` discovery | exposed | The suite points worker/architect commands at `tests/stubs/*` and `auto_architect` is false; the audit found no test that invokes the real binaries. `PATH` is not scrubbed because git and the interpreter must remain available. |
| Real dedicated interpreter (`~/.nexus-tools/python/3.14.10/python.exe`) | `sys.executable` | exposed, read-only | Tests legitimately spawn the running interpreter. It is executable tooling, not mutable NEXUS state. |
| `tests/test_mode1_preview.py` `test_adopted_runtime_is_what_low_agents_run_and_rollback_restores` | `Path.home()` in the test body | isolated by fixture, except one reasoned opt-out | R19C: the runtime path is computed after fixtures run and the test carries `@pytest.mark.real_home` itself, so nothing reads the real home at import. |
| `privacy/kilo_session_purge.py` default session-store path | `Path.home()/".local/share/kilo"` DB | isolated | No test imports or runs the purge tool; agents never run it with `--apply` (AGENTS). |
| Privacy guard user folders (`~/Documents`, `~/Desktop`, `~/Downloads`) | `privacy_rules._user_roots` | isolated by fixture | Resolved from the disposable home; the guard's refusal rules still apply to it. |

## Regression: negative controls (`tests/test_isolation_audit.py`)

- Every test gets a disposable home: `Path.home()` equals the created `USERPROFILE`/`HOME`/AppData roots and differs
  from the captured real home.
- A write to `~/.dcc/slots/isolation-audit-probe.json` lands in the disposable home. The real
  `~/.dcc/slots` folder is compared by a SHA-256 hash of its entry *names* before and after; contents are never
  opened, listed as text or printed. The temporary home is the only place the probe exists.
- Without `DCC_DATA_ROOT`, `orch._data_root()` is `None` and `dcc.data_root()` resolves under the disposable home.
- No credential name from the provider table is present in `os.environ` inside a test.
- Outer-environment credentials are genuinely removed: the test re-enters pytest in a child process with
  `DEEPSEEK_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` and `GROQ_API_KEY` set; the child loads the same conftest
  and asserts they are absent.
- The reasoned `real_home` marker exposes the captured real home to the opt-out test, and credentials stay removed.

## Limitations and open questions

- The real slots hash is a snapshot comparison. A live supervisor or worker that legitimately acquires/releases a
  slot during the few milliseconds between the two hashes would change the listing. The suite runs without live
  dispatches, so this is an external race, not test interference.
- The `real_home` opt-out gives the marked tests read access to the owner's profile by design; it must stay limited to
  the D83 runtime assertion and the R16A negative control.
- `PATH` is inherited. The suite is stub-driven, but a new test could invoke a real harness binary; that is a review
  obligation, not something this fixture can enforce without breaking git/interpreter discovery.
- No production change was needed for this audit. The audit found one pre-existing, unrelated intermittent failure
  during the full-suite baseline (`orch.config()` reads an empty `<state>/config.json`); see `reports/R16A.md`.
