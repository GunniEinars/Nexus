# NEXUS status audit v2, 2026-12-09

**Scope.** What changed since `STATUS_AUDIT_2026-12-08.md` (v1, canonical `7ad2778`). The same status classes and
evidence rules apply (D8): QUALIFIED, E2E-SYNTH, IMPLEMENTED, PARTIAL, BROKEN/FLAKY, DESIGNED, NOT STARTED, DEFERRED,
and STALE EVIDENCE. Anything not listed here is unchanged from v1.

**Repositories.**
- Canonical `main` is `cdf0062` (D151, gated). The batch `0084185` (D152–D154, branch `integ/guards`) is in its gate
  as this is written.
- The off-site backup is GitHub `GunniEinars/Nexus` (private). It is at `0f36ea2`; later pushes wait for the owner's
  allow rule (RESUME A).
- The live runtime is `14cc47a76f46` (H1.2).

## A. What moved

| Area | v1 (2026-12-08) | Now | Evidence |
|---|---|---|---|
| H1.0 "Pause all autonomy" | IMPLEMENTED | **QUALIFIED** | Live paused period with a pending trigger, a supervisor restart while paused, and a wake on resume (EVIDENCE "H1.0 live demonstration"); catalogued mutations killed |
| H1.1 Integrate R22A–R25A | Done in dcc-auto | **Done in canonical, deployed** | R22GO conditions (EVIDENCE "R22GO"); promoted |
| Workers at Low by default (H1.2) | PARTIAL (synthetic toy only) | **QUALIFIED** for Python, desktop vitest and an Android offline build plus unit test on an owner-project clone; **default switched**; dcc-auto and nexus-r6-units run at Low | EVIDENCE "H1.2 qualification" (D150); principal re-runs at Low |
| Containment at Low | — | **QUALIFIED**: credentials, `~/.gradle` and the SDK refused; adb and tailscale by name refused. adb by full path: **BROKEN** at H1.2, fixed by D154 labels (deploy pending) | Containment probe; `tests/test_hostlabels.py` |
| Test gates | Principal-run, concurrent with other work | **QUALIFIED**: serial host lane (D144); adaptive to load, with isolated reruns of load-related failures (D149) | Gates passed at 31–86 % CPU with the load and settings recorded |
| Safety checks as evidence (D146) | Not measured | **49 catalogued mutations**: 33 killed as of D151; 16 new ones in the running batch. Several vacuous checks found and fixed | EVIDENCE "D146 mutation run" |
| Out of credit (D148) | — | **IMPLEMENTED** (stub tests, catalogued); no live refusal yet | `tests/test_credit.py` |
| Inference guard / BILLMODES | "Groq via the guard" | **Corrected (D147):** no production path uses the guard; caps are not enforced on worker dispatch. The current spend cap is the owner's prepaid DeepSeek balance (D148) | D147 |
| Global Kilo footprint (D151) | NEXUS plugin and `ask` installed globally (D122) | **Removed**; verified by the owner's `kilo debug config` check (RESUME B) | EVIDENCE "KILOSCOPE" |
| Worker isolation from the owner's global Kilo config (D151) | — | **IMPLEMENTED**, gated (`cdf0062`), deploy with the guards batch | `tests/test_kilo_isolation.py`; `kilo debug config` probes |
| Other projects' protected locations (D152) | — | **IMPLEMENTED** (gate running): hashed lists, every bypass form normalised, fail closed with an owner alert | `tests/test_protected_lists.py` |
| Target repositories' own guards (D153) | — | **IMPLEMENTED** (gate running) | `tests/test_project_guards.py`; `kilo debug config` precedence probe |
| Hard labels and owner alerts (D154) | — | **IMPLEMENTED** (gate running); live application after deploy | `tests/test_hostlabels.py` (real Low children) |
| Off-site backup | None | **QUALIFIED**: private GitHub with full history; bundle verified by the owner on USB (SHA-256 match) | EVIDENCE "BACKUP2 execution", "BACKUP" |
| AndroidControl clone | — | Ready: `C:\Users\goe\Build\AndroidControl-nexus`, `origin` on GitHub at `b3680f1`; registered qualification-only | EVIDENCE "AndroidControl-nexus" |

## B. Newly found broken or fragile

- **adb by full path ran at Low** (H1.2 probe). Fix: D154 labels (deploy pending). Not a boundary before that.
- **G24: vitest starved under load.** It had 13 suites unreported in one run. Mitigated by D144/D149; one
  load-sensitive gateway test is noted.
- **Vacuous checks.** These checks could not fail (D146), and are fixed:
  - the path-boundary fail-closed check;
  - the tailscale.exe case;
  - the credentials CLI test;
  - the gateway signature;
  - the merge-gate "head moved" branch;
  - the Low tailscale deny;
  - the autonomy wake-up;
  - the R22GO key check;
  - the credential routing (a real survivor).
- **The Low default narrows dcc-auto.** Rust (`src-tauri`) tasks are refused at Low (RESUME 8); the principal does
  Rust changes.
- **Principal pushes are blocked** by the session's permission classifier; the owner adds an allow rule (RESUME A).
- **Process slips,** each fixed with a guard:
  - shell heredocs turning `\b`/`\a`/`\0` into control characters (a guard test now covers tracked text);
  - editing the tree during a gate, which invalidated it (it was rerun clean, and gates now require a fully clean
    tree);
  - test runs during a gate (conftest now enforces the lane).

## C. Stale evidence (re-run before "ready")

- **Medium workers, the D119 external allowlist and ACP runs.** Their Kilo configuration changed (D151: isolated
  config home, a complete NEXUS config). The last live runs predate it.
- **Sign-in check (D125, 2026-12-08).** The keeper now also runs the label pass (D154).
- **Visual checkpoint 64/64 (2026-12-08).** New banners since (gate waiting, credit, owner alerts) and Settings
  changes.
- **Inherited from v1, still stale:**
  - the goals engine, and the Chat/Plan/Goal modes (LQC 2026-12-05);
  - the capability broker (Q4 2026-12-05);
  - the ACP transport (QACP1 2026-12-07);
  - new-project registration from the app (R6 2026-12-04).
- **Out of credit:** never seen live.

## D. Unchanged gaps to daily use

- **Project setup from the app (H1.3).** Git first-class, the integration branch, build/test commands.
- **Owner approval → local merge to main → owner Push (H1.4).**
- **A stable built app with a Start-menu shortcut (H1.5), and updates from the app (H1.7).**
- **Qualification from the app on an owner project (H1.6).**

See `docs/plan/READY_PLAN.md`.
