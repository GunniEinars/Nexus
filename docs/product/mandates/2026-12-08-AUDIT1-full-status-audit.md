<!-- Owner mandate AUDIT1, recorded verbatim from the principal session transcript (received 2026-12-08T08:02:13.636Z). Never edit; interpretations go to docs/DECISIONS.md. -->



<pasted_content id="db3f">
OWNER REQUEST — FULL STATUS AUDIT AND PATH TO DAILY USE (2026-12-08)

Purpose: before any further development, I want a ground-truth picture of
NEXUS: what is built, what works end to end, what is partial or broken, and
what is left before I can use NEXUS to write code on my own projects. My
advisor and I will use your report to decide the plan.

FREEZE DURING THE AUDIT
- No new missions. R25A may finish in dcc-auto, but don't integrate it yet.
- No code changes. Read-only commands, status checks and test runs are fine.
- The only commit is the audit document itself (docs only, gated as usual).
- All binding rules apply (privacy guard, no elevation, no process
  termination by hand, no paid calls beyond normal running services).

0. SIGN-IN CHECK (D125). Close this first.
I restarted the PC and signed in. I saw no console windows, no flashes and
no focus stealing. Confirm, without starting anything, that the keeper,
local API and supervisors are running and were started by the autostart
shortcut, not by you: show process start times against the sign-in time
and the keeper log. If they were started by autostart, record the D125
evidence as passed. If not, report what failed.

HONESTY RULES FOR THIS REPORT (D8)
- Give every capability exactly one status class:
  QUALIFIED      works end to end with real providers on a real project
  E2E-SYNTH      works end to end, but only with stubs or synthetic data
  IMPLEMENTED    code and unit tests exist, never run end to end
  PARTIAL        some parts built, others missing
  BROKEN/FLAKY   built but known to fail or fail intermittently
  DESIGNED       documented or decided only, no code
  NOT STARTED
  DEFERRED       out of scope for 1.0 or not authorized
- Every QUALIFIED or E2E-SYNTH claim cites an EVIDENCE.md entry with its
  date. If the code has changed since that evidence, mark it STALE
  EVIDENCE and don't count it as qualified.
- Say "unknown" where you don't know. Never estimate a number and present
  it as measured. Label effort sizes as estimates.
- Say whether each item works from the desktop app alone, or needs you
  (Opus) or a terminal.

REPORT STRUCTURE
Write docs/status/STATUS_AUDIT_2026-12-08.md and give me the summary in
your reply.

A. Executive summary (max 10 lines)
   - Can I use NEXUS today to build a feature in one of my own projects
     (not NEXUS itself)? Yes / no / only with your help, and why.
   - The 3 biggest gaps between today and daily use.

B. Capability inventory (table)
   Columns: Area | Capability | Status class | Evidence (ref + date) |
   Works from the app alone? | Gap to done
   Cover at least these areas:
   - supervisor and dispatch
   - principal: interactive and headless
   - workers per frozen provider (Kilo/DeepSeek, Claude Code, Groq via
     the guard)
   - review, merge gate, scope check, integration into canonical
   - goals engine and Chat/Plan/Goal modes
   - every desktop view
   - mobile app and pairing; cross-network route
   - local API
   - privacy guard, boundary plugin, security modes, capability broker
   - owner settings (SETUI)
   - billing modes and budgets (BILLMODES)
   - keys and services in the app (APPCTL)
   - no visible windows (SILENT)
   - portability and first run (PORTABLE)
   - registering and onboarding a NEW non-NEXUS project
   - recovery and crash safety
   - snapshots and promotion
   - observability and cost tracking

C. Owner workflow walkthrough
   Scenario: I have a personal Git project (not NEXUS) and want NEXUS to
   add a feature, start to finish. Walk through every step as it works
   TODAY:
   register project → configure → write mission/goal → plan → workers →
   watch progress → review diff → approve → merge into my project → I push.
   For each step give: how it is done today, whether it works (status
   class), whether it needs you or a terminal, and what is missing.
   Has NEXUS ever done a mission on a project other than itself and the
   small test project? Show the evidence.

D. Broken, flaky or fragile
   Known defects, intermittent failures, manual workarounds still in use
   (e.g. typing runtime ids by hand, an app that only runs as a dev build).

E. Open findings and risks
   Security findings (N1 etc.), technical debt, stale docs (including
   ACCEPTANCE_MATRIX.md), and single points of failure.

F. Waiting on the owner
   Everything blocked on me, in order of what unblocks the most.

G. What's left: two horizons
   H1. OWNER DAILY USE: the smallest set of work that lets me use NEXUS on
       my own projects without you as an intermediary. It may come BEFORE
       1.0-RC. Propose it.
   H2. 1.0-RC: the D127 blockers plus the acceptance matrix (A01–A21,
       V01–V14).
   For each item give: what, status class today, estimated size (S/M/L,
   in missions), dependencies, and who does it (principal / worker /
   owner). Then a proposed sequence for H1 and for H2, and how they
   interleave with the current LIVE_PLAN order (D128).

H. Your recommendations
   Where you would change the current plan or the order, what you would
   cut or defer, and the questions you need me to decide. Challenge the
   plan where you think it's wrong.

I. Measured numbers (measured only)
   Test counts per suite with commit; decisions to date; missions run with
   their accept/reject/rework counts; real provider spend to date if
   recorded (otherwise say "not recorded").
</pasted_content id="db3f">

