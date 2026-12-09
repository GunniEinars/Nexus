<!-- Owner mandate BACKUP1 (read-only backup preparation), recorded verbatim from the principal session transcript (received 2026-12-08T11:00:29.874Z). Never edit. -->



<pasted_content id="db3f">
Question and preparation: an off-site backup of NEXUS on GitHub.

Read-only for now; push nothing, change nothing.
1. Does the canonical repo (or dcc-auto) have any Git remote today?
2. Its object format (git rev-parse --show-object-format), the size of
   the .git folder, and the number of commits on main.
3. A FULL-HISTORY scan (every commit, not just HEAD) for:
   - API keys, tokens, passwords, private keys, session ids
   - files that must never be committed: privacy/protected_roots.json,
     authorized_corpora.json, a real command_center.json, any state/data
     dir, logs, transcripts
   - client names or real source material
   - large binaries
4. All distinct author/committer names and emails in the history.
5. Which branches you propose to push (I expect canonical main only;
   dcc-auto stays local) and what must never go up.
Report the results, then tell me what to create on GitHub (name, SHA-1
or SHA-256). If the scan finds anything in history, stop and propose
options. Do not rewrite history without my decision.
</pasted_content id="db3f">
