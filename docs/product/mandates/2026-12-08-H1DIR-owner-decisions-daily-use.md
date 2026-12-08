<!-- Owner mandate H1DIR, recorded verbatim from the principal session transcript (2026-12-08). Never edit; interpretations go to docs/DECISIONS.md. -->



<pasted_content id="db3f">
OWNER DECISIONS ON THE STATUS AUDIT (7ad2778) AND H1 DIRECTION, 2026-12-08

DECISIONS (record as D136+ and in LIVE_PLAN)
1. H1 (owner daily use) comes before H2. The phone route, Tailscale and
   PORTABLE work are deferred until H1 is qualified. Exception: the
   THREAT_MODEL §7 wording fix below (docs only).
2. Merging into owner projects: NEXUS merges only into a per-project
   integration branch (e.g. nexus/integration). My approval in the app
   merges it into main LOCALLY. NEXUS never pushes on its own. Pushing is
   an explicit owner action from the app (decision 5).
3. Workers must be at Low before NEXUS touches any of my personal projects.
4. A freeze must be real. Build one owner switch, "Pause all autonomy",
   that stops auto_architect wake-ups, dispatch and guarded continuation
   for every project and every principal, including dcc-auto's. It is
   persisted, audited and shown clearly in the app. Running tasks finish
   or stop through owned cancellation; nothing new starts.
5. Git is a first-class part of projects in the app:
   - register a project from an existing local repo, or clone from a URL
   - show branch, uncommitted changes, remote, and ahead/behind
   - fetch/pull from the app; missions start from an up-to-date base
   - integration branch + approval (decision 2)
   - owner Push button: shows exactly which commits and where, needs my
     confirmation, audited. Never triggered by an agent.
   - refuse to merge into a checkout with uncommitted owner changes, and
     say why
   - authentication uses the existing Git credential helper (Git
     Credential Manager). NEXUS stores no GitHub token of its own.
   - add to the findings register: same-user Medium agents (incl. the
     principal) could use stored Git credentials until the principal is
     at Low.

H1 ORDER
H1.1 Integrate R22A, R23A, R24A, R24B and R25A into canonical. R23A, R24A,
     R24B and R25A may go now (gated). R22A waits for my review. Send this
     package first:
     - diff of the key-entry UI, the Tauri command and the credstore path
     - proof the key never passes through the local API (51800) or the
       mobile gateway
     - proof it is never written to logs, the command log, audit files,
       localStorage/sessionStorage or crash output
     - the password field is cleared after save, the key never goes back
       to the UI (only "set" or last-4), and remove works
     - tests for all of the above, legit path included (D26)
H1.0 The "Pause all autonomy" switch (decision 4), with tests: paused means
     no wake-up and no dispatch; unpaused, the legit path resumes.
H1.2 Workers at Low by default (D136):
     - FIRST inspect the owner project (below) read-only and report its
       toolchain (language, build system, JDK/Gradle/Android SDK versions
       and locations, existing tests). Low qualification must cover that
       toolchain as well as NEXUS's own.
     - link node_modules read-only; do NOT relabel it. Redirect Vite and
       Vitest caches to a Low-writable folder inside the worktree. Do the
       same for Gradle (GRADLE_USER_HOME or project cache under the
       worktree) and any Android build caches.
     - the Low PATH gets only the specific toolchain folders needed (Node,
       JDK, Gradle, Android SDK tools as required), never my full PATH. A
       test checks the Low PATH against an explicit allowlist (no
       tailscale, no adb unless I approve it separately).
     - workers never talk to a physical device (no adb install/shell).
       Installing on the device is mine.
     - qualify one Python task, one desktop (vitest) task and one build
       + unit-test task on the owner project at Low before switching over.
H1.3 Project setup entirely in the app, including the Git features in
     decision 5: register/clone, autonomy settings, worker tool, build and
     test commands, integration branch. No file edits.
H1.4 The owner approval step: review the integration branch diff and test
     results in the app, approve → local merge to main, or reject with a
     note back to the principal. Then the optional owner Push.
H1.5 + H1.7 A stable built desktop app (no installer, user space only) with
     a Start-menu shortcut, plus updating NEXUS from the app: snapshot →
     test gate → promote → restart services and the app, with no
     hand-typed ids. The built app is part of what gets updated.
H1.6 Qualification on my project, from the app alone.
     Project: AndroidControl, an Android app for the head unit in my
     truck. Source: C:\Users\goe\Build\AndroidControl. Work on a CLONE
     (e.g. C:\Users\goe\Build\AndroidControl-nexus); never modify the
     original. I run it, you watch and only intervene if I ask.
     - Mission 1 (qualification): something tests can verify, e.g. add
       unit tests for the existing logic plus one small improvement. Propose
       it after the toolchain inspection; I approve the mission.
     - Mission 2 (after qualification): Bluetooth audio stutter on the
       device. Research first: Wi-Fi/Bluetooth coexistence, Wi-Fi and
       Bluetooth background scanning, battery/power optimisation, A2DP
       codec, and which of these an app can change with the permissions it
       has. Then propose small changes I test in the truck. Success is my
       in-truck test, not a unit test. Don't claim a fix without it.
     - Evidence: the whole flow from registration to my approval, local
       merge and push, every step done in the app, plus a list of every
       friction point I hit.

SMALL ITEMS (fit them in)
- The keeper status shows deliberately stopped projects as "ok". Show them
  as "stopped (by owner)".
- THREAT_MODEL §7: the tailscale CLI block is defence in depth, not a
  boundary (a same-user process can reach tailscaled's LocalAPI, run a
  renamed binary, or script it). The controlling mitigations are the ACL
  and the drift check. When Tailscale is not installed, the drift check
  reports "remote: not configured, local-only" as a normal state.
- Be clear in reports about which principal did what (canonical vs
  dcc-auto).

REPORTING
After each H1 step, report what was done, the evidence, which repo it is
in, and the test counts (D8). Send the R22A package and the AndroidControl
toolchain report before acting on them. After H1.6, update STATUS_AUDIT
with the new status classes.
</pasted_content id="db3f">

