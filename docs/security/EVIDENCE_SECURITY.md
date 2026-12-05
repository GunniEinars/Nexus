# Security evidence record (SEC; D72)

Separate from docs/operations/EVIDENCE.md. Every entry distinguishes **unit/integration evidence** (NEXUS's own
checks behave) from **OS or end-to-end evidence** (a boundary holds against the threat).

## 2026-12-05 — batch 1 (D72-a, b, e, f, g, h, i)

- **Unit/integration:** `tests/test_security_d72.py`, 15 passed:
  - state config cannot grant owner-authority keys;
  - agent CLI refused for approve, set_model, set_capacity and new_principal_session, while the owner CLI works;
  - an agent-issued `approve plan:` is rejected at the executor and the hold stays;
  - dispatch denies unauthorized providers and allows the authorized ones;
  - 8 malformed or non-loopback endpoints are refused and 3 legitimate forms accepted;
  - the gateway answers a negative Content-Length with 413 and a malformed one with 400, before reading;
  - `dcc remote` administration is refused inside agents, while the owner's status works.
- **OS / end-to-end:** none yet. The agent-facing checks are **cooperative**: an agent can clear `ADCC_ROLE`, read the
  API token (N1) or write `<state>` (G1). Boundary evidence is expected from track T1.
