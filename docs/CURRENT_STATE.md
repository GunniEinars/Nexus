# Current state (2026-12-05 late evening, security checkpoint 2)

> **2026-12-09:** live runtime moves to `c26f096` (D151–D154) on promotion; workers at Low by default (D150); status in `docs/status/STATUS_AUDIT_2026-12-09.md`; plan in `docs/plan/READY_PLAN.md`.


- **Runtime:** `a56b10732e8d` (507 passed during promotion). The supervisors and the local API run on it. The API now
  runs detached from the promoted runtime (port 51800, health reports `stale: false`).
- **Security (D72–D77):**
  - live state labels applied (D75): a Low probe was denied on all 22 targets;
  - capability broker for Low workers (D76), qualified in a real run (Q4);
  - mode1-preview workers at Low, qualified with real Kilo/DeepSeek workers (Q2–Q4);
  - safe integration; msys guard (N5);
  - N6 (Store-Python escapes owned jobs) fixed by the descendant sweep.
  - Mode 0 is the default.
  - **Open:** N1 against Medium agents and the principal; principal verbs in the broker; principal at Low (owner
    decision); credential exposure between Low agents; the re-review.
- **Delegated:** T6 and T7 integrated (gateway, API and mobile hardening; re-pair notice; API runtime indicator;
  stale-API warning).
- **Tests:** pytest 512, vitest 604 (+1 skipped), tsc clean.

---

---

Older history: `docs/archive/current-state/CURRENT_STATE_HISTORY_TO_2026-12-05.md` (archived 2026-12-14, nothing deleted).
