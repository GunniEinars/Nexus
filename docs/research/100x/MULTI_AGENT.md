# Multi-agent engineering systems: 100X Lab, Parallel, 100x-orchestrator and 100xprompt compared with NEXUS

**Task R12C — research only; no implementation.** This note studies four candidates named in the assignment and
compares them with the NEXUS implementation that exists in this repository. It proposes, but does not build,
specialized roles, workflow templates and a bounded agent-to-agent channel.

**Access date for every public source: 2026-12-07 (UTC).** NEXUS claims are cited to repository paths and decision
ids, because the implementation is local. Public facts are cited to the URLs in §10 and nowhere else. Nothing in
this note was installed, cloned, imported, executed or run as a setup script. No `state/logs/` folder was read and no
credential was used.

## 0. Evidence labels and the identity problem

| Label | Meaning |
|---|---|
| **V-src** | Verified by reading source code, a repository API response, or a LICENSE file fetched in this session. |
| **V-http** | The URL was fetched and its content says this. This is existence/content evidence, not a behaviour test. |
| **V-docs** | The product's official documentation says this. The product was not run. |
| **claim** | A marketing, README or landing-page statement that no fetched artefact independently establishes. |
| **unverified** | The URL was not fetched, returned 404, or no artefact exists that could establish the claim. |
| **inferred** | A conclusion I draw from the fetched evidence; it is not stated by the source. |

**The exact product the owner saw is not established.** The four names are not one product; the fetched evidence
shows at least four different identities:

1. **100X Lab** (`100xlab.ai`) — a self-described R&D lab and a crypto "100X Protocol" (CPT/USDC, votes, yield) [S1,
   S2]. It says "This is not a company" [S2]. Its Privacy and Terms links are `#`, and its "OPEN SOURCE" cards link
   `githubUrl: "#"` [S1].
2. **Parallel** (`tryparallel.xyz`, canonical `parallel.dev`) — a closed desktop binary with a marketing site [S5,
   S13]. The site's footer links `github.com/anthropics/parallel/releases` (404) [S12], while its JavaScript falls
   back to `github.com/0xHarbs/parallel/releases` [S7] and its release API names `0xHarbs/parallel` [S8]; that
   repository is not public (404) [S43–S45]. 100X Lab claims Parallel is "the framework we built the 100X agentic
   factory on top of" [S1], but no ownership or licence document establishes that relationship.
3. **100x-orchestrator** (`github.com/aj47/100x-orchestrator`) — an independent Python/Flask/Aider prototype by the
   GitHub user `aj47` [S14, S23]. No fetched source connects it to 100X Lab or 100xprompt.
4. **100xprompt / 100X Code** (`100xprompt.com`) — a commercial product of "100X Prompt Pvt. Ltd." [S27] with an npm
   CLI package `100xprompt-cli` (0.1.192) [S39] and extensive documentation [S29–S38]. Its npm repository field points
   at `nipurn123/100xprompt`, which is not public (404) [S40].

"100X" is therefore a crowded brand, not a single architecture. The comparison below keeps the four candidates
separate. The `100X Protocol` is a token/voting protocol, not an engineering harness; it is treated as a product claim, not
as an agent system.

## 1. 100X Lab (`https://100xlab.ai/`)

### 1.1 What it genuinely offers

The fetched homepage is a marketing/early-access page for an "R&D lab" that says it "open-sources what we can" and
describes two featured projects: **The 100X Protocol** and **PARALLEL** [S1]. The Protocol page describes a
community idea market: deposit USDC for CPT, vote on ideas, and "autonomous agent swarms build and ship the winners as
open-source public goods — every week" [S1, S2]. The page calls the Protocol "an experiment" and says "We don't know
if it works yet" [S2].

The page also displays protocol metrics ("ACTIVE AGENTS 24/24", "COMPUTE LOAD 88%", a leaderboard with vote counts)
[S2]. Those are page contents; no API, dashboard or agent system was fetched that would corroborate them.

**No technical architecture, repository, package, CLI, licence or agent runtime is published on the fetched pages.**
The "OPEN SOURCE" cards for Portal, Persona and Paladin render `githubUrl: "#"` [S1]. The `/docs` and `/alpha` links
return 404 [S3, S4]; the Protocol page's own DOCS and ALPHA links point at the same missing surfaces [S2].

### 1.2 Claim vs established

| Claim (marketing) | What the fetched source establishes |
|---|---|
| "Autonomous agent swarms build and ship the winners … every week" [S1, S2] | A sentence on a landing page. No swarm implementation, repository, API or run evidence was fetched. **claim / insufficient evidence.** |
| "We open-source what we can" and three "OPEN SOURCE" projects [S1] | The source links are `#`; no repository URL is present. **claim; unsupported by the page.** |
| PARALLEL is "the framework we built the 100X agentic factory on top of" [S1] | A link to `tryparallel.xyz`; no ownership, licence or code evidence. **claim.** |
| Metrics such as 24/24 active agents, 88% compute load, $1,000,000 deposited, 1,247 votes [S2] | Static page text. No data source or API. **V-http (the text exists), not established as fact.** |
| "This is not a company. This is a protocol" [S2] | Stated on the page; no legal entity or jurisdiction was fetched. **claim.** |

### 1.3 Architecture, licence, maturity

- **Architecture:** not published. The only architectural words are "agentic system", "agent swarms" and "agentic
  factory" [S1, S2]. There is no component list, protocol, data model or deployment description.
- **Licence:** no LICENSE file, repository or SPDX id was fetched. The page is "© 2026 100X. All rights reserved."
  [S1]. The open-source claim is not backed by a licence. **unverified.**
- **Maturity:** earliest/experimental. The page itself is a waitlist; `/docs` and `/alpha` are 404; legal links are
  `#`; the featured "open source" links are `#`. **V-http.**

### 1.4 Bearing on the assignment

100X Lab provides no reusable engineering component and no verifiable multi-agent system. Its only relevant content
is the **claim** that swarms build software and the **claim** that Parallel is its framework. Neither should drive a
NEXUS decision without evidence.

## 2. Parallel (`https://tryparallel.xyz/`)

### 2.1 What it genuinely offers

The landing page describes "the terminal built for agents": one terminal to plan, execute and review; summarise every
session; chain prompts across sessions; write a plan in Markdown, convert it to issues, and have "an independent AI
review it before a single line of code is written"; and "run agents in parallel across isolated branches" with live
status, test results, diff stats and summaries from one board [S5]. Pricing is a 14-day free trial and $20/month for
"up to 50 parallel terminals"; the page says "Local, no cloud lock-in" [S5].

The page's release API returns `v0.1.10`, published `2026-03-20T12:12:12Z`, repo `0xHarbs/parallel`, with desktop
assets including `Parallel-0.1.10-x64.exe`, `.dmg`, `.AppImage` and `.deb` [S8]. That establishes that the site
**claims to distribute** a Windows/macOS/Linux desktop build. I did not download or run it, so its behaviour is
unverified.

The public GitHub repository named by that API (`0xHarbs/parallel`) returns 404 for the repository, its releases and
its contents [S43–S45]. The site's static footer links `github.com/anthropics/parallel/releases`, which is also 404
[S12]. The canonical URL in the page metadata is `parallel.dev` [S5]; `parallel.dev` returned only a JavaScript shell
("Parallel") [S13]. No documentation site, changelog or source was fetched.

### 2.2 Claim vs established

| Claim (marketing) | What the fetched source establishes |
|---|---|
| "Run agents in parallel across isolated branches" [S5] | A page sentence. No source, no run evidence. **claim.** |
| "Plan … convert it to issues in one click, and have an independent AI review it" [S5] | A page sentence. No issue integration or reviewer implementation fetched. **claim.** |
| "Summarise every session … chain … orchestrate … review & merge" [S5] | Product description; no docs or binary was run. **claim.** |
| A downloadable v0.1.10 build exists [S8] | The site's own API lists assets and sizes. **V-http (listing), unverified (the binary works).** |
| "Local, no cloud lock-in" [S5] | A page sentence; no network behaviour was observed. **claim.** |
| The public repository / release page [S7, S12, S43–S45] | 404. **unverified.** |

### 2.3 Architecture, licence, maturity

- **Architecture:** the page describes a desktop terminal/session manager with per-session branches, a plan/issue
  surface and a status board [S5]. The implementation is not public; the asset names show a packaged desktop app but
  not its framework. **unverified beyond the page.**
- **Licence:** no LICENSE file or SPDX id was fetched; no public repository. "© 2026 PARALLEL" [S5]. **unverified /
  proprietary.**
- **Maturity:** v0.1.10 (2026-03-20), pre-1.0; binary-only; no public docs, source or release notes were fetched;
  `/releases`, `/download` and `/pricing` are 404 and the public release links are broken [S9–S12]. **V-http +
  unverified.**
- **Authenticity:** the site presents a product, but the owner/organisation is not identified beyond the name
  "PARALLEL". Two different GitHub targets are referenced (one wrong, one missing). The 100X Lab claim of authorship
  is not corroborated. **inferred.**

### 2.4 Bearing on the assignment

Parallel is the closest conceptual match to NEXUS's "orchestrate + review + merge" surface, but the only evidence is
a marketing page and a binary release listing. Nothing can be reused, and its claims cannot be treated as
requirements. The useful ideas are the **attention states**, **auto-summaries**, **plan-to-issues** and
**per-session diff/test statistics** described in §5.

## 3. 100x-orchestrator (`https://github.com/aj47/100x-orchestrator`)

### 3.1 What it genuinely offers (verified in source)

The repository describes "an orchestration system for managing AI coding agents" that uses **Aider** for coding and a
web interface for monitoring [S14]. The fetched source confirms a Flask application (`app.py`), an orchestrator loop
(`orchestrator.py`), an `AgentSession` wrapper around the `aider` CLI, a LiteLLM "manager" prompt, an SQLite database
and a GitHub pull-request manager [S14–S20].

What the code actually does:

- **One user task, N agents.** `initialiseCodingAgent` takes a `task_description` and `num_agents` (default 2) and
  creates that many agents **for the same task** [S15]. There is no task decomposition, no per-agent subtask and no
  dependency graph.
- **Workspace isolation is a temporary directory plus a full clone**, not a git worktree: `tempfile.mkdtemp`, `git
  clone`, `git checkout -b agent-<id>` [S15]. The repository's "Workspace Isolation" claim is therefore a separate
  clone per agent, not `git worktree` isolation [S14, S15].
- **Aider runs with `--yes`** and no sandbox [S16]. The manager loop asks a LiteLLM model for JSON `{progress,
  thought, action, future}` and forwards actions such as `/instruct`, `/run`, `/add`, `/git`, `/finish` to the Aider
  process [S15, S17, S18].
- **No inter-agent communication.** Each Aider session is separate; the manager talks to each Aider instance. No
  agent sends a message to another agent [S15, S16].
- **Review/verification:** none. On `/finish`, the manager generates a PR description and `PullRequestManager` commits
  with `git add .`, pushes the branch and opens a PR against `main` [S18, S19]. There is no reviewer, test gate,
  ancestry check or evidence record. The PR can request reviewers, but that is a GitHub request, not an automated
  review [S19].
- **No persistent mission:** state is agents/tasks/config in SQLite; there is no goal tree, continuation, budget or
  completion gate [S15, S21].
- **Security:** the push URL embeds the GitHub token in the remote URL (`https://x-access-token:<token>@github.com/...`)
  [S19]; `shell=True` is used for git commands [S15]; `git add .` commits everything [S19]; Aider is auto-approved
  [S16]. These are prototype choices, not a security model.

### 3.2 Claim vs established

| Claim (README) | What the fetched source establishes |
|---|---|
| "Advanced Multi-Agent Management" [S14] | N agents on one task; no roles, dependencies or coordination [S15]. **claim, narrower in code.** |
| "Handles … inter-agent communication" [S14] | The manager sends instructions to each Aider; no agent-to-agent channel [S15]. **claim.** |
| "Workspace Isolation: Strict isolation" [S14] | Temp directory + full clone + branch, not a worktree; no OS sandbox [S15]. **claim.** |
| "Git Integration: Automatic repository cloning and branch management" [S14] | Verified: clone, branch, commit, push, PR [S15, S19]. |
| "Intelligent Session Management" [S14] | A process wrapper with readiness/output heuristics; no durable recovery beyond restarting Aider [S16]. **claim.** |
| "MIT License" [S14] | The LICENSE link is 404; the repository contents have no LICENSE file; the GitHub API `license` is `null` [S22, S25, S23]. **unverified; no SPDX id.** |

### 3.3 Licence, activity, maturity

- **Licence:** no LICENSE file in the fetched tree; `raw.../LICENSE` 404; GitHub API `license: null` [S22, S23, S25].
  The README's "MIT License" link is broken [S14]. Without the licence text there is **no verified SPDX id and no
  verified grant**. Under default copyright, the code should be treated as all rights reserved until the owner
  clarifies. **V-src.**
- **Activity:** created 2024-11-27; `pushed_at` 2025-12-09; the latest commit on `main` is 2025-02-12 (a series of
  reverts) [S23, S24]. The default branch has been unchanged for about 22 months as of 2026-12-07. 345 commits, 97
  stars, 15 forks, **11 open issues and 9 open pull requests** (the API's `open_issues_count` of 20 counts both), no
  releases [S14, S23].
- **Maturity:** early prototype. There are ten test files [S26], but no CI evidence, no release and no recent main
  activity. A demo transcript in `current-state.txt` names roles such as "Audio Waveform Developer", "Integration
  Tester" and "Quality Assurance Lead"; those are text in a demo file, not an implemented role system [S21].
- **Authenticity:** a personal repository by `aj47` (GitHub user) [S23]. No fetched evidence links it to 100X Lab,
  Parallel or 100xprompt.

### 3.4 Bearing on the assignment

This is a useful negative example. It has the vocabulary of multi-agent orchestration (manager, agents, PR) but not
the mechanisms NEXUS needs: no dependency scheduling, no evidence gate, no review, no durable mission, no worktree
isolation, no isolation. Its most important lesson is **what not to adopt** (§5.4).

## 4. 100xprompt / 100X Code (`https://100xprompt.com/code` and docs)

### 4.1 What it genuinely offers (documented)

The product is a commercial terminal coding agent ("100X Code", also "100xcode"), free for 1M tokens a day with an
account, with a one-command installer, a terminal UI, a web app, IDE integration over ACP, a TypeScript/Python/Rust
SDK, and a headless `run` command [S27, S29, S35, S37]. The docs describe:

- **One primary agent + subagents.** A primary agent drives the session and delegates self-contained work to
  subagents, each with its own isolated context; only the result comes back [S30]. Built-ins are **Build, Plan,
  General, Explore, Research and Verifier**; only Build/Plan are primary, and Plan cannot edit source [S30].
- **Custom agents with their own model and tool permissions.** An agent is a Markdown file with `description`, `mode`,
  `model`, `permission` (allow/ask/deny for edit/bash/read/etc.), `steps` and `hidden`; the docs say the narrow tool
  set is a guardrail ("an agent with edits and shell denied simply can't change your code") [S30].
- **Optional isolated worktree for a subagent.** A subagent can run in an isolated git worktree so its edits stay
  separate until brought in; a clean isolated workspace is cleaned up automatically [S30].
- **Background tasks.** Commands, conversations and subagents can run in the background; there is a four-state
  lifecycle (running/completed/failed/aborted), a `/tasks` view, Ctrl+B, notifications and captured output [S36].
- **Checkpoints and undo.** `/undo`, `/redo` and `/rewind` restore the conversation step and the files changed by the
  agent; "Files changed by shell commands are not restored, so keep git alongside it" [S33].
- **Permission modes.** Default, Accept edits, Plan (read-only), Auto, Bypass (explicit opt-in), with allow/ask/deny
  rules and path/command patterns; "A mode can upgrade an ask to an allow … never relax a deny" [S34]. The docs also
  say plainly: "Config rules and modes govern what 100xprompt does on your behalf - they are not a security sandbox"
  [S34].
- **Swarm messages.** The CLI reference has a "Run a swarm" section: `swarm spawn <prompt>`, `swarm list`, `swarm
  send <target> <message>`, peers addressed by name or pid, `*` broadcast, optional per-peer `--model`/`--agent`/
  `--dir` [S35]. It "spawns teammate agents into split terminal panes and lets them exchange messages"; **it "runs on
  macOS and Linux"**, using iTerm2/tmux, or a headless teammate otherwise [S35]. There is no Windows support stated.
- **Memory.** Built-in Chitta: one store per user across every project; recall and keeping on every top-level prompt;
  secret redaction; when signed in, text is sent to 100xprompt's service for embeddings [S38]. Memory is on by
  default and can be disabled [S38].
- **Licensing.** An active licence is required to do work; the licence is checked at start and every 15 minutes
  against `proxy.100xprompt.com`, lasts 14 days, renews automatically, and can be revoked per account, team or
  machine; offline licence files exist [S32]. Without a licence, work stops but sessions can be read/exported/deleted
  [S32].
- **Headless limits.** `run` supports `--max-turns`, `--max-budget-usd`, JSON/stream-JSON output, `--permission-mode`,
  `--json-schema`, `--fork`, `--session` and `--attach` [S35, S37].

The assignment named `https://docs.100xprompt.com/automation/swarm.html`; that URL returns **404** [S28]. The swarm
feature is documented at the CLI-reference section "Run a swarm" [S35]. This is a documentation URL mismatch, not
evidence that no swarm feature exists.

### 4.2 Claim vs established

| Claim (site) | What the fetched source establishes |
|---|---|
| "100X Code … changes your code … free for 1M tokens a day, forever" [S27] | A site claim; the docs also require an active licence account, with approval for new accounts [S32]. **claim; terms may change.** |
| "Subagents … take parts of a job, in parallel" [S27, S30] | Documented feature: subagents with own context, optional isolated worktree [S30]. **V-docs.** |
| "Swarm … coordinate several processes … exchange messages" [S35] | Documented CLI commands, **macOS/Linux only**, no Windows support stated [S35]. **V-docs.** |
| "Checkpoint saved. `/undo` to roll back" [S27, S33] | Documented checkpoints for agent-made files; **shell-made changes are not restored** [S33]. **V-docs, with the stated limit.** |
| "The Brain picks each step's model" [S27] | A marketing illustration; the docs describe Auto/Pro/Flash and per-agent models, but the router's behaviour was not run [S27, S30, S35]. **claim / V-docs for per-agent model selection.** |
| "Local, no cloud lock-in" (Parallel, not 100xprompt) | n/a. 100xprompt's licence check is a hosted dependency unless an offline licence is obtained [S32]. |
| Source available at `github.com/nipurn123/100xprompt` [S39] | GitHub API returns 404 [S40]; no public source fetched. **unverified.** |

### 4.3 Architecture, licence, maturity

- **Architecture (documented):** one primary agent with a local engine/server and session store; subagents run in
  their own context (optionally in a worktree); background tasks and a scheduler; swarm peers are separate processes
  in terminal panes exchanging messages; memory is a local SQLite store (Chitta) with optional service embeddings
  [S29–S38]. There is **no supervisor**, no durable task/goal tree, no evidence gate and no owner-authority
  separation from the agent [S30–S38]. The "independent AI review" in the cookbook is a prompt/agent, not a
  supervisor-verified criterion [S31].
- **Licence:** npm declares `"license": "SEE LICENSE IN LICENSE"`, not an SPDX id, and the repository is not public
  [S39, S40]. The docs describe a commercial licence service [S32]. **Proprietary; no SPDX id fetched.**
- **Maturity:** by the fetched signals, the most mature candidate: npm `0.1.192`, 15,127 downloads in the last
  month (2026-11-06 to 2026-12-05), extensive docs, multiple SDKs [S39, S42, S29–S38]. It is still pre-1.0 and
  closed-source.
- **Authenticity:** "© 2026 100X Prompt Pvt. Ltd." [S27]; npm maintainer `100xprompt` [S39]. No fetched evidence
  connects it to 100X Lab, Parallel or `aj47`.

### 4.4 Bearing on the assignment

100xprompt is the strongest source of **ideas** (subagent roles with tool permissions, verifier role, checkpoints,
background-task UX), but **not** of code or dependencies: it is proprietary, source-unavailable, and depends on a
hosted licence check unless an offline licence is negotiated. Its swarm is session-scoped and Windows-unsupported,
so it is not a model for NEXUS's Windows supervisor.

## 5. NEXUS today: the actual baseline

The comparison uses the implementation, not the product plan. The most relevant facts:

- **One principal, many workers, one writer.** The principal (Claude Code, interactive or headless) has integration
  authority; workers are Kilo runs in separate worktrees; the supervisor is the single writer of the registry
  (`docs/ARCHITECTURE.md`; D35). Nested agent coordinators are explicitly **rejected** in the roadmap
  (`docs/plan/NEXUS_ROADMAP.md`, "Rejected: agent-driven nested coordinators (D17)").
- **Worktrees and scheduling.** Dispatch creates `git worktree add [-b branch] <wt> <base>` outside the managed
  repository; worktrees are never deleted; only `READY`/`CONTINUE` dispatch; only `MERGED` satisfies a dependency
  (`docs/ARCHITECTURE.md`). `max_workers` defaults to 3 and is owner-settable to 1–16
  (`docs/ARCHITECTURE.md`; D62).
- **Task contract.** A task carries `id`, `kind`, `priority`, `worktree`, `branch`, `base`, `prompt_file`,
  `depends_on`, `state`, optional `write_scope`, `model`, `harness`, `cdp_port` and `execution`
  (`src/command_center/make_task.py`, `src/command_center/orch.py`).
- **Goals.** SQLite schema v4 adds a project → mission → worker → task goal tree, criteria, dependencies and
  continuations. Completion is decided only by the evidence gate, never by a claim; a goal blocks after repeated
  continuations without progress; limits are measured from store events (D53). Goal state is durable and is added to
  every principal activation (`goal_brief`, D87); guarded continuation is enabled for dcc-auto with 20 continuations,
  900 s cooldown and a three-without-progress block (D88).
- **Evidence gate.** `task_merged` requires registry `MERGED` **and** `git merge-base --is-ancestor` in the
  integration checkout; `verify_command` runs an owner-allow-listed argv in an owned Job Object (at Low in a fresh
  clone under `restricted-workers`), is bounded by timeout/output caps, and goes stale when the base head moves;
  `artifact` hashes an allow-listed path; `owner_review` is satisfied only by the owner (`src/command_center/orch.py`
  `evaluate_goals`/`runverify`, D53, D81). This is the strongest capability in the comparison.
- **Review.** The principal records a review decision, a `NEEDS_FIX` sends a continuation to the same worker session,
  and the diff/spec/test-receipt endpoints exist (D41; `docs/ARCHITECTURE.md`). There is **no independent reviewer
  role** and no second model in the review path today.
- **Visual inspection.** Native-window capture is scoped to the PID tree of instances the project's native lane
  launched; annotations, structured feedback to the principal, before/after and an owner review are implemented (D58;
  `src/command_center/commands.py`). It claims pixels only, never element identity.
- **Checkpoints.** `src/command_center/checkpoints.py` implements the **anchor** design: supervisor-owned metadata
  binding a session to a git commit/tree, an event high-water mark and a transcript locator; snapshots are off by
  default (D90). But `store.py` has schema v4 (no v5 DDL) and `commands.py` has no checkpoint kinds, so the module is
  **not wired into the command/store surface** in this revision. Checkpoints are therefore **partial**.
- **Recovery.** Exact session resume (`-s`/`--resume`), fast-fail retry/backoff, command recovery (`executing` →
  `failed` at start), crash-injection tests, owned Job Object cancellation and ACP cancellation design exist
  (`docs/ARCHITECTURE.md`; D34, D48, D86).
- **Owner interaction.** The owner command inbox (pause/resume/drain/stop/emergency stop, task state/priority/cancel,
  owner messages/missions, plan approval, model/capacity/execution changes, goals, visual commands) with issuer
  provenance and owner-only kinds; plan holds make the principal unable to release held work (D66); remote tiers
  distinguish emergency/standard/restricted (D49, D52).
- **Security.** Privacy guard; Mode 0 cooperative by default; Mode 1 building blocks (Low integrity, owned Jobs,
  labelled state, safe integration, capability broker) and `mode1-preview`; Option B keeps the principal at Medium,
  so N1 remains open; Job Objects are lifecycle/cleanup, not containment (D72–D83). This is stronger than any of the
  four candidates, but it is **partial**, not production-ready.
- **UX.** A native Tauri desktop with Mission Control, Principal, Team, Activity, Plan, Runs & review, Visual
  feedback, Quality, Projects, Connections, Team Builder and Settings; A16 is PART (visual acceptance open)
  (`docs/CURRENT_STATE.md`, `docs/acceptance/ACCEPTANCE_MATRIX.md`).

## 6. Comparison matrix

Legend: **Implemented** = in code with tests/evidence; **Partial** = one layer exists, the rest is open/not wired;
**Absent** = no mechanism; **Claim** = marketing/docs statement without an implementation fetched; **n/a** = the
product does not address it. NEXUS cells cite repository paths/decisions; competitor cells cite §1–§4 sources.

| Capability | NEXUS (actual) | 100X Lab / Protocol | Parallel | 100x-orchestrator | 100xprompt |
|---|---|---|---|---|---|
| Multi-agent coordination / swarms | **Implemented (different shape):** one principal + N workers; no agent-to-agent; single supervisor writer; nested coordinators rejected (ARCHITECTURE; ROADMAP D17) | **Claim:** "agent swarms"/"agentic factory"; no implementation fetched [S1, S2] | **Claim:** "orchestrate agent swarms"/parallel branches; no source [S5] | **Partial/prototype:** N agents on the same task; a manager loop; no coordination [S15] | **Implemented (documented):** primary + subagents; `swarm` peers/messages; macOS/Linux only [S30, S35] |
| Task decomposition | **Partial:** principal/manual `orch new`/`add`; goals link tasks; supervisor does not plan (make_task.py; D53) | **Claim:** community votes on ideas; not engineering decomposition [S2] | **Claim:** plan → issues; no task graph fetched [S5] | **Absent:** one user task, N agents [S15] | **Implemented (documented):** primary agent delegates slices to subagents; no durable graph [S30, S31] |
| Git worktree isolation | **Implemented:** `git worktree add` outside the repo; never deleted; links (ARCHITECTURE) | n/a | **Claim:** isolated branches [S5] | **Absent:** temp dir + full clone + branch [S15] | **Implemented (documented):** optional isolated worktree per subagent [S30] |
| Parallel execution | **Implemented:** default 3, cap 1–16, global cap, lanes (ARCHITECTURE; D62) | **Claim:** swarms [S1] | **Claim:** 50 parallel terminals [S5] | **Partial:** threads/processes, N agents [S15] | **Implemented (documented):** subagents/background tasks [S30, S36] |
| Dependency coordination | **Implemented:** `depends_on`; only MERGED satisfies; goals `depends_on` complete (ARCHITECTURE; D53) | n/a | **Claim:** "dependent features"/chain prompts; no DAG [S5] | **Absent** [S15] | **Partial (documented):** prompt chaining; no task DAG [S31] |
| Agent communication | **Absent** direct; owner↔principal; principal→worker via continuation; worker→supervisor done file (ARCHITECTURE) | n/a | **Claim:** chain prompts [S5] | **Partial:** manager→Aider instructions; no peer channel [S15] | **Implemented (documented):** subagent reports; `swarm send`/broadcast [S30, S35] |
| Independent contexts | **Implemented:** per-worker session/worktree/env; principal separate (ARCHITECTURE) | n/a | **Claim:** per-terminal sessions [S5] | **Partial:** per-agent process/workspace [S15, S16] | **Implemented (documented):** subagents own context [S30] |
| Persistent missions | **Implemented:** Goals v4, criteria, continuation, limits, durability (D53, D87, D88) | **Claim:** weekly build queue; not a mission engine [S2] | **Absent/unverified** [S5] | **Absent:** SQLite agent state only [S15, S21] | **Partial (documented):** sessions/schedules/memory; no goal tree or completion gate [S31, S36, S38] |
| Automated review | **Partial:** principal review, NEEDS_FIX, review.recorded; no independent reviewer role (D41) | **Claim:** agents evaluate ideas [S2] | **Claim:** "review & merge", independent AI plan review [S5] | **Absent:** PR creation only [S19] | **Implemented (documented):** Verifier subagent; review recipes; not a supervisor gate [S30, S31] |
| Verification | **Implemented:** evidence gate, ancestry, allow-listed verify command in Job Object/Low, artifacts, stale-on-move (D53, D81) | **Claim** [S2] | **Claim:** tests/diff stats [S5] | **Absent** [S15, S19] | **Partial (documented):** runs tests/LSP; no evidence gate [S31, S33] |
| Visual inspection | **Implemented:** native capture/annotation/feedback/review, PID-tree scoped (D58) | **Absent** | **Unverified** | **Absent** | **Absent/unverified:** browser control, not visual review [S27, S30] |
| Checkpoints | **Partial:** anchor module + tests; not wired into store/commands (checkpoints.py; D90) | **Absent** | **Unverified** ("history") [S5] | **Absent** | **Implemented (documented):** `/undo`/`/redo`/`/rewind` per turn; shell changes not restored [S33] |
| Recovery | **Implemented:** resume, retries, command recovery, crash injection, owned cancellation (ARCHITECTURE; D34, D86) | n/a | **Unverified** | **Partial:** restart Aider if dead; temp workspaces [S16] | **Implemented (documented):** resume/fork, background tasks; licence check [S35, S37] |
| Owner interaction | **Implemented:** command inbox, provenance, owner-only kinds, plan holds, goal review, remote tiers (commands.py; D49, D52, D66) | **Different:** token voting, not engineering [S2] | **Claim:** watch/step in [S5] | **Partial:** web dashboard [S14] | **Implemented (documented):** permission prompts, plan mode, diff review; no owner authority separation [S30, S31, S34] |
| UX | **Partial:** native desktop, Signal 2, A16 PART (CURRENT_STATE; ACCEPTANCE_MATRIX) | Marketing site | **Claim:** status board, summaries [S5] | Flask dashboard [S14] | **Implemented (documented):** TUI/web/IDE/SDK; mature docs [S27, S29, S35] |
| Operational security | **Partial/strong:** privacy guard, Low profiles, Jobs, broker, labels, safe integration; N1 open (D72–D83) | **n/a** (crypto protocol) | **Unverified** | **Weak prototype:** token in URL, `shell=True`, `--yes`, `git add .` [S15, S16, S19] | **Partial (documented):** allow/ask/deny, Plan, "not a sandbox"; hosted licence; memory embeddings [S34, S32, S38] |

### 6.1 What NEXUS leads

1. **Supervisor-owned evidence and completion.** None of the four has a supervisor that decides completion from
   ancestry, an allow-listed verification command and artifact hashes, with staleness when the base moves (D53, D81).
2. **Durable goals with continuation limits.** 100xprompt has sessions and schedules, not a goal tree with criteria,
   progress detection and blocked states (D53, D87, D88).
3. **Owner authority and provenance.** Owner-only command kinds, issuer provenance and plan holds (D49, D52, D66) are
   stronger than the permission prompts of a coding CLI.
4. **Operational security.** Low integrity, owned Job Objects, state labels, safe integration and a capability broker
   are beyond any candidate; they are partial, but the direction is unique (D72–D83).
5. **Native visual feedback.** PID-tree-scoped capture and structured owner feedback (D58) has no counterpart in the
   four candidates.

### 6.2 Where a candidate is genuinely ahead

1. **Role-shaped subagents with per-agent tool permissions** (100xprompt) — a concrete, narrow-tool reviewer/verifier
   pattern; NEXUS has only principal/worker and a harness allow-list (S30).
2. **Session checkpoints/undo** (100xprompt) — a per-turn safety net; NEXUS has session resume and an unwired anchor
   module (S33; D90).
3. **Swarm peer messages** (100xprompt) — `send`/broadcast among peers; NEXUS has no direct channel, by design (S35;
   ROADMAP D17).
4. **Background-task UX and attention states** (100xprompt, Parallel) — per-task status, summaries, notifications;
   NEXUS has events and Activity but no per-session summary/attention model (S36; S5).
5. **Plan → issues** (Parallel) — a one-click bridge from a plan to trackable work; NEXUS has Plan mode and plan
   holds but no issue import (S5; D66).

## 7. Proposals (no implementation in this task)

The proposals obey the existing architecture: **no second orchestration engine**, the supervisor remains the single
writer, the principal remains the only integration authority, and agents never drive the orchestrator (ROADMAP D17;
D35).

### 7.1 Specialized roles as optional responsibilities

**Principle.** A role is an **optional responsibility attribute** on a task, selected by the principal from the risk
and benefit of the work. It is never mandatory, never inferred silently, and never carries a hidden model change.
The default (no role) is exactly today's worker.

**Role catalogue.**

| Responsibility | What it does | Inputs | Evidence/output | Tool posture | When it pays |
|---|---|---|---|---|---|
| **Researcher** | Investigates an unknown API, failure or code path | Question, citations required | Findings note with URLs/line refs | Read-only | Difficult bug, unknown dependency |
| **Architect** | Produces a design, risks and acceptance plan | Goal, constraints | Plan + risks + test/acceptance list | Read-only; plan notes only | Critical architecture |
| **Implementation** | Current worker; edits within `write_scope` | Task prompt | Committed branch + tests | Edit/bash per harness | Default |
| **Test** | Adds/runs tests and reports receipts | Implementation branch | Test commands and results | Edit tests only if scoped; bash | Any non-trivial change |
| **Reviewer** | Reads the diff and reports defects against the spec | Diff, spec, tests | Findings by severity; verdict | Read-only | Every substantial change |
| **Security reviewer** | Checks threat model, scope, secrets, network, profile | Diff, threat model, findings register | Findings + required fixes | Read-only | Auth, storage, migration, network, Low |
| **Visual inspector** | Captures the running app and annotates pixels | Native instance, task | D58 captures + annotations | Native lane + capture commands | UI changes |
| **UX reviewer** | Judges flow, states, contrast, clipping against acceptance | Screenshots, acceptance matrix | UX findings/verdict | Read-only | UI changes |
| **Judge** | Compares independent investigations or alternatives on evidence | Evidence bundles | Ranked recommendation with reasons | Read-only; no task creation | Alternatives, difficult bug |
| **Integration** | Merges only with evidence | Branch, ancestry, verify result | MERGED/refused with reason | Principal/supervisor only | Every merge; **never delegated** |

**How it extends Team Builder (D62).** Team Builder today changes a role's model (`principal`/`worker`) and capacity,
with authorized routes and no effort change. A responsibility preset is a **named set of existing owner commands**
(`set_model`, `set_execution`, `set_capacity`) plus a prompt fragment. It is applied only by an explicit owner
command; selecting a responsibility never edits the model. If an owner wants a different model for a responsibility,
that is a separate, visible `set_model`/`set_execution` with its usual validation and "applies from now on" semantics.
A responsibility is **not** a new model-provider route.

**How it extends the task contract.** Add optional fields (proposal, not code here):

- `responsibility` — one of the catalogue; absent = `implementation` (current behaviour).
- `read_only` — true for researcher/architect/reviewer/security/visual/UX/judge; enforced by an empty write scope
  plus the harness's plan/read-only mode, and checked after the run (the existing `scope_violations` mechanism).
- `review_of` — the task whose diff is reviewed; used for routing and evidence, not for merge authority.
- `evidence_required` — e.g. `["diff_review", "verify_command", "visual_capture"]`; the supervisor records whether
  the artifact exists; it does not trust the role's claim.

The current task record already has `write_scope`, `depends_on`, `model`, `harness` and `execution`
(`make_task.py`); these fields extend that record without a new scheduler.

**How it extends execution profiles (D46).** `profiles.LEVELS` already reserves a **role** level. A responsibility
maps to that reserved level (or to `agent` when a specific agent file is used), with an explicit value and origin.
Rules remain: exact tokens only, an unsupported value refuses (never translates), the resolved value is frozen at
dispatch and recorded, and an unset value passes nothing. A responsibility **never** implies a model or effort; it
only names a job.

**Safeguards.**

- Separation of duties: the author of a change is never its only reviewer; a security reviewer is not the
  implementer; the judge cannot create tasks or merge.
- The reviewer/security/visual/judge roles are read-only; their verdicts are `provider_reported` until a supervisor
  check (diff exists, verify command passed, capture hash exists) or the owner accepts.
- Integration is the principal/supervisor path only; no worker gets merge authority.
- Roles are selected by risk/benefit, not by a mandatory pipeline; a one-line fix does not need ten agents.
- Cost is bounded by the existing `max_workers`, goal limits and a per-goal role budget; no agent may spawn another
  agent or widen its scope.

**Recommended first roles.** Reviewer, test/verifier, security reviewer (for security-sensitive work) and researcher
(for difficult bugs). Architect, alternative-implementation judge, visual inspector and UX reviewer follow once the
first four are measured; integration is never delegated.

### 7.2 Workflow templates over existing Goals and tasks

A template is a **documented shape plus data**, materialized by the principal into `goal_create` and `orch new`/`add`.
It is not a second executor, DSL or scheduler. Each template names its criteria, dependencies, owner gates and
stop conditions.

| Template | Shape (existing primitives) | Criteria / gate | Practical value |
|---|---|---|---|
| **Standard** | Task → test → reviewer → principal merge | `task_merged` + `verify_command` (+ `owner_review` if needed) | Baseline; already works |
| **Parallel feature** | N implementation tasks with disjoint `write_scope`; an integration task `depends_on` all | All tasks MERGED; ancestry; verify | Throughput; already works with 3 workers |
| **Critical architecture** | Researcher/architect (read-only) → plan hold (D66) → owner `approve plan:` → implementation tasks → reviewer → verify | Owner plan approval; `task_merged`; verify; optional owner review | **High:** prevents expensive wrong builds |
| **Security-sensitive** | Threat-model/security-review task → implementation in `restricted-workers` → security reviewer → verify + scope check → owner accept | `verify_command`, no unaccepted scope violation, owner review | **High:** uses the existing D72–D83 controls |
| **Visual** | Implementation → native launch → `visual_capture` → `visual_feedback` → `visual_review` | Capture hash exists; owner visual review | **High for UI only**; not for logic |
| **Difficult bug, independent investigations** | N read-only researcher tasks, each with a distinct hypothesis and evidence; a judge task compares | Findings artifacts exist; judge recommendation; then one implementation + verify | **High:** avoids anchoring on one theory; bounded by N |
| **Alternative implementations compared on evidence** | N implementation tasks in separate worktrees, same acceptance criteria; test/benchmark task; judge/owner selects; one merge, others parked/cancelled | Each branch tested; evidence comparison; only the chosen branch merges | **High for risky design**, high cost; only when the decision is genuinely uncertain |
| **Overnight Goals** | One goal with criteria, limits and continuation; tasks dispatched as they become ready; owner reviews in the morning | D53 evidence gate; continuation limits; blocked on no progress | **High:** uses D53/D87/D88; no new engine |
| **Operational qualification** | A bounded run (stub or real provider) against the acceptance matrix; evidence recorded; no product change | Acceptance rows; evidence link | Internal process; **medium** |

**Which show practical value.** Standard and parallel feature are already covered by the current lifecycle; the new
value is in **critical architecture, security-sensitive, difficult bug, alternative implementations and overnight
Goals**. Visual is valuable only where there is a UI and the native lane exists. Operational qualification is a
process template, not a product feature.

**Why no second engine.** Each template is a composition of `goal_create` criteria (`task_merged`, `verify_command`,
`artifact`, `owner_review`), `depends_on`, `write_scope`, plan holds and the existing continuation guards. The
supervisor already evaluates those; adding a template interpreter would duplicate it and create a second source of
truth.

### 7.3 Agent-to-agent messaging: a supervisor-managed, durable, bounded channel

**Why.** 100xprompt's swarm lets peers ask each other questions; NEXUS has none, because agents must not drive the
orchestrator (D17). A **mailbox** can give the useful part (a reviewer asking the implementer a question; one
investigator challenging another) without a peer coordinator.

**Delivery constraint (important).** A NEXUS worker is a one-shot `kilo run`; it cannot receive an in-band message
mid-turn today. A durable mailbox therefore delivers at **task boundaries**: the next dispatch/continuation prompt,
or a follow-up run. With the ACP adapter (D48) it could later be delivered in-band, but that is not assumed here.
This makes the channel a **coordination aid**, not a chat room.

**Shape (proposal).**

- A store table `agent_messages` (or an event-backed inbox) with: `message_id`, `goal_id`, `from_task`, `to_task`,
  `kind` (question/answer/evidence/finding), `trust` (`untrusted`), `body` (content, restricted visibility),
  `size`, `created_utc`, `expires_utc`, `reply_to`, `delivered_utc`, `correlation_id`.
- The supervisor is the only writer/deliverer, in its tick, under `state.lock` (D35). There are no sockets and no
  direct agent-to-agent process connections.
- A message becomes a `message.delivery`/`message.final`-style event with content-free metadata; the body stays in
  the restricted content store. The existing contract rule "nothing in an event is an instruction" applies.
- Delivery is idempotent and replay-safe (a message id is delivered at most once).

**Hard rules.**

1. **Untrusted input.** A message is data, not an instruction. It cannot change task state, write scope,
   dependencies, model, effort, provider, capacity, approval or billing. Only the owner's commands and the
   supervisor's evidence can do that.
2. **No widening.** A message that asks for a broader scope, another provider or a new task is recorded and ignored
   as an instruction; the recipient may only report it to the principal, who must use the normal command path.
3. **Bounded.** Max participants per goal; max messages per task (e.g. 8) and per goal (e.g. 100); max bytes per
   message (e.g. 4 KB); max one reply per request; TTL (e.g. 1 hour); a cooldown; no auto-reply and no continuation
   triggered by a message. No broadcast in the first version.
4. **No spawning.** A message cannot create a task, agent, goal or process. The recipient set is fixed by the
   template/goal; there is no agent-chosen fan-out.
5. **Separation from authority.** Messages cannot carry owner approvals, credentials or secrets; the owner command
   inbox remains the only authority channel. The principal may read a message but must not treat it as an approval.
6. **Audit and privacy.** Every message and delivery is audited with ids, counts and sizes; the body is not copied
   into logs or events; the privacy guard applies to any file the message references.

**Limits against unbounded conversations and spawning.** Per-goal message/token budgets; per-task reply depth 1; no
message-triggered continuation; no message-triggered dispatch; a kill switch per project; the existing goal limits
(`max_continuations`, `max_worker_runs`, `max_wall_hours`) apply unchanged. The channel is **off by default** and
enabled per goal/template by the owner or the principal under an explicit policy.

**Cost/security.** Medium implementation, low inference cost (messages are small), high prompt-injection risk. It is
therefore a later priority than roles and templates, and it should not be built before the security track closes the
current N1/open boundaries.

## 8. Reuse vs inspiration, and what not to adopt

**No code is reused in this task, and none is authorised by the fetched evidence.** None of the four candidates
provides a verified SPDX licence: 100X Lab has no source/licence; Parallel has no public repository/licence;
100x-orchestrator has no LICENSE file (the README's MIT link is broken); 100xprompt is proprietary
("SEE LICENSE IN LICENSE", repository 404). A README sentence is not a licence grant. If the principal ever wants to
reuse code, the licence must be resolved in writing first.

| Candidate | Verified component / artefact | Licence status | Reuse verdict | Inspiration (pattern only) | Do **not** adopt |
|---|---|---|---|---|---|
| **100X Lab** | None (no source, no package) | No licence; © 2026 100X [S1] | **None** | None for engineering | Token/stablecoin protocol, vote-weighted build queue, static "agent" metrics, `#` open-source links |
| **Parallel** | Binary v0.1.10 listing [S8]; no public source | No licence; no public repo [S43–S45] | **None** | Attention states, per-session summaries, plan → issues, diff/test stats [S5] | Unverified binary, broken release links, paid-only, no evidence gate |
| **100x-orchestrator** | Python/Flask/Aider source [S14–S20] | No LICENSE file; GitHub API `license: null` [S22, S23, S25] | **None** until the owner resolves the licence | None that NEXUS lacks | Token in the remote URL, `shell=True`, `--yes` Aider, `git add .`, N identical racers, PR without verification |
| **100xprompt** | Documented CLI/subagents/swarm/checkpoints [S29–S38]; npm 0.1.192 [S39] | Proprietary; `SEE LICENSE IN LICENSE`; repo 404 [S39, S40]; hosted licence check [S32] | **None** | Role files with per-agent tool permissions, Verifier role, checkpoints/undo, background-task UX, explicit subagent briefs [S30, S33, S36] | Licence-server dependency/revocation, memory embeddings upload, Bypass mode, macOS/Linux-only swarm, session-scoped "missions", silent per-agent model routing |

**What NOT to adopt, in one list.**

- An agent-driven nested coordinator or a swarm that can create tasks/agents (violates D17/D35).
- Silent model or provider substitution for a role (violates D46/D62/REC §2).
- A hosted licence/telemetry dependency for a local-first product (violates HOST/POL1 and the local-first position).
- Prompt-level "permissions" presented as a security boundary; 100xprompt itself says they are not a sandbox [S34].
- Copying code or text from a repository with no licence; treating a README "MIT" line as a grant [S14, S22].
- Auto-approving an agent that can commit/push (`--yes`, `git add .`, token in URL) [S16, S19].
- "N identical agents race the same task" as a substitute for task decomposition or evidence (100x-orchestrator).
- A second orchestration engine or template interpreter; templates must map to Goals/tasks.
- Token/stablecoin governance, vanity metrics and `#` "open source" links (100X Lab).

## 9. Classification of every idea (implementation, cost, security, licence, priority)

Priority is relative to the existing roadmap (`docs/plan/NEXUS_ROADMAP.md`): **P0** = the active security track
(D72–D83), **P1** = F2/W5/G1–G4 follow-through and the checkpoint wiring, **P2** = high-value workflow work,
**P3** = later/optional. Complexity and cost are estimates, labelled as such.

| # | Idea (source) | Classification | Complexity | Inference/resource cost | Security / licence | Priority |
|---|---|---|---|---|---|---|
| 1 | Primary agent + subagents with own context (100xprompt) [S30] | **implemented differently** (NEXUS principal + workers) | — | — | — | — |
| 2 | Six built-in roles incl. Explore/Research/Verifier (100xprompt) [S30] | **partial → improvement** (NEXUS has principal/worker + verify_command) | Low | Low | None | **P1** |
| 3 | Per-agent tool permissions / read-only reviewer (100xprompt) [S30] | **missing and valuable** | Low–Medium | Low | Positive (narrow tools) | **P1** |
| 4 | Per-subagent isolated worktree (100xprompt) [S30] | **already implemented** (workers) | — | — | — | — |
| 5 | Background tasks + completion notifications (100xprompt) [S36] | **implemented differently** (detached runners/events); UI gap | Medium | Low | None | P2 (UX) |
| 6 | Checkpoints `/undo`/`/redo`/`/rewind` (100xprompt) [S33] | **partial** (D90 anchor module; not wired) | Medium | Low | Retention/privacy; provider transcript limits | **P1** (finish WS5) |
| 7 | Swarm peer messages (100xprompt) [S35] | **missing and valuable** (bounded mailbox) | Medium | Low | High (injection); no licence reuse | P3 |
| 8 | Terminal-pane swarm / broadcast (100xprompt) [S35] | **unsupported on Windows / not applicable** | — | — | — | Defer |
| 9 | Plan → issues → independent AI review (Parallel) [S5] | **partial → improvement** (Plan mode/D66; no issue import) | Low | Low | None | P2 |
| 10 | Per-session auto-summaries + attention states (Parallel) [S5] | **partial → improvement** (events/Activity; no summary model) | Medium | Low–Medium | None | P2 |
| 11 | Prompt chaining / dependent features (Parallel) [S5] | **implemented differently** (`depends_on`/continuation) | — | — | — | — |
| 12 | Per-session diff/test stats and merge board (Parallel) [S5] | **partial → improvement** (D41 diff/test receipts) | Medium | Low | None | P2 |
| 13 | "Agent swarms"/"agentic factory" (100X Lab) [S1, S2] | **unsupported claim / insufficient evidence** | — | — | — | Do not adopt |
| 14 | "Open source" projects (100X Lab) [S1] | **unsupported claim** | — | — | — | Do not adopt |
| 15 | N agents per task (100x-orchestrator) [S15] | **implemented differently** (one worker/task; alternatives template is the bounded version) | Medium for alternatives | High (N× inference) | Concurrent writes; needs scopes | P2 only as the alternatives template |
| 16 | Manager LLM loop (100x-orchestrator) [S15, S17] | **implemented differently** (principal CONTINUE) | — | — | — | — |
| 17 | Automatic PR creation (100x-orchestrator) [S19] | **implemented differently** (principal merge/safe integration); optional | Low | Low | Token handling risk | Defer |
| 18 | Flask/SQLite dashboard (100x-orchestrator) [S14] | **implemented differently** (Tauri/store) | — | — | — | — |
| 19 | Static role transcript (100x-orchestrator current-state) [S21] | **unsupported claim** (text, not code) | — | — | — | Do not adopt |
| 20 | Per-agent model selection (100xprompt) [S30] | **implemented differently** (Team Builder/task model); role-level model is new | Low | Low | Owner authorization required (D14/D62) | **P1** as an explicit owner command, never silent |
| 21 | Cross-session semantic memory (100xprompt) [S38] | **partial/implemented differently** (session resume, goals; no semantic store) | High | Medium | Privacy (embeddings, cross-project store) | P3 / research only |
| 22 | Hosted licence check + revocation (100xprompt) [S32] | **what NOT to adopt** | — | — | Hosted dependency; availability | Reject |
| 23 | ACP / headless JSON / budget caps (100xprompt) [S35, S37] | **partial** (NEXUS ACP design D48/D95; wall-clock, not USD budget) | Medium | Low | Provider billing | P1 (U1) / P2 (budget) |
| 24 | Permission modes (Default/Plan/Auto/Bypass) (100xprompt) [S34] | **implemented differently** (security profiles/owner gates); Bypass is unsafe for NEXUS | — | — | High if adopted as a boundary | Do not adopt Bypass |
| 25 | Browser/own-browser control, MCP/plugins (100xprompt) [S27, S30] | **missing but not prioritised** | High | Medium | High (tool surface/credentials) | P3 |
| 26 | Native visual capture/annotation/review (NEXUS) [D58] | **already implemented; competitors lack it** | — | — | — | Keep |
| 27 | Evidence gate / Goals (NEXUS) [D53, D81] | **already implemented; competitors lack it** | — | — | — | Keep/measure |
| 28 | Exact session resume + owned cancellation (NEXUS) [ARCHITECTURE; D34, D48] | **already implemented; competitors are weaker** | — | — | — | Keep |

## 10. Sources fetched

All URLs were fetched on **2026-12-07 (UTC)**. Status is the HTTP/result observed. `404` is evidence of a missing
artefact, not a licence conclusion by itself. GitHub API responses are JSON; raw files are text.

| ID | URL | Status | What it established |
|---|---|---|---|
| S1 | https://100xlab.ai/ | 200 | 100X Lab identity/marketing; "open-source" claim; PARALLEL featured; open-source cards `#`; © 2026 100X; Privacy/Terms `#` |
| S2 | https://100xlab.ai/project | 200 | 100X Protocol: CPT/USDC, votes, "agentic system", "agent swarms", "not a company", static metrics; DOCS/ALPHA links |
| S3 | https://100xlab.ai/docs | 404 | The linked docs surface does not exist |
| S4 | https://100xlab.ai/alpha | 404 | The linked alpha/leaderboard surface does not exist |
| S5 | https://tryparallel.xyz/ | 200 | Parallel landing page: terminal, summarise/chain/plan/orchestrate, review & merge, $20/mo, "local" claim; footer release link; canonical parallel.dev |
| S6 | https://tryparallel.xyz/ (HTML) | 200 | Download buttons href `#download`; JS-driven releases; footer `github.com/anthropics/parallel/releases`; © 2026 PARALLEL |
| S7 | https://tryparallel.xyz/app.js | 200 | Release loader; fallback repo `github.com/0xHarbs/parallel/releases`; `/api/releases` |
| S8 | https://tryparallel.xyz/api/releases | 200 | `v0.1.10`, published 2026-03-20, repo `0xHarbs/parallel`, assets incl. Windows `.exe` |
| S9 | https://tryparallel.xyz/releases | 404 | No releases page on the site |
| S10 | https://tryparallel.xyz/download | 404 | No download page on the site |
| S11 | https://tryparallel.xyz/pricing | 404 | Pricing is an anchor, not a page |
| S12 | https://github.com/anthropics/parallel/releases | 404 | The footer's release link is broken |
| S13 | https://parallel.dev/ | content returned (JS shell) | Canonical domain returns only "Parallel"; no docs/source fetched |
| S14 | https://github.com/aj47/100x-orchestrator | 200 | README: Aider/Flask/OpenRouter, claims, "MIT License" link, 345 commits, 97 stars, 15 forks, 11 issues and 9 PRs (the API count of 20 counts both), no releases |
| S15 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/orchestrator.py | 200 | N agents per task, temp dir + clone + branch, manager loop, no deps/review/verification, `shell=True` git |
| S16 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/agent_session.py | 200 | Aider `--yes`, process wrapper, output buffer, restart/cleanup |
| S17 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/prompts.py | 200 | Manager prompt and allowed Aider actions |
| S18 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/prompt_processor.py | 200 | JSON action processing; `/finish` → PR |
| S19 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/pull_request.py | 200 | `git add .`, token in remote URL, push, PR to `main`, optional reviewer request |
| S20 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/requirements.txt | 200 | Flask/LiteLLM/PyGithub/Aider dependency statement |
| S21 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/current-state.txt | 200 | Demo transcript with role names; not code |
| S22 | https://raw.githubusercontent.com/aj47/100x-orchestrator/main/LICENSE | 404 | No LICENSE file at the README's link |
| S23 | https://api.github.com/repos/aj47/100x-orchestrator | 200 | Created 2024-11-27, pushed 2025-12-09, license `null`, 97 stars, 15 forks, `open_issues_count` 20 (issues + PRs) |
| S24 | https://api.github.com/repos/aj47/100x-orchestrator/commits?per_page=3 | 200 | Latest `main` commits 2025-02-12 (reverts) |
| S25 | https://api.github.com/repos/aj47/100x-orchestrator/contents | 200 | Tree has no LICENSE file |
| S26 | https://api.github.com/repos/aj47/100x-orchestrator/contents/tests | 200 | Ten test files |
| S27 | https://100xprompt.com/code | 200 | 100X Code/100xcode, 100X Prompt Pvt. Ltd., free 1M tokens/day, subagents, checkpoints, swarm, IDE/ACP/CI/SDK |
| S28 | https://docs.100xprompt.com/automation/swarm.html | 404 | The assignment's swarm URL does not exist; swarm is documented in the CLI reference |
| S29 | https://docs.100xprompt.com/ | 200 | Documentation index; no "swarm" page |
| S30 | https://docs.100xprompt.com/capabilities/agents | 200 | Primary/subagents, built-ins incl. Verifier, own context, optional worktree, custom agent model/permissions |
| S31 | https://docs.100xprompt.com/automation/workflows | 200 | Cookbook: plan, verify, review, parallel research; prompts, not a task engine |
| S32 | https://docs.100xprompt.com/configuration/licensing | 200 | Active licence required; 14-day renewal; `proxy.100xprompt.com`; revocation; offline licence |
| S33 | https://docs.100xprompt.com/capabilities/code-editing | 200 | Diffs, verify, `/undo`/`/redo`/`/rewind`; shell-made changes not restored |
| S34 | https://docs.100xprompt.com/configuration/permissions | 200 | allow/ask/deny, modes, "not a security sandbox", Bypass warning |
| S35 | https://docs.100xprompt.com/getting-started/cli-reference | 200 | `swarm spawn/list/send`; macOS/Linux only; `run` flags incl. max-turns/budget; agents; SDK/server |
| S36 | https://docs.100xprompt.com/automation/background-tasks | 200 | Background commands/conversations/subagents; lifecycle; notifications |
| S37 | https://docs.100xprompt.com/interfaces/sdk | 200 | SDK, headless JSON/stream-JSON, event stream, remote bridge, licence errors |
| S38 | https://docs.100xprompt.com/capabilities/memory-and-context | 200 | Built-in Chitta memory, one store per user, embeddings to service when signed in, redaction |
| S39 | https://registry.npmjs.org/100xprompt-cli/latest | 200 | Version 0.1.192; `SEE LICENSE IN LICENSE`; repo `nipurn123/100xprompt`; Windows x64 optional dependency |
| S40 | https://api.github.com/repos/nipurn123/100xprompt | 404 | The npm repository is not public |
| S41 | https://docs.100xprompt.com/llms.txt | 404 | No llms.txt fetched |
| S42 | https://api.npmjs.org/downloads/point/last-month/100xprompt-cli | 200 | 15,127 downloads, 2026-11-06..2026-12-05 |
| S43 | https://api.github.com/repos/0xHarbs/parallel | 404 | The release API's repo is not public/exists |
| S44 | https://api.github.com/repos/0xHarbs/parallel/releases?per_page=3 | 404 | No public releases |
| S45 | https://api.github.com/repos/0xHarbs/parallel/contents | 404 | No public tree/licence |

## 11. Unverified items

- **Which product the owner saw.** Not established. The four identities are distinct; the owner may have seen a
  page, a demo, a binary or a name, but the assignment's own wording ("the exact product the owner saw is not
  established") is confirmed by the evidence.
- **100X Lab:** the legal entity, the protocol's operation, the claimed agents/metrics, the meaning of "open
  source", and any relationship to Parallel. `/docs` and `/alpha` are 404.
- **Parallel:** the owner/company, the licence, the source, the product's actual behaviour, whether v0.1.10 runs on
  Windows, and why the footer links `anthropics/parallel` while the JS/API use `0xHarbs/parallel`. No binary was
  downloaded or run.
- **100x-orchestrator:** the licence (no LICENSE file; README claims MIT but the link is 404), whether it still runs
  after the 2025-02 reverts, the test results (not run), and any relationship to the other three. It is dormant on
  `main`.
- **100xprompt:** the actual licence text, the source, the swarm's real limits and Windows behaviour, the real
  inference cost and model routing, the memory service's data handling, and the licence server's availability. Docs
  are official but the product was not run. The homepage's illustrative install output shows `0.1.115` while npm is
  `0.1.192`; that is a documentation/version mismatch, not a product fact.
- **NEXUS:** checkpoint integration is not wired (schema v5/commands pending); Mode 0/N1 boundaries are as recorded
  in D72–D83; the comparison is of the repository at this worktree's base, not of a promoted runtime.

## 12. Decisions made alone

1. **Keep the four candidates separate.** The name "100X" is not an identity. I attributed each claim to the exact
   URL that made it and did not merge 100X Lab, Parallel, `aj47/100x-orchestrator` and 100xprompt.
2. **Treat the specified swarm URL 404 as a documentation mismatch, not a missing feature.** I fetched the actual
   CLI-reference "Run a swarm" section [S35] and reported both facts.
3. **Do not infer a licence from a README line.** The 100x-orchestrator README says MIT, but the LICENSE link is 404
   and the GitHub API reports no licence; I classified it as no verified SPDX/grant. This is the conservative and
   legally correct reading.
4. **Treat 100X Lab's "swarms" and "open source" as claims, not capabilities.** The page has no source links,
   repository, API or run evidence; the "OPEN SOURCE" cards are `#`.
5. **Do not propose a second orchestration engine.** Every template is expressed with existing Goals/tasks,
   `depends_on`, `write_scope`, plan holds and the evidence gate.
6. **Do not propose mandatory roles or silent model substitution.** Roles are optional responsibilities selected by
   the principal; model/effort changes remain explicit owner commands (D46/D62).
7. **Prefer a supervisor-routed mailbox over peer sockets.** Agents are one-shot runs; delivery at task boundaries
   is the only honest shape today, and the ACP adapter is the later path for in-band delivery.
8. **Set priorities relative to the active security track.** P0 is security (D72–D83); P1 is checkpoint wiring and
   the read-only role/verifier work; P2 is the high-value templates; P3 is messaging/memory/browser.
9. **No install, clone, import, `npx`, `pip`, setup script or provider run.** Public GETs only; no `state/logs/`; no
   credentials.
10. **The CONSOL mandate text is not present in this worktree.** Only the task section was supplied; I proceeded
    from it and recorded that limitation in the report.

## 13. Open questions for the principal

- Which product did the owner actually see: the 100X Protocol page, the Parallel site/binary, the 100xprompt CLI, or
  the `aj47` repository? The answer changes only the emphasis, not the recommendations (no candidate is reusable).
- Does the owner want the **specialized-role** work scheduled before or after the security track's remaining items
  (labels, broker, principal at Low)? This note recommends after P0.
- Should the first role be **reviewer** (diff review) or **verifier** (independent test receipt)? The note recommends
  reviewer first because it fills the largest gap and needs no new provider route.
- Is an **agent-to-agent mailbox** wanted at all, given the one-shot worker model? The note recommends deferring it
  until the security track and the role work are measured.
- Should the principal pursue a written licence clarification from `aj47` if any of its code is ever desired? Until
  then, none of it can be reused.
