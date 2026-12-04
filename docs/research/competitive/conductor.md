# Conductor (conductor.build, Melty Labs, now Meta): competitive research

Research date: **2026-12-04**. Labels: **[verified-source]** means code or spec read at the cited revision (none possible here, closed source).
**[verified-docs]** means official docs or changelog on conductor.build. **[claim]** means press or third-party material. **[inferred]** means our own reasoning.

## Identity & sources

| Item | Value |
|---|---|
| Product | **Conductor**: "Run parallel Claude Code, Codex, and Cursor agents in isolated workspaces on your Mac" (home page). It now also runs OpenCode, Muse Code, and Antigravity [verified-docs] |
| Company | Melty, Inc. ("Melty Labs"). Co-founders Charlie Holtz (CEO) and Jackson de Campos (CTO) [claim: SiliconANGLE, TechCrunch]. GitHub org **meltylabs** hosts `conductor-releases`, `conductor-tutorial`, `docs`, and the older open-source `melty` editor (MIT) [verified via GitHub API] |
| Official URLs | https://www.conductor.build · docs https://www.conductor.build/docs · changelog https://www.conductor.build/changelog · announcement https://www.conductor.build/announcement · API https://api.conductor.build/v0 (OpenAPI at `/v0/openapi.json`) |
| Repository | **None. The app is closed source.** `meltylabs/conductor` and `conductor-build/conductor` return 404. Only release and tutorial repos are public |
| Inspected revision | Not applicable (closed). Product state is from changelog **0.103.0 (2026-12-03)** and the docs as fetched 2026-12-04 |
| Licence | Proprietary (SaaS terms). Nothing reusable as code |
| Platforms | **macOS only**: "Conductor is not available for Windows or Linux yet" (`/docs/installation`) [verified-docs]. iOS companion app with remote control of the Mac (0.90.0, 0.92.0). Cloud workspaces run in Linux (Vercel Sandbox, Amazon Linux 2023, us-east-1) [verified-docs `/docs/cloud/faq`] |
| Shell tech | Moved **from Tauri to Electron** in 0.95.0 (2026-11-16): "makes the app faster and more stable" [verified-docs changelog] |

## Meta acquisition and service status: verified timeline (2026-12-04)

| Date | Event | Source |
|---|---|---|
| 2026-07-30 | 0.78.0 "Introducing Conductor Cloud" | changelog [verified-docs] |
| 2026-11-04 | 0.93.0 "**Conductor is joining Meta**". "Conductor Cloud goes read-only on November 13 and shuts down on November 20. Local Conductor keeps getting new models and critical bug fixes until early 2027." Transfer-to-local and Export-data paths are described | changelog 0.93.0 + /announcement [verified-docs]; TechCrunch, Axios, SiliconANGLE, The Register, TechRepublic (2026-11-04/05) [claim] |
| 2026-11-13 | 0.94.2 "**Conductor is back**": "Conductor isn't shutting down. It's back, and we're building again." 0.93.0 now carries "Update: Conductor isn't shutting down." The announcement page now adds "**Plans have changed! We'll still be developing Conductor.**" The linked source is an X post by @charlieholtz (status 2120973052024598620; not fetched) | changelog 0.94.2, 0.93.0, /announcement [verified-docs] |
| 2026-11-16 → 12-03 | Active releases 0.95.0 → 0.103.0. Several entries fix or extend **cloud workspaces**, for example 0.99.0 (cloud chat send fix), 0.100.0 ("In cloud workspaces, right-click a file in the Artifacts grid"), 0.101.0, and 0.103.0 ("In cloud workspaces, add a Gemini API key") | changelog [verified-docs] |
| now | The site footer reads "**Conductor from Meta** © 2026 Meta". The banner reads "Building Conductor at Meta". The Cloud docs and Cloud FAQ are live with no shutdown notice | site [verified-docs] |

**Conclusion.** The owner's premise is **half-correct**.
- The Meta acquisition was announced on 2026-11-04 [verified-docs + claim].
- The Cloud shutdown was *scheduled* for 2026-11-20 [verified-docs].
- But the wind-down was **reversed on 2026-11-13**, before the read-only date.
- Third-party coverage found (TechRepublic, tech-insider, letsdatascience, unite.ai) reports only the original shutdown schedule. I found no press covering the reversal.
- Whether Conductor Cloud actually went read-only or lost data between 11-13 and 11-20 is **not verifiable** from public sources. The evidence that Cloud is operating now is indirect: changelog fixes and features for cloud workspaces dated after 11-20, and live Cloud docs [inferred].
- Sign-up status is also unverified. The press said "new sign-ups have ended" [claim], and nothing official confirms or rescinds it.

### Feature status classification
- **Historical, superseded by Conductor itself**:
  - repository settings in files: `.conductor/settings.toml`, `settings.local.toml`, `conductor.json`. These are imported once and then **ignored**: "editing them has no effect" (`/docs/reference/settings`);
  - the Tauri shell (replaced by Electron in 0.95.0).
- **Discontinued (announced, then rescinded)**: Conductor Cloud shutdown and the local-app sunset "until early 2027". Both were retracted on 2026-11-13. **Nothing is verifiably discontinued** as of 2026-12-04.
- **Currently available (local, macOS)**: workspaces, worktrees, setup/archive scripts, actions (Run), Spotlight testing, checkpoints, diff viewer with comments, Checks tab, PR create/merge/archive, agents-managing-workspaces tools, artifacts, multi-repo workspaces (experimental), remote control from iOS.
- **Currently available (cloud, Pro/Teams/Enterprise)**: cloud workspaces in Vercel sandboxes (4 vCPU / 8 GB / 32 GB), HTTP API (beta) and MCP server for *cloud* workspaces, multiplayer (Teams), auto port forwarding (0.83.0).

## Summary
1. Conductor is a closed-source macOS app (Electron since 0.95.0) that wraps provider CLIs and SDKs (Claude Code 2.1.331, Codex 0.172.0, Cursor SDK 1.5.0, OpenCode 2.2.7 bundled per 0.101.0). Each task gets a **workspace = git worktree + branch**.
2. The workflow is opinionated: workspace = unit of delegation; branch/PR = unit of integration. Steps are diff review → Checks → PR → merge → archive.
3. Per-repo **setup script / actions (Run) / archive script / run mode** are stored in app settings. Each workspace gets a **10-port block** (`CONDUCTOR_PORT`).
4. Acquired by Meta (announced 2026-11-04). The wind-down was reversed 2026-11-13, and releases continue under "Conductor from Meta".
5. For NEXUS, the value is in workflow conventions (port blocks, run modes, archive scripts, diff comments → agent, Spotlight). The cloud and API are hosted-only and irrelevant to a local-first Windows product.

## Architecture (as documented; no source)
- **Workspaces**: created under `~/conductor/workspaces/<repo>/<workspace>`. Each is a git worktree with its own branch, terminal, run processes, chats, diff, and PR state.
  - One branch can be checked out in only one worktree; the docs explicitly design around this.
  - A gitignored `.context` folder holds notes and handoffs.
  - "Workspace isolation is development isolation, not a security boundary" (`/docs/concepts/git-worktrees`) [verified-docs].
- **Settings layers**: managed (`~/.conductor/settings.managed.toml`, org-provided) > repository > user > defaults. Settings are stored "on your Mac", not in the repo; teams share by committing a script that each user's setting calls (`/docs/reference/settings`) [verified-docs].
- **Environment** (`/docs/reference/environment-variables`) [verified-docs]:
  - `CONDUCTOR_WORKSPACE_NAME`, `CONDUCTOR_WORKSPACE_PATH`, `CONDUCTOR_ROOT_PATH`, `CONDUCTOR_DEFAULT_BRANCH`;
  - `CONDUCTOR_PORT` (first of 10 ports), `CONDUCTOR_IS_LOCAL`;
  - `CONDUCTOR_SESSION_ID` (agent processes only; sent as `X-Conductor-Session-Id`);
  - cloud-only: `CONDUCTOR_API_URL` / `CONDUCTOR_API_TOKEN` (workspace-scoped token);
  - custom variables are stored "securely on your Mac".
- **Agents as operators** (0.95.0): local agents can create workspaces, start, wait on, and message other agents' chats, cancel and archive, set statuses, and edit the repo's setup/run/archive scripts. Setup is itself prompt-driven: a "Configure with Conductor" prompt uses the tools `GetRepositorySettings` / `UpdateRepositorySettings` [verified-docs].
- **Process handling** (local, macOS): Stop sends SIGTERM to the action's **process group**, then SIGKILL after a fixed 5 s. "Conductor does not recursively walk the descendant process tree". Descendants in other groups or sessions can survive and keep ports open (`/docs/reference/scripts`) [verified-docs].
- **Data**: local sessions go directly to the model provider. Cloud chats are stored on Conductor servers (`/docs/reference/security-and-permissions`, `/docs/cloud/faq`) [verified-docs].

## Capabilities by research area
- **Workspace-per-agent.**
  - Create from a branch, PR, GitHub issue, or Linear issue (⌘⇧N).
  - Several chats and agents can share one workspace when they need the same branch state.
  - Multi-repo workspaces (experimental, 0.101.0). Sidebar sections with Backlog/In progress/In review/Done status (0.95.0) [verified-docs].
- **Worktree handling.**
  - Plain `git worktree`.
  - "Files to copy" uses **`.worktreeinclude`-style patterns** and copies only files Git already ignores.
  - The setup script runs after checkout, with `$CONDUCTOR_ROOT_PATH` available to pull files from the root [verified-docs].
- **Review/merge flow.**
  - Diff Viewer (⌘⇧D). Inline comments become **composer attachments** sent back to the authoring agent.
  - A "Review" action runs an agent review.
  - The **Checks tab** shows git status, CI, deployments, comments, and todos.
  - Agent-assisted conflict resolution.
  - Create a PR with ⌘⇧P, then follow GitHub checks, approve with one click (0.83.0), and merge.
  - Archive, with optional "Archive on merge" and "Delete branch on archive" settings. Restore from History with chat history [verified-docs `/docs/concepts/workflow`, settings].
- **Checkpoints.** Since 0.19.0 (2025-11-05): "Revert your chat to a previous turn, wiping the conversation history and changes". 0.95.0: "Chat checkpoints are faster to create in large repositories" [verified-docs]. The mechanism (git refs, stash, copies) is **undocumented** [unknown].
- **Setup scripts.** Run after workspace creation; a setup log is shown and a "Fix setup" action feeds the log to an agent (0.99.0 fix) [verified-docs]. There is a separate **archive script** that runs before archive to clean resources outside the workspace [verified-docs].
- **Run scripts / previews.**
  - "Actions" appear in the Run button: name, icon, command; one is the default.
  - "Can run in" is local and/or cloud.
  - **Run mode**: Concurrent (default) or Nonconcurrent (starting one stops the same repo's actions in other workspaces). Use Nonconcurrent for fixed ports, a single DB, or a shared Docker stack.
  - **Spotlight testing** syncs tracked workspace changes back to the repository root and opens a terminal there, for projects that must run from root. Only one service at a time is supported.
  - Previews: HTML and file previews (0.45.0, 0.55.0); "Preview URLs" setting; cloud auto port forwarding (0.83.0); localhost links open in the default browser (0.101.0 fix).
  - I found **no documented element picking or screenshot-to-agent feature** in Conductor's docs. Visual feedback relies on the provider agents' own tools [verified-docs absence; limited search].

## Windows support
- **Unsupported.** macOS only; there is a Windows/Linux waitlist (`/docs/installation`) [verified-docs]. Cloud workspaces are Linux sandboxes and are reachable only through the Mac app, iOS app, or the HTTP API/MCP.

## Licence & reuse assessment
- Closed source. **No code reuse is possible.** Only **pattern reuse** of publicly documented conventions applies.
- The env-var names and scripts semantics are de-facto conventions; bb's `plugins/conductor` (MIT) imitates them.
- Using Conductor's hosted API/MCP would be a billed external route. That is out of scope for NEXUS (D14).

## Relevance to NEXUS

| Item | Verdict | Reason |
|---|---|---|
| Per-workspace **port block** (`NEXUS_PORT` = first of N) exported to setup, run, and agents | **Adopt pattern** | Parallel DeepSeek workers each starting a dev server or test server collide on fixed ports today [inferred]. This is cheap to allocate in the supervisor and record in SQLite |
| **Run mode** concurrent/nonconcurrent per project | **Adopt pattern** | Maps to NEXUS dependency scheduling as a resource lock (fixed port, single DB). Fits the existing heavy/light lock lanes (D3) |
| **Archive (teardown) script** before worktree removal | **Adopt pattern** | Releases external resources. Pair it with Job Object kill so nothing survives (Conductor admits descendants can) |
| Diff-viewer inline comments → attachments back to the authoring agent | **Adopt pattern** | Turns principal or owner review into structured worker follow-ups. Fits the owner command inbox |
| **Spotlight** (sync worktree changes to root to test) | **Defer** | Useful for apps that cannot run from a worktree, for example NEXUS itself with the `%LOCALAPPDATA%` virtualization caveat (D18). Risky because it touches the main checkout, so it needs explicit owner gating |
| Settings out of repo files into app storage + "commit a script, settings call it" | **Adopt pattern** (partially) | NEXUS keeps a registered-project config. Commit the logic (scripts) in the repo and keep machine-local values in the supervisor DB |
| Agents managing workspaces via tools (create, message, wait, archive) | **Already present / compare** | The NEXUS principal does this via the supervisor. Conductor confirms the direction; NEXUS adds dependency scheduling and Job Object cancellation, which Conductor lacks |
| Process-group SIGTERM→SIGKILL without tree walk | **Reject** | Weaker than NEXUS Job Objects |
| Cloud workspaces, HTTP API, MCP, multiplayer | **Reject** | Hosted-only, macOS client, billed. Contrary to local-first |
| Prompt-driven repo configuration ("Configure with Conductor" + Get/UpdateRepositorySettings tools) | **Adopt pattern** | `dcc project validate` / onboarding could offer the principal a typed settings tool instead of free-form file edits |

## Open questions
- What happened to Conductor Cloud data and availability between 2026-11-13 and 2026-11-20? Did read-only take effect at all? The X post linked from 0.94.2 was not fetched (X requires login).
- Are new sign-ups open again? Is the Meta deal unchanged? The banner still says "Building Conductor at Meta".
- What is the checkpoint implementation (refs vs copies), and does it include untracked files?
- Is a Windows build planned under Meta? The only evidence is the waitlist text.
