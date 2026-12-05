# T8A — Gateway hash-chained audit (G6g) and expiring device sessions (G6e)

## Scope

Changed only:
- `src/command_center/gateway.py`
- `tests/test_gateway.py`
- `reports/T8A.md` (this report)

No change to authentication, signatures, the clock/replay/rate checks, the pairing protocol, the owner CLI, or the
desktop/mobile clients.

## What changed and why

### G6g — tamper-evident audit chain

- Every appended record now carries `seq` (int) and `prev` (64-char lowercase hex SHA-256).
  - `prev` = SHA-256 of the previous line's exact bytes with the line terminator removed (a trailing `\n`, then one
    trailing `\r` so legacy text-mode Windows CRLF lines hash consistently). A missing/empty file uses 64 zeros.
  - `seq` = previous record's `seq` + 1, or 1 when the previous line is legacy/unchained or absent.
- Both values are computed from the **actual last line of the file at append time** inside
  `RemoteState._audit_lock` (a dedicated `threading.Lock`), never from a cached value, because the gateway process
  and the owner CLI write the same file.
- The append is one `open(path, "ab")` + one `write` of `json.dumps(record).encode() + b"\n"`, so a line is atomic
  per record and has no `\r`.
- Cross-process serialisation is best effort: an OS advisory lock on `<remote>/audit.lock` (`msvcrt.locking` on
  Windows, `fcntl.flock` elsewhere) with a bounded wait of `AUDIT_LOCK_TIMEOUT_S = 2.0` seconds. If it cannot be
  taken, the line is still appended (a decision is never dropped); a concurrent cross-process append may then fork
  the chain, which `verify_audit` reports.
- Reading the previous line seeks from EOF in 4 KiB chunks (`_read_last_line`); the whole file is not read per append.
  A trailing partial line without a terminator (a crash mid-write) is returned as-is and hashed as the previous line;
  the append then writes the missing newline first, so the new record stays on its own line.
- `RemoteState.verify_audit()` delegates to module-level `verify_audit(path)`, returning
  `{"ok", "records", "first_bad", "legacy"}` exactly as specified. Leading lines without `seq` are an accepted,
  counted legacy prefix. Empty/missing files verify as `ok=True, records=0, first_bad=None, legacy=0`. Content
  errors never raise.
- The docstring states the honest limits: partial edits, deletions, reordering and mid-file truncation are detected;
  tail truncation and a complete rewrite by a same-identity writer (who can recompute the chain) are not.

The audit append deliberately does **not** take `self.lock`: `_read_nonces()` can call `audit()` while `self.lock` is
held from `_drop_nonces()`, and `self.lock` is not reentrant. `_audit_lock` is initialized before `_read_nonces()` is
called from `__init__`.

### G6e — expiring device sessions

- `REMOTE_DEVICE_DAYS = 30`. Effective days are `state["device_days"]` only when it is an `int`, not `bool`, in
  1..365; otherwise the default.
- `confirm_device` sets `confirmed_utc` and `expires_utc = now + days` in the existing `%Y-%m-%dT%H:%M:%SZ` UTC form.
- `verify` checks expiry **after** the HMAC signature succeeds and **before** nonce/rate bookkeeping:
  - an active legacy record without `expires_utc` is given one lazily under `self.lock` with a fresh `load()`;
    `expires_utc = confirmed_utc + days` when that parses and is still in the future, otherwise `now + days`
    (never an immediate lock-out). It audits `device_expiry_set` (`device`, `legacy: true`, no secrets) and the
    request proceeds;
  - a past or unparseable `expires_utc` audits `device_expired` (device id only) and raises
    `PermissionError("device")`, which `Handler._handle` maps to exactly the unknown-device
    `401 {"error": "not authorized"}` and audits as `request_refused`.
  - Checking after the signature means a forged request carrying a known device id cannot fill the audit with
    `device_expired` lines (recorded in a code comment).
- `renew(device_id)` (owner side) works only on an `active` record (also when already expired); unknown, pending and
  revoked raise `ValueError`. It sets `expires_utc = now + days`, audits `device_renewed`, and returns
  `{"device_id", "status": "active", "expires_utc"}`.
- `devices()` additionally exposes `confirmed_utc` and `expires_utc` when present. `revoke` is unchanged.

## Decisions made alone (and why)

1. **JSON formatting unchanged** (default `json.dumps`, one line). This keeps the existing audit shape and any
   reader stable; compact separators were optional. `seq`/`prev` are appended at the end of the object.
2. **`device_days` lives in the remote state**, exactly as the mission specifies, not in `adcc_settings.py`. The
   owner CLI/desktop wiring for setting it and for `renew` is explicitly out of scope; recorded as follow-up.
3. **Expiry boundary is `expires <= now`** (a request at or after the recorded expiry is refused).
4. **The lazy legacy expiry is computed under `self.lock` with a fresh load** so two writers cannot assign different
   values; the audit line is written just after the state save (outside the state lock) to avoid holding the state
   lock across the bounded audit file lock.
5. **A missing lock file or a failed advisory lock never drops an audit record**; this is the mission's preferred
   trade-off, with fork detection delegated to `verify_audit`.
6. **No new dependency and no Windows-only import at module load**: `msvcrt`/`fcntl` are imported only inside the
   lock helpers.

## Commands and results (all run in this worktree)

Environment note: this worker shell has `ADCC_TASK_ID=T8A`, `ADCC_CONFIG`, `ADCC_STATE_DIR`, etc. set. With only
`DCC_DATA_ROOT`/`ADCC_ROLE` removed, 8 unrelated supervisor/authority tests fail because the worker environment
leaks into them (they expect to run outside a worker). With the full worker environment cleared they pass. The final
runs below use that clean environment; the principal should do the same when re-running.

1. `python -m pytest tests/test_gateway.py -q`
   - `47 passed`, exit code `0` (final gateway state, includes the 19 new G6g/G6e test cases).
2. Full suite, clean worker environment:
   `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID -u ADCC_CONFIG -u ADCC_DONE_FILE -u ADCC_SLOT -u ADCC_STATE_DIR -u ADCC_ATTEMPT -u DCC_PROJECT_ID -u DCC_RUNTIME python -m pytest -q`
   - `531 passed in 326.03s`, exit code `0`.
3. Earlier diagnostic full run with only `DCC_DATA_ROOT`/`ADCC_ROLE` unset:
   - `8 failed, 521 passed in 594.67s`; the same 8 failed when those four files ran alone, and all passed once the
     remaining `ADCC_*`/`DCC_*` worker variables were cleared. This is an environment leak in the harness, not a
     gateway change. All failing tests are outside the T8A scope (`test_authority_commands`, `test_goals`,
     `test_profiles`, `test_security_d72`).
4. `python -m py_compile src/command_center/gateway.py tests/test_gateway.py` — clean.

`git diff main --stat`:

```
 reports/T8A.md                | 156 +++++++++++++++++++++
 src/command_center/gateway.py | 307 +++++++++++++++++++++++++++++++++++++++++-
 tests/test_gateway.py         | 281 ++++++++++++++++++++++++++++++++++++++
 3 files changed, 738 insertions(+), 6 deletions(-)
```

Sample of two chained audit lines produced with a temporary data root (no secrets; the temporary directory was
deleted afterwards):

```
{"utc": "2026-12-05T22:30:03Z", "event": "demo", "n": 1, "seq": 1, "prev": "0000000000000000000000000000000000000000000000000000000000000000"}
{"utc": "2026-12-05T22:30:03Z", "event": "demo", "n": 2, "seq": 2, "prev": "5eeae218ff8000f0a6b3ed44a8b609f3f9a535f1d50c4ef6dc737ff65bb0003a"}
VERIFY {'ok': True, 'records': 2, 'first_bad': None, 'legacy': 0}
```

## New tests

Audit (G6g):
- clean 5-record chain verifies (`records == 5`, `legacy == 0`, first `prev` zeros, seqs 1..5, each later `prev`
  hashes the previous exact line);
- empty/missing file verifies as zero records;
- edit record 3 → `first_bad == 4`, `records == 3`;
- delete record 3 → `first_bad == 3`, `records == 2`;
- swap records 3 and 4 → `first_bad == 3`, `records == 2`;
- two legacy `\r\n` lines then new appends → `legacy == 2`, first chained `prev` = SHA-256 of the last legacy line;
- a crash-partial last line (no terminator) is hashed as-is, the next append terminates it with a newline and keeps
  the new record on its own line; the chain verifies with `legacy == 1`;
- 8 threads over two `RemoteState` instances on one root, 80 appends → contiguous seqs 1..80, chain verifies.

Expiry (G6e):
- fresh confirmed device → `expires_utc ≈ now + 30 d` and the signed request is accepted (D26 positive path);
- `device_days = 7` → `≈ now + 7 d`;
- invalid `device_days` (`0`, `400`, `true`, `"7"`) → 30-day default;
- expired device → same 401 body as an unknown id plus one `device_expired` audit line; a forged request with the
  same known id writes no `device_expired` line;
- legacy active device confirmed 60 days ago → accepted, `expires ≈ now + 30 d`, `device_expiry_set` audited;
- legacy active device confirmed 5 days ago → `expires ≈ confirmed + 30 d`;
- `renew` on an expired device → next request accepted; pending/revoked/unknown → `ValueError`;
- `devices()` exposes `confirmed_utc`/`expires_utc`;
- existing revocation test (key destroyed) still passes.

## Limitations / follow-ups

- The chain cannot detect tail truncation or a full rewrite by the same identity; anchoring the head elsewhere is
  future work (documented in the required docstring).
- Cross-process serialisation is best effort. On a 2 s lock timeout the record is still appended and the chain can
  fork; `verify_audit` reports the fork. In this session the concurrent two-`RemoteState`/8-thread test produced one
  contiguous chain on Windows.
- `renew` and `device_days` are `RemoteState`/state-only; wiring them into `dcc remote`/the desktop is out of scope
  (principal follow-up).
- Tail-truncation detection would need an external head anchor (future).
- The clean full suite took 326.03 s, over the 5-minute heavy-lane threshold (an earlier clean run took 300.31 s).
  No heavy lane was held for these runs.
- Harness observation for the principal: the worker preamble only asks workers to unset `DCC_DATA_ROOT`/`ADCC_ROLE`,
  but `ADCC_TASK_ID`/`ADCC_CONFIG`/`ADCC_STATE_DIR` also change test behaviour in this repository. Consider having
  the test command clear all `ADCC_*`/`DCC_*` worker variables.
