# Orca as NEXUS's companion: research and design (for the owner's decision)

Requested on 2026-12-09/10 as part of the night run. Research only: Orca was not operated, and NEXUS's direction is
unchanged. Method:
- a read-only study by a research agent, on Sonnet to spare the shared weekly Claude cap: Orca's repository and
  docs on the web, and the installed app's non-secret files;
- the principal's own read-only check of global state.

No credential or key file was opened. **UNVERIFIED** marks what could not be confirmed without running Orca.

## 1. Verdict

**Orca fits as a cockpit and mobile companion. It must not be the engine.** It is authentic, very actively
maintained and MIT-licensed. It runs agents with the user's full rights and no sandbox, and its mobile and bot
features route through Orca's cloud. NEXUS's Low-integrity containment, protected locations, gates and evidence-based
goals have no equivalent in Orca. Recommended:
- borrow its best ideas now;
- trial Orca as the cockpit that triggers and watches NEXUS goals after "ready";
- keep the trusted remote route (Tailscale) for anything that carries project data.

## 2. Authenticity, maintenance, licence (POL2)

| Check | Finding |
|---|---|
| Repository | `github.com/stablyai/orca`: an organisation account, not a fork; homepage orca.dev; Y Combinator lists "Stably AI / Orca" |
| Licence | MIT (the LICENSE file). Copyright holder "Lovecast Inc.", the legal entity behind the brand |
| Maintenance | Pushed 2026-12-10; several releases a day (v1.4.300–v1.4.302 on 2026-12-09); 12.5k open issues |
| Advisories | None found (CVE/GHSA). Name collision to avoid: "Orca Security" is unrelated |
| Installer | Electron, Squirrel-style; signed by the SignPath Foundation (per `app-update.yml`); not inspected further |

## 3. What installing it changed on this machine (owner item 1)

- `~/.claude/settings.json` (changed 2026-12-09 23:19):
  - `orca-agent-hook.exe` is registered on 15 Claude Code hook events. `PreToolUse` runs synchronously with a 10 s
    timeout; the rest run in the background. A `cmd /c … || (echo {} & exit 0)` wrapper makes every hook fail open.
  - Claude Code's status line was replaced by Orca's.
- `~/.claude/skills`: three Orca skills (links to `~/.agents/skills`).
- `~/.orca/deepseek-api-key.enc` exists (not opened).
- **Unchanged:** the global Kilo config, PATH, the Run keys, the Startup folder, services and scheduled tasks.
- **What the hook does** (from Orca's bundled `.cmd` implementation; the compiled exe's internals are UNVERIFIED):
  - It answers `{}` (allow) **first**, so it cannot block anything.
  - It then posts the event to the local Orca app (`127.0.0.1`) **only when the Claude session was started inside an
    Orca pane** (Orca-specific environment variables).
  - NEXUS's headless principal is not started by Orca. **For NEXUS the hooks should be a no-op that costs one process
    start per tool call.**
  - The status-line hook is how Orca's Usage & Accounts pane reads Claude's 5-hour and weekly usage. It runs only in
    interactive sessions.
- **Effect on NEXUS:** none functionally; a little latency.
- **The clean fix:** give NEXUS's principal its own Claude config (CP17), so no third-party global hook ever runs
  inside it.

## 4. Security model and Orca Cloud

- **Rights:** Orca's agents, bots and automations run as the signed-in Windows user, with no sandbox observed.
  - It ships `elevate.exe` and an administrator-restart helper.
  - An Orca-launched agent can do whatever that agent can do on the machine.
  - Bots and automations are built to run unattended.
- **Orca Cloud:** three services, used only when the matching feature is on:
  - a **relay** for the mobile app and remote sessions (Cloudflare);
  - a **connector** for Slack, Discord, Linear and GitHub webhooks, queued and delivered to the PC;
  - **push notifications** through Apple and Google.
  - Processors: Google Cloud, Cloudflare, PropelAuth, Vercel.
  - End-to-end encryption of relayed sessions is **not stated** ("encrypted frames" only): **UNVERIFIED, likely
    partial**.
  - With those features off, Orca stays local. Telemetry is opt-in and sends an installation id and platform details.

## 5. Orca against NEXUS's plan and vision

| Capability | Orca | NEXUS |
|---|---|---|
| Cockpit: panes, terminals, embedded browser, side-by-side diffs | **Strong** (its core) | Desktop app; review and merge not yet in the app (CP3) |
| Inline diff comments routed back to the agent | **Yes** | Planned (CP3, "reject with a note") |
| Usage and accounts (Claude 5-hour and weekly per account, account switch) | **Yes**, through the status line | CP12, CP17 (planned; the data source already found) |
| Mobile companion | **Yes**: an iOS/Android thin viewer, through Orca's cloud relay | PWA on loopback; the Tailscale route deferred |
| Bots and automations (Slack, GitHub, cron) | **Yes**, unattended, with full user rights | Goals with guarded continuation (CP14) |
| Many agent CLIs (Claude, Codex, Grok, Gemini, …) | **Yes** | Claude Code and DeepSeek through Kilo now; others later |
| Model fallback | Not found | Proposed (section 7) |
| Low-integrity containment of workers | No | **Yes** (D150) |
| Protected locations, labels, guard plugins | No | **Yes** (D152–D154) |
| Merge gate, mutation-proven safety checks | No | **Yes** (D146; 60+ mutations) |
| Goals with evidence, overnight autonomy, limit parking | Automations only | **Yes**, being hardened (D159, CP14–CP16) |
| Cheap parallel DeepSeek workers under a reviewing principal | Runs agents side by side | **Yes** |

## 6. Integration options, with effort and risk

| Option | What | Effort | Risk | View |
|---|---|---|---|---|
| **(a) Borrow ideas** | The Usage & Accounts approach (status-line `rate_limits`), inline diff comments to the agent, the mobile thin viewer, an ordered model fallback | S per idea (inside CP3, CP12, CP17) | None | **Do now** (already aligned with the plan) |
| **(b1) NEXUS as an agent inside Orca** | Orca runs `dcc` (or a thin `nexus` CLI) in a pane: the owner talks to NEXUS's principal from Orca's cockpit; NEXUS keeps gating and running everything | M (a small CLI surface: goal create, status, approve, all through NEXUS's API) | Low, provided the CLI only calls NEXUS's owner-gated API and never bypasses gates | **Trial after "ready"** |
| **(b2) Orca bots trigger NEXUS goals** | A Slack, GitHub or cron trigger calls the NEXUS CLI to start a goal; NEXUS decides, contains and reports | S–M | Medium: webhooks pass through Orca Cloud; a goal trigger must stay owner-confirmed or allow-listed | **Later**, with an allow-list of triggers |
| **(b3) Orca as the mobile route** | Phone → Orca relay → the PC, replacing Tailscale | S | **Privacy**: session traffic and metadata pass through Orca-operated cloud (end-to-end encryption unconfirmed). Not for corporate project data (the D-rules on corporate information) | **Not for project content**; acceptable only for notifications |
| **(c) Orca as the engine** | Orca's agents do the work | — | Full user rights, no containment | **No** |

## 7. Model fallback (OpenBot's idea), proposed for CP15/R15

When the principal parks on a Claude limit (D159) or a provider is down:
- retry the same activation on the next entry of an ordered, per-project fallback list;
- for example: Opus → Sonnet (same account) → DeepSeek for triage-only steps.

Each attempt is logged (model, provider, outcome) and shown in the morning report. Rules:
- never fall back to a billed route without the owner's approval (D14);
- never jump between Claude accounts automatically (ACCOUNTS);
- planning and hard decisions only on the configured planning model (otherwise park, as now).

## 8. Recommendations for the morning

1. **Keep Orca idle as a NEXUS host for now.** If you want NEXUS's principal fully free of Orca's hooks before CP17,
   remove Orca's hook entries from `~/.claude/settings.json`. That's your call; the principal changed nothing.
2. **Accept option (a)**, already part of CP3, CP12 and CP17.
3. **Decide on (b1) as a post-"ready" trial:** Orca as the cockpit, NEXUS as the engine, through a thin, gated NEXUS
   CLI.
4. **Keep Tailscale (D132) for the trusted remote route.** Use Orca's mobile app only for content-free status and
   notifications, if at all.
5. **Accept the model-fallback proposal into CP15/CP16.**

Sources: `docs/research/` scratch of the research agent (2026-12-10), and the URLs it cites:
- github.com/stablyai/orca (API, README, LICENSE);
- orca.dev and orca.dev/privacy;
- the Greptile mirror of Orca's cloud-services docs;
- the YC company page;
- aiindigo.com (third party);
- skills.sh (Orca's trust hub);
- Vercel's model-fallback docs.
