<!-- Owner mandate QUALDESIGN (H1.2 qualification design approved with three additions), recorded verbatim from the principal session transcript (received 2026-12-08T18:13:32.350Z). Never edit. -->



<pasted_content id="db3f">
Qualification design approved, with three additions (your call how):
1. The CLI registration of androidcontrol is qualification-only. It does
   not count as H1.6 evidence, which must be done from the app. Until
   H1.4 exists, configure it so NEXUS never merges into its main and
   never pushes.
2. The AndroidControl Low task should prove writes as well as builds: the
   worker adds one trivial unit test, builds and runs it offline, then
   the task is parked or discarded, never merged. Not Mission 1.
3. Containment evidence: from a Low worker context (a stub is fine), show
   refusals for: reading <data root>/credentials, writing ~/.gradle,
   running adb, and running tailscale. The legit toolchain calls succeed
   in the same run (D26). Include it in the H1.2 evidence.
</pasted_content id="db3f">
