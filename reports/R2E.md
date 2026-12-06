# R2E — Antigravity integration research

Mission R2, task R2E. Docs only: **no code changed, no tests added or modified, and `python -m pytest` was not run**
(nothing Python changed). The deliverable is a new research note, `docs/research/antigravity.md`.

## Files changed

| File | Change |
|---|---|
| `docs/research/antigravity.md` | New research note: what Antigravity is; surfaces and Windows support; versions; authentication model; headless/ACP operation, cancellation, models/effort, quotas; terms and pricing; NEXUS adapter assessment; precise owner action question; limitations. 21 official sources, each with URL and the version/date the page showed. |
| `reports/R2E.md` | This report. |

No other file was touched. In particular `docs/research/harnesses/draft-antigravity.json`,
`docs/research/harnesses/codex-and-antigravity.md`, `config/adapters/`, and all Python were left as they were.

## What was done, and what was deliberately not done

- Read `AGENTS.md`, `CLAUDE.md`, D26, D53, D71, D81, the earlier `docs/research/harnesses/codex-and-antigravity.md`
  and `draft-antigravity.json`, the capability matrix §2.4/§2.6, and the existing adapter manifests
  (`config/adapters/kilo.json`, `claude-code.json`).
- Fetched the official Google pages listed in the note's §1 (21 URLs) and extracted only what they state.
- Ran a **read-only presence check** for the CLI (no install, no login, no `agy` invocation, no credential read).
- Did **not** install, log in, make a provider or billed call, start an agent session, or run `agy --version/--help`
  (the CLI is not installed; and the task rules allow `--help/--version` only where the spec says so).

## Host fact (measured this session)

The task says "Antigravity is not installed". I verified what that means on this workstation with
`Get-Command`/`Test-Path` only:

```
{"geminiDir":false,"agyOnPath":false,"idePrograms":true,"workspaceCLI":true,"agyExe":false}
```

- `agy` is **not on PATH**, `%LOCALAPPDATA%\agy\bin\agy.exe` is **absent**, and `~\.gemini\antigravity-cli\` is
  **absent** → the automatable surface (CLI, headless, ACP) is not installed.
- The **GUI IDE** is present (`%LOCALAPPDATA%\Programs\Antigravity IDE\Antigravity IDE.exe`), and
  `%APPDATA%\Antigravity\bin\agy-node.cmd` exists (an Electron-as-Node launcher, not the `agy` CLI).
- No credential store, log, state directory or protected root was read.

The note records this precisely rather than repeating the blanket "not installed" claim, because the distinction
matters for what NEXUS can drive.

## Decisions made alone (and why)

1. **Automatable surface = the CLI.** I treated the assignment's "Antigravity is not installed" as referring to `agy`
   (the only documented machine surface), and separately recorded that the GUI IDE is present. This keeps the note
   honest about the host while matching the operational fact.
2. **ACP is the preferred NEXUS transport; headless is the first-slice fallback.** The docs give ACP an in-band
   cancel, resume and session config options, while headless explicitly rejects `control_request` and has no in-band
   cancel. This follows the existing Kilo/ACP work (R1D, D48).
3. **Consumer personal-OAuth is the only non-per-token route.** Workspace accounts do not include an Antigravity plan;
   Gemini API keys, ADC and Gemini Enterprise are separate (potentially billed) routes. Marked the "no service
   account for the consumer CLI" conclusion as inferred.
4. **Counted 21 sources.** Measured with a command over the note's source table, excluding two URLs that are
   referenced but were not fetched and the client-rendered `/releases` page that returned no data.
5. **App date caveat.** The changelog's v2.38.0 entry rendered its month as masked ("`3, 2026`"); I recorded
   **2026-12-03**, corroborated by the Dec 3, 2026 product-home post, and flagged the mask in the note.
6. **CLI version from the manifest, not the releases page.** `/releases?tab=cli` is client-rendered ("Loading
   releases…"), so the authoritative current version is the official manifest (1.5.25) linked by `install.ps1`.
7. **No adapter and no config edit.** D71's pattern applies: the next step is a bounded, owner-authorised probe, not
   an implementation. The existing draft manifest was not modified (outside the write scope).
8. **No `pytest` run.** The task's check rule says docs-only tasks state that no code changed; running the suite would
   prove nothing about a Markdown file and would consume the heavy lane. This is recorded rather than implied.

## Commands and results (run in this worktree, final head)

- `git status --short` plus `git log --oneline -5` and `ls` — inspected the branch and existing files; branch at the
  start was `09b368c`.
- Read-only presence check (PowerShell `Get-Command`/`Test-Path`) — output quoted above; `agy` absent, IDE present.
- Web fetches (all succeeded unless noted): the 21 URLs in the note's §1. `docs/install.md` returned the Authenticate
  page; `/releases?tab=cli` returned only "Loading releases…" and yielded no version list.
- Source count over `docs/research/antigravity.md`:

  ```
  source_table_rows 21
  distinct_source_urls 21
  distinct_urls_anywhere 26
  lines 493 chars 36222
  ```

- No test command was run. There is no code change to test.

## Sources consulted

The 21 official Google-hosted sources are listed with URLs and version/date in `docs/research/antigravity.md` §1:
product home, getting-started, authenticate, plans, models, workspace, pricing, terms, CLI headless, CLI ACP, the
ACP editor guide, CLI reference, `/effort`, troubleshooting, MCP, settings, SDK overview, SDK authentication,
changelog, the Windows `install.ps1`, and the Windows auto-updater manifest. Two further URLs (the ACP specification
and the SDK GitHub/PyPI pages) are named but were not fetched and are not counted.

## Owner approvals this research would require

Stated as a ready-to-paste question in the note's §9. In summary, before any integration work:

1. **Install** the Antigravity CLI (`agy`), a third-party user-space install from the official `install.ps1`
   (`%LOCALAPPDATA%\agy\bin`), at a pinned version or with auto-update accepted; the manifest currently reports
   **1.5.25** (SHA-512 quoted in the note).
2. **Choose the account and log in:** a personal Google account on a consumer plan via Google OAuth — not a Workspace
   account (no Antigravity plan), not a Google Cloud project (pay-as-you-go), and not a Gemini API key.
3. **Consent** to the Antigravity Additional Terms and the data-use wording (Interactions may be used and
   human-reviewed; telemetry can be turned off, but Google still processes data to provide the service).
4. **Billing safety:** confirm **AI Credit Overages = Never** and `useG1Credits` off, with no auto-spendable balance.
5. **Authorise one bounded Phase 1** (one minimal real turn, one ACP cancel, one resume) under the plan, in a
   throwaway repo.

## Limitations and open questions

- **No live behaviour was observed.** All operational claims are from official docs fetched 2026-12-06. Headless event
  shapes, cancel latency, resume retention, Windows signal behaviour, and whether `/effort` / `/usage` headless
  invocations make no model call are unverified.
- **No credential was read.** Whether `agy` silently reuses the IDE's `gemini:antigravity` keyring entry (reported by
  the earlier note) is unknown.
- **Release dates are partly masked** and the `/releases` page is client-rendered; the manifest is the strongest
  version source here.
- **SDK and managed-cloud routes** were not assessed for NEXUS; the Python SDK is 0.1.24 alpha and billed via a
  Gemini API key/ADC, and the managed REST/gRPC service was referenced but not fetched.
- **Third-party models over ACP** may be restricted to specific editors; per-run settings isolation has no documented
  path; numeric quotas are unpublished.
- **Terms reading is engineering judgement, not legal advice.**
