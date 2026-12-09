<!-- Owner mandate BACKUP2 (ownership, off-site route, push authorization, gate serialization), recorded verbatim from the principal session transcript. Never edit. -->

Decision (pasted, received 2026-12-08T11:29:09.799Z):



<pasted_content id="db3f">
Backup decision (BACKUP1), owner confirmation:

OWNERSHIP: NEXUS is my own personal tool. I conceived and built it myself,
for my own use; it is not a Verkís project and was not commissioned by
anyone. I use it for my development work, including the Verkís work I am
asked and authorized to do, and for my private projects. Record this as an
owner decision and update NOTICE.md accordingly: owner-confirmed, private,
all rights reserved, no licence granted, not for distribution. The "do not
push before confirmation" condition is now satisfied for a PRIVATE
repository only.

OFF-SITE ROUTE: Option A, a private GitHub repo with full history.
- Remote: <PASTE REPO URL> (private, empty, SHA-1).
- Push canonical main and tag baseline/extraction-cf7f226 only. Never push
  dcc-auto, integ/*, the other local branches, dccauto/* refs, ~/.dcc, or
  gitignored files.
- The history stays as it is (Option B rejected: it breaks cited commit
  ids). If GitHub refuses the push because of the email in history, stop
  and tell me; don't change history.
- FIRST PUSH: one-time authorization for you to run it once the gate below
  is green. Report the output and confirm with `git ls-remote`.
- STANDING PERMISSION (record as a decision, scoped exactly): after that,
  you may push canonical main to this one remote only, and only after a
  full green gate. This is the backup exception to "never push". It does
  not cover any other repo, branch, remote, or force-push, and never
  applies to my own projects (those stay owner Push only).
- Also create a full-history bundle once (git bundle create … main
  baseline/extraction-cf7f226, then git bundle verify), in a folder I'll
  name, and give me the path, size and SHA-256. I'll keep it on an
  external drive as a second copy.

TEST GATES:
- Gates never run concurrently. pytest and vitest run serially through the
  heavy lane, including your own gate runs. Set the vitest pool size and
  timeouts for this machine, and enforce that a gate can't start while
  another heavy job is running. Record the 13-suite starvation as the
  flakiness finding, with the cause.
- Rerun vitest on its own on 0323a16. If it's green, promote as planned,
  then do the first NEXUS push.
</pasted_content id="db3f">

Owner follow-up in their own words, giving the remote (received 2026-12-08T11:30:23.056Z, mid-turn):

https://github.com/GunniEinars/Nexus.git
