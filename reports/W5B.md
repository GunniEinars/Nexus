# W5B — Connections view

## What changed

- `apps/desktop/src/views/ConnectionsView.tsx` (new) — named export `ConnectionsView({ bridge: Bridge })`.
  - Loads `bridge.host()` on mount with loading, error (`role="alert"` + Retry), and no-profile states.
  - No profile: “This computer has not been discovered yet” with a single Rediscover button.
  - With a profile: “Last discovery” header with `staleness(profile.discovered_utc, new Date())`, an amber warning
    when stale (plus `stale_hint`), and the Rediscover button.
  - Rediscover calls `bridge.control("host_discover")`, shows “Discovering…” with the button disabled, then reloads
    `host()`. A synchronous ref guard admits only one call per click burst (including a double click before React
    disables the button). A rejection shows an alert and leaves the previous profile on screen.
  - “This computer” card: name, short host id with the full id in a `title` and as copyable mono text, OS/machine,
    CPUs, RAM, GPUs, the `gpu_note` verbatim, the data root, and the identity resource policy read-only.
  - Harnesses table from `harnessRows` (path, version, adapter text, shims + shim note); local-runtimes table from
    `runtimeRows` (installed, endpoint, reachable/unreachable with error/not probed, version, models); tools table
    from `toolRows`; `profile.notes` as plain text.
  - No polling. Every profile string is rendered as React text, never HTML.
- `apps/desktop/src/views/ConnectionsView.css` (new) — only Signal 2 tokens, all new classes use the `cv-` prefix.
  Fact grids and tables wrap/scroll horizontally so they stay readable at 1280×800.
- `apps/desktop/src/views/ConnectionsView.test.tsx` (new) — 7 tests using `FakeBridge.data.host`; discovery tests use
  subclasses that record `controls`, defer the control promise, or reject it.

No contract, model, `App.tsx`, or other view file was changed.

## Decisions made alone

- **Host name once.** The name (`profile.name ?? identity.name ?? "unknown"`) appears only as the “This computer”
  card subtitle, not also as a duplicate “Host name” fact. This keeps the readable surface clean and makes
  text queries unambiguous.
- **`stale_hint` whenever present.** The API always supplies it for a discovered profile (“run `dcc host discover`
  to refresh”), so it is shown as supporting text; the amber warning tone and “stale” label appear only when
  `staleness(...).stale` is true.
- **One Rediscover button at a time.** When the profile is null the topbar is not rendered; the empty state owns the
  only Rediscover button. This avoids two identically named buttons.
- **Full host id twice, deliberately.** The short id is displayed with the full id in its `title`; the full id is
  also rendered as selectable mono text next to it so it can be copied without a clipboard API.
- **Error text.** Errors are reduced to `Error.message` when available, otherwise `String(error)`.
- **Extra runtimes.** `runtimeRows` already supports unknown local runtimes, so profiles with more than Ollama/LM
  Studio are listed. The test uses a third runtime to cover the “not installed” state while keeping Ollama reachable
  and LM Studio unreachable.
- **One shim note per card.** The note “script shim — reported only, never launched automatically” is rendered once
  below the harness table, so any number of shim rows still yields one explanation.
- **Busy guard.** The ref is set before the first `await`, so a double click cannot issue a second
  `control("host_discover")` even before the disabled attribute is committed.

## Verification (run from `apps/desktop`)

| Command | Result |
| --- | --- |
| `node node_modules/typescript/bin/tsc --noEmit -p .` | exit 0, no diagnostics |
| `node node_modules/vitest/vitest.mjs run src/views/ConnectionsView.test.tsx` | exit 0 — 1 file passed, 7 tests passed |
| `node node_modules/vitest/vitest.mjs run src/views/ActivityView.test.tsx` | exit 0 — 1 file passed, 16 tests passed |
| `node node_modules/vitest/vitest.mjs run --maxWorkers=4` | exit 0 — 46 files passed, 506 tests passed, 1 skipped (507) |
| `node node_modules/vitest/vitest.mjs run` | exit 1 — 1 file failed, 45 passed; 1 test failed, 505 passed, 1 skipped (507) |
| `node node_modules/vitest/vitest.mjs run --exclude src/views/ConnectionsView.test.tsx` | exit 1 — 1 file failed, 44 passed; 1 test failed, 498 passed, 1 skipped (500) |

The plain whole-suite run fails only the pre-existing `ActivityView` “renders a bounded page of entries for
10 000 events” test with `TestTimeoutError` (5 s). That test passes alone (16/16 in 1.52 s) and the whole suite
passes with `--maxWorkers=4`. It also fails with this worktree's new test file excluded, so the timeout is a
load-sensitivity of the existing 10 000-event test under default parallelism on this shared workstation, not a
regression from W5B. I did not modify that test (out of scope).

The heavy-lane acquire command was refused by the content-free guard; I did not work around the refusal, so the
plain parallel run was not retried under a lane lock.

## Limitations / open questions

- No native/browser screenshot pass was done. The view was exercised in jsdom only; the CSS is tokens-only and
  table wrappers scroll, but visual acceptance at 1280×800 remains for the principal/owner.
- The plain `vitest run` result above is the only non-green run; the same 507 tests pass with bounded worker
  parallelism and the failing file is unrelated and reproducible without this change.
- No Python tests were run: the write scope is TypeScript-only.
