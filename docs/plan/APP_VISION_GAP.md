# App vision gap: from today to "one window"

Written Fri 11 Dec 2026 by the canonical principal for the owner. **Proposals only: nothing is built before the owner
approves the order.**

Sources:
- research notes `docs/research/APP_INVENTORY_2026-12-11.md` (R04), `TEAM_BUILDER_AUDIT.md` (R05) and
  `SWARM_COMPARISON.md` (R02); `ORCA_REUSE.md` (R01) and `ICM_WALK_TEST.md` (R03) follow when reviewed;
- the night report `docs/status/NIGHT_2026-12-10.md`;
- the handoff `docs/status/HANDOFF_2026-12-11.md`.

Naming (owner, 11 Dec):

| Term | Meaning |
|---|---|
| Mission | the goal |
| **Autopilot** | how a mission runs unattended, day or night |
| **Run until** | I'm back / N hours / budget spent / done |
| **Handback report** | was "morning report" |
| **Check-in** page | was "Morning check" |
| **R16** | an unattended goal at any time of day |

## 0. The goal

The owner opens NEXUS and nothing else, with no Trae, Claude Code extension or terminal. From it the owner:
- starts work;
- watches the principal live;
- talks to it when present;
- runs Autopilot with a Handback report at the end.

R16 passes only if Trae and the terminal were never opened. Opus stays the default principal. NEXUS stays a control
center: no code editor in v1.

## 1. Order (proposed)

| # | Item | Why first | Size | Depends |
|---|---|---|---|---|
| **1** | **No silent stalls** (§2) | Two stalls on 11 Dec were found only because the owner asked | M | – |
| **2** | **One honest status** (§3) | "Idle / 0 workers" was shown while the principal reviewed and while a gate ran | S–M | 1 (shares the watchdog) |
| 3 | Principal console (§4) | The one window starts here; it reuses the supervisor's events | M | 1, 2 |
| 4 | Ask the owner only what only the owner can do; task preconditions (§5) | R01/R03 reached the owner needlessly; R01/R03 were dispatched before their sources existed | S | – |
| 5 | Alert hygiene (§6) | Equal red, old alerts lingering, alerts crossing projects | S | 1 |
| 6 | Autopilot screen and Run until (§7) | The owner's way to start unattended work | M | 1–3 |
| 7 | Settings: every service connectable; models per role (§8) | OpenRouter and Gemini for workers (D14 lifted); an honest Team Builder | M | – |
| 8 | "While I'm working" profile (§7.3) | Daytime Autopilot without freezing the laptop or eating the owner's Claude | S | 6 |
| 9 | R16 end to end, then the phone route (§9) | Acceptance; then the same UI over Tailscale | M + M | 1–8 |
| 10 | A non-Claude principal: the "cheap Autopilot" mode (§10) | Later | M | 9 |

Small items run alongside: the date check (§11) and the merge queue (§12).

## 2. No silent stalls: top priority

Observed on 11 Dec:

| | Time | What happened |
|---|---|---|
| Stall 1 | 11:31–12:25 | The principal parked on a weekly-reserve limit recorded under the old 90% reserve. Raising it to 99% did not recheck the park. Nothing reached the owner: the app was closed, and there is no desktop notification. The park record was then lifted by hand, and its alert lingered. |
| Stall 2 | 12:39–12:55 | Activity was silent and showed 0 workers, but work was waiting: a 20-minute full gate ran invisibly; F01/F02 waited on N39's files (write scopes); R01/R03 were on hold as "an owner question" although the canonical principal could fix them. My own background wait watched only final states, with no timeout or heartbeat. |

**What to build:**
1. **"Work is waiting and nobody is acting"**, a supervisor-side check each tick. Waiting work is READY, CONTINUE,
   HOLD with a reason, ACCEPTED or blocked tasks, or pending events. Nobody acting means no worker, gate, sandbox or
   principal making progress. After N minutes (owner setting, default 10) it raises an alert that names each blocker
   and who must act: the principal, the supervisor or gate, the canonical principal, or the owner.
2. **Loud parks and stalls:**
   - a banner in the app;
   - a Windows desktop notification when the app is closed (the keeper or supervisor sends it);
   - the text says what, why, since when, until when, and who acts;
   - a **Resume** button, which is an owner command (`resume_principal`, audited), so nobody edits state by hand.
3. **Setting changes recheck parks:** changing the weekly reserve or the daily allowance rechecks an existing park at
   once.
4. **Alerts clear when their cause ends, by any route** (resume, setting change, manual lift, reset).
5. **Every agent-side wait has a timeout and a heartbeat**: the principal's waits, the canonical principal's scripts
   and the gate waits. "Waiting for X since T" is visible.

**Acceptance:**
- Stall 1 is reproduced (a reserve park, then the reserve raised): the park lifts or the owner is alerted within 2
  minutes, and the alert clears when it resumes.
- Stall 2 is reproduced (a gate running, a task waiting on a scope, a held task): the app shows "waiting on gate (ETA
  ~mm:ss), F01 waits for N39's files, R01 held: canonical must act". The desktop notification fires after N minutes
  with the app closed.
- A resumed park clears its alert.

## 3. One honest status

**Always exactly one state:**
- working;
- idle (nothing waiting);
- waiting on X (a gate with ETA, a scope holder, a dependency, a review);
- parked until T (a limit, an allowance, Pause);
- stuck (from §2).

**Who is working:**
- the principal: which kind (headless or interactive) and which model;
- the account folder;
- the workers, with model and provider.

**The Claude weekly pool** is shown as one pool shared by every session on that account: the Trae session, the
headless principal, and any other chat. Figures come from Claude Code's own `rate_limit_event`.

**Gates and write-scope waits** appear live in Activity: "gate running for N09 merge, 0:42 of ~1:00"; "F01 waits:
N39 holds `test_select.py`".

Activity is good (owner). It becomes the console's live feed, with a "why is it idle" line at the top.

## 4. Principal console

Built from existing pieces, not a new mechanism:
- the supervisor's event stream (Activity);
- the headless Claude Code interface (`claude -p --input-format stream-json`, D27): a message box posts owner messages
  (existing `owner_message`), and Stop uses the existing in-band interrupt;
- start / pause / resume map to the existing owner commands (`autonomy`, `set_activation_allowance`, the new
  `resume_principal`).

**Shows:**
- live state (§3);
- the current activation's actions, streamed from its log, as the Principal workspace does today;
- "restarted" and "resumed after a limit" events.

**The interactive (Trae) session must be visible or hosted.**
- **v1:** NEXUS hosts the principal itself. The owner's present-mode talk goes through the same headless session
  (stream-json input). Trae is then not needed.
- **Interim:** a read-only card shows that an interactive session holds the lease (who and since when, from the lease
  file).

**Borrow:** Orca's agent pane layout and status detection (R01 decides reuse with the MIT notice, or a reimplement).

## 5. Ask the owner less; task preconditions

**Escalation ladder.** The headless principal asks the canonical principal (an "engineering question" event the
canonical session or the next activation handles) before the owner. Owner questions are only for owner decisions:
scope approvals, money and keys, settings, product choices. The prompt rule is cheap; the routing is a small
supervisor change.

**Preconditions.** A task can declare `requires: [paths]` (files or staged sources). The supervisor checks them before
dispatch and holds the task with "waiting for <path>" instead of starting a worker against missing input. That would
have prevented R01/R03.

## 6. Alert hygiene

- Severity: info, warning, action needed, stopped. Each has its own colour; only "stopped" is red.
- Per-project scoping: an alert carries its project and is shown only there and on a global list.
- Expiry: an alert ends when its cause ends (§2.4). Stale alerts older than X with no live cause are archived. The
  Wednesday "app ended unexpectedly" alert is the test.

## 7. Autopilot

### 7.1 Screen

- **Inputs:**
  - the mission (goal text, or a goal from Plan);
  - the project;
  - **Run until** (I'm back / N hours / budget spent / done);
  - the principal model and account;
  - the review model (the cheaper one for routine reviews);
  - the worker models and providers per role;
  - budgets: DeepSeek or OpenRouter spend, Claude weekly reserve, daily activations;
  - the profile (§7.3).
- **Start**, which shows a preflight first: will the principal wake, are the keys present, does the toolchain exist,
  are the preconditions met.
- **While running**, the console (§4) shows the run and the Check-in page fills.
- **At the end**, the Handback report (the morning report generator N06 and the page N61, renamed).

### 7.2 Run until

- "I'm back" ends when the owner opens the app and presses "I'm back", or after an inactivity timeout.
- "Budget spent" uses the binding budgets (N12).
- "Done" means the goal's criteria are met.
- At the end: stop dispatching, finish in-flight work, merge or park, write the Handback report, raise the "Handback
  ready" notification.

### 7.3 "While I'm working" profile (proposal)

Daytime Autopilot:
- max 1–2 workers, so the laptop stays usable;
- no heavy-lane gates while the owner is typing (a CPU check exists, D144);
- a held-back reserve of the owner's Claude weekly allowance (for example, stop the principal at 70% weekly during
  the day);
- quieter notifications.

## 8. Settings, providers, models, Team Builder

- **Every service connectable in Settings:**
  - keys go only through the desktop launcher's stdin path (D123), never the HTTP API or logs;
  - Claude account folders and sign-in state (G5 is done; one-click switch is done; per-project default and
    per-mission override are still to do);
  - DeepSeek, **OpenRouter** and **Gemini** keys for Kilo workers (D14 lifted for both): each in an isolated worker
    config, never the owner's global Kilo config (D151);
  - caps: OpenRouter's prepaid credit; a provider-side limit for the Gemini API key (account type to come from the
    owner).
- **Models per role:** principal (Claude Code; later others, §10), reviewer, workers (DeepSeek / OpenRouter / Gemini
  via Kilo). Opus stays the default principal.
- **Honest Team Builder:** R05's audit lists every control; any control the backend does not honour is disabled with a
  plain note until wired.

## 9. R16 and the phone route

**R16 (renamed: an unattended goal, any time of day).** Still needs:
- items 1–3 and 6;
- the R1/R3 harness on the new design;
- R11/R14 supervisor wiring (N10, N11, N22, N62 and N63 exist);
- one real run where Trae and the terminal were never opened (an audited "app-only" flag: the keeper records whether a
  terminal or Trae process was started during the run).

**Phone route (after R16).** The same NEXUS UI served through the existing gateway over Tailscale, with:
- alerts;
- approve, reject and merge (owner actions with confirmation);
- pause and resume.

Agents never run the Tailscale CLI.

**Effect on the plan.** CP15 (reliability) moves first, absorbing §2 and §3. CP17 and CP14 (Autopilot) follow.
READY_PLAN R16 is renamed and its acceptance gains "Trae/terminal never opened". The FINISH_PLAN dates are superseded
(§13).

## 10. A non-Claude principal ("cheap Autopilot", later)

A principal on a cheaper model, through the same headless contract (stream-json, the same prompt and the same tools),
for routine missions. It is used only after R16 passes with Opus. The review checklist and gates are unchanged, and
the swarm verifier from R02 comes first.

## 11. Small items

- **Date check:** a tiny test that every "weekday + date" pair in alerts and `docs/` matches the calendar. Weekdays
  were wrong three times on 11 Dec.
- **Expiring settings:** a temporary setting carries `expires_utc` and reverts itself (Sonnet reviewer, 99% reserve).
- **Gate handles:** the gate's child processes get explicit standard handles (WinError 6 when the update was started
  detached).

## 12. Borrow list (details in the research notes)

| Source | Licence | Take | How |
|---|---|---|---|
| Orca | MIT | agent/worktree panes, live status, diff review with inline comments, terminal | R01 decides **reuse with the MIT notice** vs reimplement (Electron and node-pty parts are reimplemented for Tauri) |
| Antigravity /swarm | closed source | independent adversarial verifier (after our receipt check), worker board, live agent display | Rebuilt ourselves from documented behaviour only (R02); no decompiling |
| OpenBot | PolyForm NC | ideas only, no code | Awaiting the repository link from the owner |
| icm-architect | MIT | the "walk test" as the handoff/recovery acceptance for R15/R16; small routing files to save a fresh principal's tokens | R03 decides; no repository restructuring |

**REA.** It can capture public pages and screenshots and inspect files we own. It is not used to decompile anything.
It stays with the principal and supervisor; workers do not get REA or network tools (giving them REA would be a
decision for the owner, with risks).

**Merge queue.** The supervisor merges ACCEPTED tasks one per gate itself, with tests and mutations. This replaces the
canonical principal's script.

## 13. Estimates (from Mon 14 Dec 09:00 UTC, after the reset)

| Item | Estimate |
|---|---|
| Items 1–2 (no silent stalls, honest status) | Mon–Tue 14–15 Dec |
| Item 3 (console) and item 5 | Wed 16 Dec |
| Item 4 | Tue 15 Dec |
| **First app-only Autopilot trial** (AndroidControl Mission 2) | about **Thu 17 Dec** |
| Items 7–8 | Thu–Fri 17–18 Dec |
| R16 passing for real | about **Mon 21 Dec** |
| **"Ready" (CP11)** | about **Tue 22 Dec** (range 21–24 Dec) |

The first personal Autopilot run with today's app (with the terminal still at hand) is possible from Mon 14 Dec, once
the owner's Mission 2 answers arrive.

## 14. Owner decisions needed

1. Approve this order (or reorder).
2. N72's scope (#48).
3. The Gemini key's account type (for its cap).
4. The OpenBot repository link.
5. The Mission 2 answers.
6. Whether workers may ever use REA (default: no).
7. The "while I'm working" defaults (workers 1 or 2; the daytime Claude stop at 70%?).

## Addendum 2026-12-13 (Sun): harness lessons (owner, from "Unhobbling agent harnesses", 8 Dec 2026)

Proposals; the order of §1 is unchanged except where noted.

| Item | What | Fits in the order |
|---|---|---|
| **Problem-report channel** | An unattended principal or worker files a short structured report (missing file, dead credential, silent tool failure, a refused action) through the supervisor. The reports are untrusted data and are shown in the Check-in and the "who must act" alert (§2). | With item 1 (no silent stalls) |
| **Visible agent meters** | The principal and workers see real meters in their prompt or context, so they budget themselves: elapsed time, Claude 5-hour/weekly from `rate_limit_event`, tokens and spend this activation or run, "Run until" remaining. No hidden time limits. | With items 2–3 (honest status, console) |
| **Re-audit instructions on each model change** | When the principal or worker model changes (set_model, Autopilot settings), the always-loaded instructions are re-audited against the rubric: Claude models get less scaffolding, DeepSeek workers keep their structure. The audit is a DeepSeek task with a short report; nothing changes without review. | Item 7 (models per role) |
| **Walk test for a fresh-session handoff** | A fresh principal with no memory reads the handoff, the plan and the state, and reports status and the next step correctly. This is the acceptance test for R15/R16 recovery (icm-architect's idea, decided with R03 on Mon 14 Dec). | With R16 (item 9) |
| **Slim always-loaded docs** | `CLAUDE.md`/`AGENTS.md` keep gotchas, pointers and binding rules verbatim; detail moves to on-demand docs; an archive with an index; DECISIONS stays append-only. Guarded by a test that binding rules stay present (HA2). Before/after: tokens at start and one standard replay task. | Docs work, from Mon 14 Dec (proposal HA3; measurement HA1) |

**Not loosened:** worker structure, the supervisor, merge gates, the privacy guard, approvals and mutation tests (the
rubric applies to Claude models only).

## Addendum 2026-12-14 (Mon): owner decisions, research findings, providers

**Owner decisions (recorded, not re-asked):**
- The order is approved, with one change: OpenRouter and Gemini keys move beside the Autopilot screen (item 6),
  where models are chosen.
- N72's scope is approved.
- Workers never get REA.
- OpenBot is skipped (struck from the borrow list in §12).
- NEXUS never reads, copies or imports the owner's global Kilo config or its auth files (D151).

**Orca (R01, `docs/research/ORCA_REUSE.md`), changing §4 and §12:**
- **Reuse with the MIT notice:** the diff-comment model and formatter (about 2.7 KB, no dependencies); fits the
  review panel's line notes.
- **Borrow as a design:** the four-state agent status vocabulary with its provenance; feeds §3's one status.
- **Small ideas:** terminal option flags on our xterm.
- **Reimplement:** panes, layout and the mobile route. Orca's are tied to Electron, node-pty and Expo, so taking them
  would mean a port.

**Walk test (R03B, `docs/research/ICM_WALK_TEST.md`), changing §9 and the 13 Dec addendum: adopted.**
- It becomes a required acceptance check for R15 and R16. A fresh principal with no memory, given only the shipped
  prompt and paths, must report within the entry file plus two reads plus `ORCH status`: the base head, the live
  runtime, active, parked and blocked tasks with reasons, pending events, and the next action. A script compares
  that with the task and store ground truth, and the report cites its sources.
- It is repeated after a simulated resume or the next morning.
- Routing: take the pattern, not icm-architect's folders: one small entry file pointing to live status (an estimated
  5–11k tokens saved per fresh activation). Designed with the docs slimming.

**Console (§4), added:** image attach. The headless principal accepts images through its stream-json input (verified
14 Dec), so the console's message box takes screenshots and pictures. The images go to the principal only, never to
workers.

**"While I'm working" profile (§7.3), proposed numbers:**
- at most **2** workers;
- the principal's daytime stop at **85%** weekly (the owner's ~10% plus a 5-point margin);
- heavy-lane gates wait while the owner is typing (CPU check);
- desktop notifications only for "action needed" and "stopped".

**Providers and Settings (§8, beside item 6):**
- **Slots in Settings:** for **OpenRouter** and **Google AI Studio (Gemini)**:
  - the key is entered by the owner only through the desktop launcher's stdin path (D123) and stored with DPAPI;
  - never the HTTP API, logs or localStorage;
  - never read from the owner's Kilo.
- **Worker config:** an isolated Kilo provider block per worker (as for DeepSeek, D151/D163). No Kilo Gateway unless
  the owner says so.
- **Caps:**
  - OpenRouter: its prepaid credit, plus NEXUS's spend budget per run.
  - Google free tier: Google's own rate limits; nothing billable can be spent.
  - Google with billing added later: a provider-side limit and NEXUS's spend budget, as for OpenRouter.
- **Google's data use** (the Gemini API terms fetched 14 Dec; the page shows no "last modified" date):
  - **Free tier (Unpaid Services: AI Studio and unpaid API quota):** Google uses the submitted content and the
    responses to improve its products and machine-learning technologies, and human reviewers may read them. **But
    for users in the EEA, Switzerland or the UK, the Paid Services data terms apply to all Services, free ones
    included** (no use for improving products). Iceland is in the EEA, so this should apply to the owner's free key
    (CHECKED on the page; NOT CHECKED how Google determines the user's location).
  - **Paid Services:** content is not used to improve products.
  - Also on the page: in the EEA, Switzerland and the UK, only Paid Services may be used when *making API clients
    available to users*. This concerns offering an app to others, not the owner's own use (NOT CHECKED with Google).
  - **Rule, unchanged:** until billing is added, Google is used for AndroidControl only, never private or client
    code.

## Addendum 2026-12-14 (evening): corrections and sources

- **Replay of the slimmed instructions.** About 10% lower cost per review overall. The 89.6k → 1.5–3.1k figure is
  startup load only. With two runs per case the slimmed principal is shown to be **no worse**, not better (EVIDENCE,
  14 Dec).
- **Google terms, exact source.** Page: https://ai.google.dev/gemini-api/terms ("Gemini API Additional Terms of
  Service"), fetched Mon 14 Dec 2026 ~17:35 UTC; the page shows no "last modified" date. Saved copy:
  `%USERPROFILE%\.dcc\research-sources\google\gemini-api-terms.html`. Verbatim:
  - Under "Unpaid Services": "When you use Unpaid Services, including, for example, Google AI Studio and the unpaid
    quota on Gemini API, Google uses the content you submit to the Services and any generated responses to provide,
    improve, and develop Google products and services and machine learning technologies …"
  - Under "Unpaid Services": "If you're in the European Economic Area, Switzerland, or the United Kingdom, the terms
    under "How Google uses Your Data" in "Paid Services" apply to all Services, including Google AI Studio and
    unpaid quota in the Gemini API, even though they are offered free of charge."
  - Iceland is an EEA member, so the second sentence should apply. How Google decides the user's location is NOT
    CHECKED. The owner's rule for Google stays regardless (AndroidControl only until billing). Provider data use in
    general is accepted by the owner (D177).
- **Work projects:** allowed (D177).
