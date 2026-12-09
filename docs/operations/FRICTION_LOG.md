# Friction log

Where NEXUS did not carry a mission on its own: each time the principal or the owner had to step in, work around
something, or found a gap. Owner mandate M1ACC (item 3) started it with AndroidControl Mission 1. It is the input to
CP10 (must-fix items) in `docs/plan/READY_PLAN.md`; the CP9 owner trial adds to it.

Per entry: **what happened**, **who stepped in and how**, **where it gets fixed** (a READY_PLAN checkpoint, a decision
or a finding). Cost is shown per mission as READY2 E asks; "not measured" means exactly that.

## Mission 1: AndroidControl (`androidcontrol`, merges only into `nexus/integration`, never `main`, no push)

| Task | Worker | Dispatched → done | Principal work | Measured cost |
|---|---|---|---|---|
| M1-A: extract `ReportFormat` + 6 unit tests | DeepSeek flash, Low | 2026-12-09 18:05:55 → 18:09:26Z (3.5 min) | Spec; line-by-line review; Low rerun (BUILD SUCCESSFUL, 6/6, 105 s); manual merge as `d5f7e31` | DeepSeek: 21 steps; 35,924 input, 8,979 output, 9,078 reasoning, 856,832 cache-read tokens (measured, content-free `usage.observed` events); Kilo's cost figure $0.0188 (estimated, Kilo price table). Balance before/after and Claude usage: not measured (CP12) |
| M1-B: timestamped export name + 3 unit tests, README, CHANGELOG | DeepSeek flash, Low | 2026-12-09 18:15:08 → 18:32:40Z (17.5 min; worker CPU 478 s) | Spec; review; Low rerun (BUILD SUCCESSFUL, 9/9, 130 s, after waiting for the promotion's host lane); manual merge as `e0efbdb` | DeepSeek: 19 steps; 31,870 input, 5,023 output, 3,610 reasoning, 597,632 cache-read tokens (measured); Kilo's cost figure $0.0118 (estimated). Balance and Claude usage: not measured (CP12) |
| Owner edit: `CLAUDE.md` line 70 | Principal, on the owner's instruction (M1ACC 1) | 18:55Z | Committed as `23d4de2`, authored as the owner | — |

**Mission 1 total (workers):** 40 steps; 67,794 input, 14,002 output, 12,688 reasoning tokens; Kilo's cost figure
$0.0305 (estimated). Principal (Claude) usage: not measured.

### Where someone had to step in

| # | What happened | Who stepped in, how | Fix goes in |
|---|---|---|---|
| F1 | **Worker commits use the wrong identity.** The worker's commits are authored `NEXUS worker M1-A <worker@nexus.invalid>` with no `NEXUS-Task` trailer, not the D142 identity (`NEXUS (<role>)`, the owner's noreply email, trailer) | Principal rebuilt the reviewed tree by hand (`git commit-tree` with the D142 author and committer, then a fast-forward `update-ref` of `nexus/integration`) and checked the tree was identical to the reviewed commit | H1.3/H1.4 (D142 implementation), CP2/CP3 |
| F2 | **The worker's report file was committed into the owner's repository** (`reports/M1-A.md`): NEXUS's standing report convention lands in the target project | Principal left it out of the merge (the code commit alone was taken) | CP3 (H1.4 merge path: task reports stay in NEXUS state, never in an owner repository) |
| F3 | **No merge path into an owner project's integration branch.** Accepting a task means a hand-made commit plus `dcc orch androidcontrol set M1-A MERGED` | Principal, from the terminal | CP3 (H1.4 owner approval and local merge) |
| F4 | **Tasks are written and registered from the terminal** (spec file in the principal's scratch folder, `dcc orch … new` with scopes and model by hand), and completion is watched by polling `tasks.json` | Principal | CP2/CP3 (missions from the app's Principal view; READY2 A) |
| F5 | **Per-mission cost is not shown.** First recorded as unavailable; corrected the same day: token counts per model step are already in the content-free event store (numbers only), but nothing adds them up per mission or shows them in the app, the DeepSeek balance is not read, and the principal's Claude usage is not attributed to a mission | Principal summed the store's numbers by hand for this log | CP12 (owner mandate COST), before CP9 |
| F6 | **The heavy-lane rule was bypassed** by the principal's own verification run: `dcc orch <project> sandbox` starts `orch.py` without the data root, so `sandbox_run` skipped the host heavy lane, and the Gradle rerun ran alongside the full gate of `957c748` | Principal noticed the lane was held by the gate while the sandbox ran; fixed with a test and a mutation entry (FINDINGS G26) | Fixed (G26) |
| F7 | **The project's own `CLAUDE.md` predates NEXUS** (says the folder is not a Git repository; names the old export file) | Each task prompt overrides the first point; the owner authorized the principal to update line 70 as an owner edit (M1ACC item 1) | Owner's call; H1.3 project setup could flag a stale project rules file |
| F8 | **A dependency had to be satisfied by hand:** M1-B depends on M1-A, which only counts once its state is `MERGED`, set manually because of F3 | Principal | CP3 (same as F3) |
| F9 | **A worker's waiting time is invisible.** M1-B took 17.5 min against M1-A's 3.5 min for a smaller change. It may have waited for the host heavy lane held by the G26 gate, but nothing content-free (events, run record) shows a lane wait, so the cause cannot be confirmed without reading the transcript | None; recorded as unexplained | With D149 gate-wait visibility: show worker lane waits as events and in the app |
| F10 | **The project's `CLAUDE.md` also says "No unit/instrumentation tests exist"** (line 26), stale since M1-A added `ReportFormatTest` | Not edited: only line 70 was authorized | Owner's call |
| F11 | **No handover route for the built APK.** The tested APK sits in a Low sandbox folder that housekeeping may remove; the principal copies it to a stable folder and hands the path and install steps over in text | Principal | CP5 / H1.6 (build artifacts shown in the app with their commit and checksum) |
