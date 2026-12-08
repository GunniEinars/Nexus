<!-- Owner mandate MUTATE2 (MUTATE review and re-ranking), recorded verbatim from the principal session transcript (received 2026-12-08T13:52:21.241Z). Never edit. -->



<pasted_content id="db3f">
MUTATE review. Good work; continue as planned, with these re-rankings:

HIGH (before H1.0 is declared done and before H1.2):
1. inference_guard.py: reconcile with earlier claims (the Groq test
   "admitted by the guard", the adapter freeze "Groq via the guard", plan
   step 3 "DeepSeek through the guard"). Answer plainly: which production
   paths go through the guard today, if any? Are BILLMODES limits and caps
   enforced on worker dispatch, or only on direct guard calls? Correct
   STATUS_AUDIT and any decision text that overstated it (D8). Then
   propose what step 3 really involves.
2. The autonomy "no principal wake-up" assertion: H1.0 isn't done until
   it is proven by a test that fails when the pause is broken (add it to
   the mutation catalogue). Your "show H1.0 working on the live install"
   must include a paused period with pending events and no wake-up.
3. templates/hooks/content-free-guard.js: is it deployed or referenced
   anywhere (Claude Code hooks, Kilo, the installer path)? If live: tests
   plus a mutation entry. If dead: remove it.

MEDIUM: the tampered-task-record test must assert the reason.

Mutation runs: your call how often (per release gate, nightly, or on
changes to safety files). Every catalogued safety area must be killed
before the RC, and the latest survivor report goes in EVIDENCE.
</pasted_content id="db3f">
