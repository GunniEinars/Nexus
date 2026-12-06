# R2F — Lightweight harness research update (Pi and others) against D71

Mission R2, task R2F. **Docs only; no runtime code, test, configuration or dependency was changed.** Branch
`r2f-lightweight-harnesses`, worktree `wt-r2f-lightweight-harnesses`, based on `main` at `6653c43`.

## Files changed

- `docs/research/lightweight-harnesses.md` (new) — the research note. It identifies the exact Pi project and
  release D71 refers to, re-checks its architecture and controls at v1.8.0, compares Aider, OpenHands, Goose,
  OpenCode, Crush and Cline CLI, states exactly what a bounded Pi probe would install, and gives the recommendation
  and the owner approval a probe would need. It has 57 numbered sources.
- `reports/R2F.md` (this report).

No other file was modified. No file under `state/logs/` was read; no protected location, provider session or
credential was touched. `pi`, `codex` and `antigravity` are not installed, so no `--help`/`--version` of them was
run. Nothing was installed, no login was made, no provider or billed call was made, and no harness was run.

## What the note establishes

1. **Pi is `earendil-works/pi` v1.8.0, commit `867444aa64f64a5dd69efe74a620530fa5fd37ea`, MIT.** It is still the
   latest release on 2026-12-06 (published 2026-12-03); the repository was pushed again on 2026-12-06. D71's
   assessment stands: tiny default prompt, JSONL/RPC, in-band abort, session resume, relocatable agent directory,
   native Windows, no permission layer, and the same gotchas.
2. **The one material change since D71 is native MCP in 1.8.0.** D71's adapter sketch already disables MCP; that
   remains correct. Pi has no ACP mode documented and no approval/permission layer.
3. **The alternatives are credible but not lighter for this purpose.** Goose 1.62.0 and OpenCode 2.4.5 are active,
   support MCP and ACP, local models, permissions and headless JSON; Cline CLI 3.0.76 is similar but defaults to
   auto-approval and has no shell deny list; Crush 0.105.0 is FSL-1.1-MIT (not OSI until its two-year conversion)
   and has no documented one-shot JSONL; Aider has no tool-call agent loop and has slowed; OpenHands CLI is
   explicitly no longer maintained; mini-swe-agent is unchanged and unsuitable on Windows.
4. **Recommendation: keep D71's "no adapter now."** The only next step remains one bounded, owner-approved Pi probe:
   pinned v1.8.0 Windows x64 binary, SHA-256 verified, no package manager, `--offline`, no MCP, no login, NEXUS-owned
   agent directory and guard, against the existing local Qwen3.5-4B. Do not substitute another harness in this wave.
5. **Exact probe install:** `pi-windows-x64.zip`, 62,045,181 bytes, SHA-256
   `0281e77aa0f6f0c7d7dbdc06dd1506595641fc33668bade8ab5e319d686ed879`, extracted under
   `%USERPROFILE%\.dcc\tools\pi\1.8.0`, one HTTPS download, no npm/pip/winget/choco/brew/go, no PATH/registry/admin
   changes. Runtime is `--offline` with only the loopback LM Studio endpoint; no model weights are included.

## Decisions taken alone (and why)

1. **Wrote the note at `docs/research/lightweight-harnesses.md`, exactly as the write scope says.** It is not under
   `docs/research/harnesses/`, even though the prior Pi study lives there.
2. **Kept D71's decision instead of reopening the adapter.** The task is an update against D71's criteria, and the
   evidence supports the same next step: one probe, then build/drop. Changing the decision would require owner
   authority the task does not grant.
3. **Treated native MCP as the only material delta in Pi.** v1.8.0 is the same tag as D71's source study; the
   prompt builder and the known traps are unchanged. The MCP surface is new and should be disabled in the probe.
4. **Did not propose an alternative probe.** OpenCode and Goose are the strongest fallbacks if the owner prioritises
   ACP/permission plumbing over prompt size, but each is a larger product with a larger install and security review.
   Recommending one now would contradict the "lightweight" criterion and the task's no-install rule.
5. **Excluded Crush on licence.** Its `FSL-1.1-MIT` is source-available with a competing-use restriction, not OSI
   at the assessed release; this follows the earlier survey's free/open-source preference. It is not a legal
   conclusion, and the report says so.
6. **Rejected OpenHands CLI on currency and Windows.** Its own README says it is no longer actively maintained and
   points to Agent Canvas; its latest release is 1.16.0 (2026-05-08) and its assets are Linux/macOS only.
7. **Treated Aider as a different interaction model, not a worker.** The model has no shell tool; Aider applies
   edits and can run tests itself. It also has no documented JSON event stream, MCP or ACP, and its maintenance has
   slowed.
8. **Did not present "not documented" as proof of absence.** For Pi ACP and for the competitors' sandboxes, the note
   says the current docs do not describe the feature; it does not claim a hidden mode cannot exist.
9. **Did not estimate the model download or the extracted Pi footprint.** The 62 MB compressed size and SHA-256 are
   measured from the release metadata; the extracted file list and model weights were not downloaded and are marked
   unverified. A fresh Qwen3.5-4B download would be a separate approval.
10. **Used 2026-12-06 as the access date for every URL.** The D71 source study is dated 2026-12-05 and is cited as
    such.

## Sources consulted

57 numbered sources are listed in `docs/research/lightweight-harnesses.md` §8. They are:

- the repository's D71, the D71 Pi source study, `COMPARISON.md` and the earlier harness survey;
- the Pi v1.8.0 repository/release metadata, `SHA256SUMS`, and the v1.8.0 `security`, `cli`, `json`, `mcp`, `models`,
  `settings`, `rpc`, `windows` docs plus `print-mode.ts` and `rpc-mode.ts`;
- GitHub repository/release metadata and official docs for Aider, Goose, OpenCode, Crush, Cline CLI, OpenHands CLI
  and mini-swe-agent.

The note records the URL, the version/tag and the access date for each claim. Hosted-provider and local-model
coverage is recorded for every candidate; prompt-size claims for the alternatives are explicitly **not measured**.

## Commands and results (run in this worktree)

| Command | Result |
|---|---|
| `git status --short` (before writing) | Clean; no tracked or untracked changes. |
| `git status --short` (after writing) | `?? docs/research/lightweight-harnesses.md` before commit. |
| `git diff --check` (working tree) | Exit 0; no whitespace errors. |
| `git diff --check 6653c43..HEAD` | Exit 0; no whitespace errors in the two committed files. |
| `wc -l docs/research/lightweight-harnesses.md` | 464 lines. |
| `awk '/^## 8\. Sources/{f=1} f && /^[0-9]+\. /{n++} END{print "sources=" n}' docs/research/lightweight-harnesses.md` | `sources=57`. |

**No test suite was run.** No Python or other code changed; the task is docs-only. `python -m pytest` is therefore
not applicable and was not run. No provider CLI was invoked and no harness was installed or executed.

## Limitations

- **No runtime measurement.** Pi's 1.3–1.6k first-prompt figure is D71's source estimate, not a measurement in this
  session. No competitor prompt was measured, so "not lightweight" is an inference from product shape and docs.
- **No archive inspection.** The Pi zip was not downloaded; its extracted file list and footprint are unverified.
  The compressed size and SHA-256 are from the GitHub release metadata and `SHA256SUMS`.
- **No source-level audit of the alternatives.** Aider's lack of MCP/ACP and the competitors' sandbox statements are
  based on the current docs, not a full source review. "No OS sandbox documented" is not a proof of absence.
- **OpenCode non-interactive permissions.** The official docs describe `allow`/`deny`/`ask` and say non-interactive
  clients must decide how to handle `ask`; third-party reports of exit-code behaviour on auto-rejection were not
  adopted as fact.
- **GitHub metadata is a snapshot.** Versions, dates and last-push times change after 2026-12-06.
- **Web access worked.** All cited URLs were reachable on 2026-12-06; no section is marked unverified because the
  web was unreachable.

## Owner approvals required

The note asks for exactly one approval, quoted in §7.1:

> I approve downloading and extracting the Pi v1.8.0 Windows x64 release `pi-windows-x64.zip` (62,045,181 bytes,
> SHA-256 `0281e77aa0f6f0c7d7dbdc06dd1506595641fc33668bade8ab5e319d686ed879`) into
> `%USERPROFILE%\.dcc\tools\pi\1.8.0`, and running one bounded Pi probe against the existing local Qwen3.5-4B
> LM Studio endpoint, inside a NEXUS Job Object and a disposable worktree, with `--offline`, `--no-mcp`,
> `--no-approve`, no provider login, no provider key, no network beyond loopback, a 30-minute wall clock, and no
> PATH, registry or administrator changes.

Two prerequisites are recorded in the note: Git Bash must be present for the `bash` tool (otherwise use
`powershell` or stop; installing Git for Windows is a separate approval), and the Qwen3.5-4B Q4_K_M model must already
be available (otherwise a model download is a separate approval). If the owner refuses, D71's decision stands: no
adapter, and no alternative harness is installed in this wave.

## Open questions for the owner

1. Approve or refuse the Pi probe above.
2. If the priority is ACP or a ready-made permission layer rather than the smallest prompt on a CPU host, should
   OpenCode or Goose receive a separate, larger evaluation? The note recommends deferring that until the Pi probe
   answers the D69 question.
3. If the probe passes, should the extracted binary and NEXUS-owned config be retained for adapter work or deleted
   with the evidence recorded in EVIDENCE? The note recommends retention on pass and deletion on failure.
