<!-- Owner mandate GITID, recorded verbatim from the principal session transcript (received 2026-12-08T10:44:59.047Z). Never edit. -->

Git identity for my commits:
  user.name  = GunniEinars
  user.email = 194919830+GunniEinars@users.noreply.github.com

Set it globally on this machine (git config --global); this is my machine
identity from now on.

Commits made by NEXUS agents in my projects must be distinguishable from
mine: use the author name "NEXUS (<role>)" — e.g. "NEXUS (principal)" or
"NEXUS (DeepSeek worker)" — with my noreply email, plus a trailer with the
task id (e.g. "NEXUS-Task: M1-A"). The first AndroidControl commit is mine
(my identity, no NEXUS author).

Also: when vitest is rerun, identify which tests failed under load in the
first run (rerun alongside pytest if needed) and record them as a
flakiness finding. Don't block this gate on it.
