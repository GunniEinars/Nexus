# Critical-path reuse research (D156, 2026-12-09)

Two independent research agents checked these candidates on 2026-12-09, applying POL2: authoritative repository,
maintainer, releases, recency, advisories and licence. Stars were not counted as proof. **UNVERIFIED** marks what they
could not confirm. Only what is still to be built was researched.

| Item | Best candidates | Licence | Maintenance and authenticity | Decision | Why |
|---|---|---|---|---|---|
| **Claude usage against the 5-hour and weekly limits, per account** | Claude Code's own `rate_limit_event` in stream-json (`status` allowed/allowed_warning/rejected, `rateLimitType` five_hour/seven_day, `utilization`, `resetsAt`); statusline `rate_limits` ([docs](https://code.claude.com/docs/en/statusline)) | Anthropic | Official. The event schema is undocumented (issues only). Emitted for Team seats: **UNVERIFIED** | **Build on it** (`normalize_claude.py` already sees `rate_limit_event`) | Real numbers, reset time included, no content, one stream per config dir |
| Third-party usage trackers | [ccusage/ccusage](https://github.com/ccusage/ccusage); [Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor) | MIT / MIT | ccusage very active, **telemetry on by default**; Monitor slowing (last push 2026-07) | **Borrow ideas only** | Both parse whole transcript files (content included), and their limits are estimates |
| **Account switch** | `CLAUDE_CONFIG_DIR` ([env vars](https://code.claude.com/docs/en/env-vars)): one absolute dir per account | — | Official | **Build our own** (thin) | The switch is the environment value at principal launch; usage and parking keyed per dir |
| **Per-mission cost and model routing** | Claude Code `--model` aliases (opus/sonnet/haiku), `ANTHROPIC_DEFAULT_*_MODEL`, subagent `model:`, `--fallback-model` ([model config](https://code.claude.com/docs/en/model-config)); [LiteLLM](https://github.com/BerriAI/litellm); OpenRouter | MIT core / proprietary SaaS | LiteLLM active, but **PyPI 1.82.7–1.82.8 were backdoored (2026-03)** | **Build our own routing table on Claude Code's flags.** Reject LiteLLM and OpenRouter for the principal | Subscription (OAuth) traffic cannot go through API-key proxies, and both would be billed routes (D14) |
| **Long runs, limit resets, stall detection** | Claude Code headless: `--resume <session>`, `--max-budget-usd`, `system/api_retry` events, SIGINT vs SIGTERM ([headless](https://code.claude.com/docs/en/headless)). Community auto-resume scripts (e.g. terryso/claude-auto-resume) | — / MIT | Official. Known bug: a limit hit can return `subtype:"success"` with `is_error:true`, exit 0 (still current: **UNVERIFIED**). Community tools are single-author terminal scrapers | **Build our own in the supervisor** on the structured events | Park on `rejected`/`is_error`, record `resetsAt`, resume with `--resume`; stall means no stream event for N minutes |
| Claude Agent SDK | anthropics/claude-agent-sdk-python, -typescript | Anthropic Commercial Terms | Official; had a `rate_limit_event` parse bug | **Do not adopt now** | Same binary underneath; Anthropic's terms restrict subscription login through third-party products. The CLI gives the same events |
| Claude Code features NEXUS might duplicate | Hooks (Stop, SessionEnd, Notification), subagents with a model each, `--json-schema` structured output, `availableModels`, MCP | — | Official | **Adopt selectively** | `--json-schema` for review verdicts, a hook heartbeat for stall detection, a Haiku subagent for small checks |
| **Approve, merge, Push and conflicts with `main`** | git CLI: `merge-tree --write-tree` (no side effects, since 2.38), `commit-tree`, `update-ref <new> <old>`, `rerere`; `git replay` is experimental | GPL-2.0 (invoked only) | Official | **Adopt, keep shelling out to git** | Conflict detection without touching the worktree; `update-ref` compare-and-swap never silently overwrites the owner's `main` |
| Git libraries | dulwich, pygit2, isomorphic-git | Apache/GPL, GPLv2+exception, MIT? (**UNVERIFIED**) | Active | **Reject** | None matches git's own merge; native layers add risk under Low integrity |
| **Diff review UI** | [@git-diff-view/react](https://github.com/MrWangJustToDo/git-diff-view) (beware the look-alike Topi9999 repo); [react-diff-view](https://github.com/otakustay/react-diff-view) as fallback; diff2html; Monaco | MIT | git-diff-view active (0.x); react-diff-view since 2017; Monaco loads from a CDN by default | **Adopt @git-diff-view/react** (pinned, no CDN) | Split/unified views and comment slots for "reject with a note" on a line |
| **Morning report** | None of the tools has one. OpenHands' per-run cost log is the closest | — | — | **Build our own** from NEXUS's records | Tasks merged with trailers, evidence, rejected/parked with reasons, conflicts and how they were resolved, usage per role and account |
| Multi-agent tools for ideas | Vibe Kanban (Apache-2.0; the company shut down in 2026-04, now community, with a recent fix for git option injection); Claude Squad (AGPL, tmux); Aider (Apache-2.0, slowing); OpenHands (MIT, Docker/WSL); Nimbalyst (MIT, Windows); Conductor (Mac-only, proprietary) | various | See left | **Borrow ideas, reuse no code** | Vibe Kanban's ahead/behind badge and Resolve / Open in editor / Abort flow; Aider's "(aider)" authorship; OpenHands' cost per run |

## Top recommendations

1. **Limits and parking (CP15, R15):** use `rate_limit_event` and `is_error` as the source of truth per account. Park
   on `rejected`, store `resetsAt`, resume with `--resume <session>`, and stop with SIGINT. Test the known
   false-success case (D26). Do not adopt ccusage or the Usage Monitor.
2. **Accounts (CP17):** one `CLAUDE_CONFIG_DIR` per account, chosen at launch. Its sign-in files are labelled
   no-read-up for workers.
3. **Model mix (CP16):** a per-project role → `--model` table, plus `--fallback-model`; a Haiku subagent for small
   checks inside a run. No LiteLLM or OpenRouter for the principal.
4. **Merge flow (CP3, R13):** `merge-tree --write-tree` on every poll and before merging; `commit-tree` plus
   `update-ref` compare-and-swap; `rerere` on; a worker resolves conflicts in a fresh worktree (Vibe Kanban's
   pattern). Validate every ref name and pass `--` before paths.
5. **Diff review (CP3):** `@git-diff-view/react`, pinned, installed locally, with notes on lines that become the
   rejection note.
6. **Stalls (CP15, R11):** a hook or stream heartbeat; no event for N minutes means stalled, then cancel and retry
   with the reason recorded.
