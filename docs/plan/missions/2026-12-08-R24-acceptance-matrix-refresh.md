

## Task section (R24A): refresh the acceptance matrix, principal-authored, executes owner mandate DECIDE8 §9 (documents only)

Delegated mission R24 (principal-authored by the NEXUS principal engineer; it executes owner mandate DECIDE8 §9). Tracked by goal **G-R24-matrix**.

`docs/acceptance/ACCEPTANCE_MATRIX.md` is stale: its rows A01–A20 and V01–V14 predate most evidence. Refresh it from `docs/operations/EVIDENCE.md`, `docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md` (including its dated updates) and `docs/DECISIONS.md` up to D130.

**Rules.**
- Documents only. No code, no tests run other than the docs check, no network.
- Never read any `state/logs` folder, the user profile, OneDrive, Documents, Desktop or Downloads.

1. For each row A01–A20 and V01–V14, set the status to OPEN, SYNTH, PART, REAL or PASS from the evidence.
   - Cite the EVIDENCE.md heading or the D### entry, and keep one line of rationale.
   - Never upgrade a status without a cited record. Where evidence is missing, keep the lower status and say what evidence is missing.
2. **Add a row "A21 Cross-network mobile sync" (D126)**, status OPEN, with its criteria from D126:
   - outbound-only, end to end encrypted, existing protections on top, phone scope unchanged;
   - visible failure and safe queueing;
   - a real phone on another network.
3. **Add a short "RC-blocking" column or marker** using D127 (PORTABLE #1–#6 map to A01, A18, A19 and A21) and the D130 adapter freeze.
4. Keep the file's existing structure. Note at the top: "refreshed 2026-12-08 from EVIDENCE/DECISIONS by R24A (worker); principal review pending".

**Write scope (D102):** `docs/acceptance/ACCEPTANCE_MATRIX.md` and `reports/R24A.md` only.

**Check:** `python -m pytest tests/test_docs_integrity.py`.

Commit with explicit paths; report; done file; stop.
