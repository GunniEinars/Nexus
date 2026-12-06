# Independent security and architecture review — instructions for the reviewer

Prepared for the owner to start in a **separate session** (owner mandates SEC §11, SECDEC §8, PYRT §4, PERSIST §7). The
reviewer must be independent of the NEXUS principal that built the remediation: a fresh session with no shared
conversation context.

## How the owner starts it

1. Open a new Claude Code session (or another reviewer) in `C:\Users\goe\Build\AI Development Command Center`.
2. Paste the prompt in the next section.
3. The review needs no provider routes beyond the reviewer's own session, and no installation. It is read-only on live
   state. Experiments run only in scratch folders.

## Prompt to give the reviewer

> You are an independent security and architecture reviewer for NEXUS (a local-first Windows AI engineering command
> center). Do not trust the authors' conclusions: verify them against code, tests and evidence. Read, in order:
> 1. `AGENTS.md`;
> 2. `docs/security/THREAT_MODEL.md` (especially §6a, security profiles);
> 3. `docs/acceptance/SECURITY_REREVIEW_PACKAGE_2026-12-06.md` (the claims under review);
> 4. `docs/acceptance/SECURITY_ARCHITECTURE_REVIEW_PACKAGE.md` (the original review, unchanged);
> 5. `docs/security/FINDINGS_REGISTER.md`;
> 6. `docs/DECISIONS.md` D72–D86;
> 7. `docs/security/EVIDENCE_SECURITY.md`.
>
> Then:
> - **(a)** For every finding G1–G20 and N1–N6, decide whether the stated classification holds: fully remediated,
>   restricted workers only, partially mitigated, outstanding, deferred to Mode 2, or accepted. Cite file and line
>   evidence.
> - **(b)** Attack the `restricted-workers` boundary as a Low-integrity worker, in scratch environments only (use the
>   test fixtures: `tests/conftest.py` `make_env`, `lowil.spawn_low`). Try to:
>   - read or write labelled state, the API token or the key blobs;
>   - write the trusted worktree;
>   - forge a broker issuer or call an owner-only verb;
>   - bypass safe integration (hooks, fsmonitor, filters, `.gitattributes`, symlinks, submodules, unsafe paths);
>   - squat the msys namespace;
>   - escape the owned job.
> - **(c)** Review the gateway (T6, T8A, D84) and run `docs/operations/probes/qualify_mobile_gateway.py`. It enables
>   remote access on loopback only and disables it at the end.
> - **(d)** Review the provenance chains:
>   - `src/command_center/agentgit.py` (D79);
>   - `src/command_center/agentpython.py` and `src/command_center/sigstore_min.py` (D83). Check the verifier's
>     claims and stated limits.
> - **(e)** Confirm that no document presents `restricted-workers` as Mode 1, and that N1 is stated as open against
>   Medium-integrity agents.
>
> Rules:
> - Never read `<state>/logs/`.
> - Never modify `~\.dcc` live state, labels, runtimes or the agent tool copies.
> - No billed provider calls, no installation, no push.
> - Terminate only processes you started.
>
> Deliver `docs/acceptance/INDEPENDENT_REVIEW_REPORT_<date>.md` with:
> - each finding's verdict (agree or disagree, with evidence);
> - new findings with severity, reproduction steps and the profile affected;
> - an overall statement on whether any production-security claim is justified.

## What the review does not need from the owner

Nothing beyond starting it. If the reviewer needs the gateway enabled beyond the probe, a real phone, or a second host,
it must write the request into its report instead of acting.

## After the review

The NEXUS principal reconciles the register with the verdicts and fixes confirmed findings. No production-security
claim is made until the reviewer's verdicts support it.
