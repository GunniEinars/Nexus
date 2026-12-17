"""NEXUS Mobile remote gateway, phase R1 (D52; docs/research/mobile/threat-model.md). Standard library only.

A separate process that listens on **loopback only** and exposes a fixed, narrow route table over the read model of
the local API (`api.Backend`, used in-process). It never proxies or reveals the local API or its token. A private
network path to it (R3) is an owner/workstation decision and is out of scope here.

* **Kill switch.** Remote access is off by default (`enabled: false`); when off, every request gets 503.
* **Pairing.** The owner starts a pairing on the desktop/CLI: a one-time secret (5 minutes, single use) and a
  confirmation code. The device redeems the secret, receives its own device key, shows the confirmation code, and stays
  `pending` until the owner confirms the same code on the workstation. Revocation is immediate.
* **Requests.** Every request is signed with the device key: HMAC-SHA256 over method, path+query, timestamp, nonce
  and the body's SHA-256. Clock window 60 s; nonces are single-use (replay protection); per-device rate limit.
* **Scope.** A device sees only the projects it was paired for.
* **Commands** go into the authoritative inbox as `device:<id>` (D49) and are tiered:
  emergency (stop work) → allowed with a valid device; standard → needs explicit client confirmation (`confirmed`);
  restricted (expenditure, sessions, security) → refused remotely until passkey step-up exists (R5).
* **Audit.** Every decision is appended to `<data root>/remote/audit.jsonl` (no secrets, no message text). Records are
  hash-chained (`seq`, `prev`); `verify_audit()` detects partial edits, deletions, reordering and mid-file truncation.
* **Device sessions.** Confirmation sets `expires_utc` (default 30 days, owner override `device_days`); an expired
  device gets the same undisclosed 401 as an unknown one and the owner renews it.

Device secrets are stored encrypted with Windows DPAPI (current user), so a copied state file is useless elsewhere.
"""
from __future__ import annotations

import base64
import calendar
import contextlib
import ctypes
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PAIRING_SECONDS = 300
CLOCK_WINDOW_MS = 60_000
NONCE_TTL_S = 180
RATE_PER_MIN = 120
# G6d: emergency-tier commands get their own small per-device budget so an exhausted general limit cannot block a stop.
EMERGENCY_RATE_PER_MIN = 20
# G6b: unauthenticated requests (pairing, unknown device, malformed) get a small per-client-address token bucket.
UNAUTH_RATE_PER_MIN = 30
UNAUTH_TABLE_MAX = 4096
DEVICE_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{3,63}")
# G6e: a device pairing is a session, not a permanent credential. The owner can override the lifetime in the remote
# state (`device_days`, an int in 1..365); anything else falls back to this default.
REMOTE_DEVICE_DAYS = 30
# G6g: cross-process serialisation of audit appends is best effort and bounded, so a stuck writer cannot block a
# decision (an audit line is never dropped). If the advisory lock cannot be taken the chain may fork; verify_audit
# reports that fork.
AUDIT_LOCK_TIMEOUT_S = 2.0
_ZERO_HASH = "0" * 64

TIERS = {
    "emergency": {"emergency_stop", "pause", "drain", "stop", "cancel_task", "cancel_principal"},
    "standard": {"resume", "owner_message", "set_priority", "set_task_state", "set_execution",
                 "goal_pause", "goal_resume", "goal_review"},
    "restricted": {"approve", "new_principal_session", "goal_create", "goal_edit", "goal_cancel",
                   "set_model", "set_capacity", "set_runtime_settings"},  # D117 (SETUI: mobile too)
}


def tier_of(kind: str) -> str | None:
    return next((t for t, kinds in TIERS.items() if kind in kinds), None)


# ------------------------------------------------------------------------------------------------ device sessions
def _device_days(state: dict) -> int:
    """G6e: the owner-set device-session lifetime; anything that is not an int in 1..365 means the default."""
    days = state.get("device_days")
    if isinstance(days, int) and not isinstance(days, bool) and 1 <= days <= 365:
        return days
    return REMOTE_DEVICE_DAYS


def _utc(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def _parse_utc(value) -> float | None:
    """Parse the gateway's UTC format to an epoch, or None when it is absent or malformed (fail closed)."""
    if not isinstance(value, str):
        return None
    try:
        return float(calendar.timegm(time.strptime(value, "%Y-%m-%dT%H:%M:%SZ")))
    except (ValueError, OverflowError):
        return None


# ------------------------------------------------------------------------------------------------ G6g audit chain
def _audit_record_lines(data: bytes) -> list[bytes]:
    """Split audit bytes into records, preserving each record's exact bytes without its line terminator.

    A record ends at ``b"\\n"``; one trailing ``b"\\r"`` (legacy text-mode Windows writes) is removed so old and new
    lines hash consistently. A trailing partial line (a crash mid-write) has no terminator and is returned as-is.
    """
    if not data:
        return []
    terminated = data.endswith(b"\n")
    parts = data.split(b"\n")
    if terminated:
        parts.pop()
    out: list[bytes] = []
    for i, part in enumerate(parts):
        followed_by_newline = terminated or i < len(parts) - 1
        if followed_by_newline and part.endswith(b"\r"):
            part = part[:-1]
        out.append(part)
    return out


def _read_last_line(path: Path) -> tuple[bytes, bool] | None:
    """Return ``(exact bytes of the last record, terminated)``, reading from the end in chunks.

    ``None`` means the file is missing or empty (no previous record). ``terminated`` is False for a trailing partial
    line without a line ending (a crash mid-write): its bytes are returned as-is so they can be hashed as the previous
    line, and the caller appends a newline first so the new record stays on its own line.
    """
    try:
        f = open(path, "rb")
    except OSError:
        return None
    with f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        if size == 0:
            return None
        f.seek(size - 1)
        terminated = f.read(1) == b"\n"
        end = size - 1 if terminated else size
        if terminated and end > 0:
            f.seek(end - 1)
            if f.read(1) == b"\r":
                end -= 1
        if end == 0:
            return b"", True  # the file holds only line terminators: the previous record is an empty line
        pos, tail = end, b""
        while pos > 0:
            start = max(0, pos - 4096)
            f.seek(start)
            block = f.read(pos - start)
            idx = block.rfind(b"\n")
            if idx != -1:
                return block[idx + 1:] + tail, terminated
            tail = block + tail
            pos = start
        return tail, terminated


def _lock_audit_file(f) -> bool:
    """Try once to take the cross-process advisory lock; True when held. Stdlib only."""
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock_audit_file(f) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


def verify_audit(path) -> dict:
    """G6g: verify the audit hash chain at ``path`` without raising on content.

    Returns ``{"ok": bool, "records": n, "first_bad": seq | None, "legacy": n}``. Leading unchained lines are accepted
    as a legacy prefix and counted; ``records`` counts chained lines that verified before the first failure, and
    ``first_bad`` is the expected seq at that position (editing record k fails at k+1; deleting or reordering it fails
    at k).

    **Honest limits.** The chain detects partial edits, deletions, reordering and truncation in the middle of the file.
    It does **not** detect truncation of the tail, nor a complete rewrite by a writer with the same identity: such a
    writer can recompute every ``prev`` and ``seq``. Anchoring the head somewhere the writer cannot reach is future
    work.
    """
    try:
        data = Path(path).read_bytes()
    except OSError:
        data = b""
    lines = _audit_record_lines(data)
    if not lines:
        return {"ok": True, "records": 0, "first_bad": None, "legacy": 0}
    idx, legacy, prev_bytes = 0, 0, None
    while idx < len(lines):  # a leading prefix of lines that carry no seq is accepted, not verifiable
        try:
            obj = json.loads(lines[idx].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            obj = None
        if isinstance(obj, dict) and "seq" in obj:
            break
        legacy += 1
        prev_bytes = lines[idx]
        idx += 1
    expected, records = 1, 0
    while idx < len(lines):
        raw = lines[idx]
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            obj = None
        if not isinstance(obj, dict):
            return {"ok": False, "records": records, "first_bad": expected, "legacy": legacy}
        seq = obj.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq != expected:
            return {"ok": False, "records": records, "first_bad": expected, "legacy": legacy}
        want = hashlib.sha256(prev_bytes).hexdigest() if prev_bytes is not None else _ZERO_HASH
        if obj.get("prev") != want:
            return {"ok": False, "records": records, "first_bad": expected, "legacy": legacy}
        records += 1
        prev_bytes = raw
        expected += 1
        idx += 1
    return {"ok": True, "records": records, "first_bad": None, "legacy": legacy}


class UnauthenticatedLimiter:
    """G6b: a per-client-address token bucket for requests that have not authenticated (pairing attempts and
    requests that fail device verification). It is consulted **before** any state-file read or DPAPI work, so a
    flood of unauthenticated requests cannot make the gateway read state or touch DPAPI. Authenticated requests never
    consume it (D26), so a normally working paired device is never throttled by it. The table is bounded: idle
    addresses are evicted and it never holds more than ``max_entries`` addresses.
    """

    def __init__(self, rate_per_min: int = UNAUTH_RATE_PER_MIN, max_entries: int = UNAUTH_TABLE_MAX):
        self.rate = max(0.0, float(rate_per_min)) / 60.0  # tokens per second
        self.capacity = float(max(1, int(rate_per_min)))
        self.max_entries = max(1, int(max_entries))
        self.lock = threading.Lock()
        self._buckets: dict[str, list[float]] = {}  # address -> [tokens, last_refill_epoch]

    def _evict_if_needed(self, now: float) -> None:
        if len(self._buckets) < self.max_entries:
            return
        # A bucket that has refilled to capacity owes nothing and may be forgotten.
        for addr in [a for a, b in self._buckets.items()
                     if b[0] + (now - b[1]) * self.rate >= self.capacity]:
            del self._buckets[addr]
        while len(self._buckets) >= self.max_entries:  # still full: drop the least recently seen address
            del self._buckets[min(self._buckets, key=lambda a: self._buckets[a][1])]

    def _refill(self, address: str, now: float) -> list[float]:
        b = self._buckets.get(address)
        if b is None:
            self._evict_if_needed(now)
            b = [self.capacity, now]
            self._buckets[address] = b
        else:
            b[0] = max(0.0, min(self.capacity, b[0] + max(0.0, now - b[1]) * self.rate))
            b[1] = now
        return b

    def check(self, address: str, now: float | None = None) -> int | None:
        """Return None when a token is available (without consuming it), else the whole seconds until one is."""
        now = time.time() if now is None else now
        with self.lock:
            b = self._refill(address, now)
            if b[0] >= 1.0:
                return None
            if self.rate <= 0:
                return 60
            return max(1, math.ceil((1.0 - b[0]) / self.rate))

    def charge(self, address: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self.lock:
            b = self._refill(address, now)
            b[0] = max(0.0, b[0] - 1.0)


# ------------------------------------------------------------------------------------------------ DPAPI (Windows)
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def protect(data: bytes) -> bytes:
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    out = _Blob()
    if not crypt32.CryptProtectData(ctypes.byref(_blob(data)), "nexus-remote", None, None, None, 0x1, ctypes.byref(out)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def unprotect(data: bytes) -> bytes:
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    out = _Blob()
    if not crypt32.CryptUnprotectData(ctypes.byref(_blob(data)), None, None, None, None, 0x1, ctypes.byref(out)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(secret: bytes, method: str, path: str, ts_ms: int, nonce: str, body: bytes) -> str:
    """The request signature a paired device computes (documented for the PWA, D52)."""
    msg = "\n".join([method.upper(), path, str(ts_ms), nonce, hashlib.sha256(body).hexdigest()]).encode()
    return _b64(hmac.new(secret, msg, hashlib.sha256).digest())


def host_proof(pair_secret: str, host_id: str, device_id: str) -> str:
    """D59: proves to the redeeming device that the host which answered knows the one-time pairing secret the owner
    displayed, and binds that host's id to the new device. The device recomputes it from the secret it scanned."""
    msg = "\n".join(["nexus-host-proof/1", host_id, device_id]).encode()
    return _b64(hmac.new(pair_secret.encode(), msg, hashlib.sha256).digest())


def response_signature(secret: bytes, host_id: str, request_nonce: str, status: int, body: bytes) -> str:
    """D59: every authenticated response is signed with the device key and bound to the request's nonce, so a
    replaced or impersonating host (or a replayed old response) is detected by the device."""
    msg = "\n".join(["nexus-response/1", host_id, request_nonce, str(status), hashlib.sha256(body).hexdigest()]).encode()
    return _b64(hmac.new(secret, msg, hashlib.sha256).digest())


# ------------------------------------------------------------------------------------------------ state
def device_confirmation_code(pair_secret: str, device_id: str, nonce: str) -> str:
    """G6f: a 6-digit code bound to the device that redeemed the pairing secret: HMAC-SHA256 keyed by the secret over
    the device id and a fresh nonce. A second redeemer (a leaked QR) gets a different device id and nonce, so its code
    differs from the one the owner's phone shows; the secret itself is single use."""
    mac = hmac.new(pair_secret.encode(), f"nexus-confirm/1\n{device_id}\n{nonce}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(mac[:4], 'big') % 1_000_000:06d}"


class RemoteState:
    """`<data root>/remote/state.json` (enabled flag, devices, pending pairings) + audit log. Thread-safe."""

    def __init__(self, data_root: Path):
        self.dir = Path(data_root) / "remote"
        self.file = self.dir / "state.json"
        self.audit_file = self.dir / "audit.jsonl"
        self.lock = threading.Lock()
        # G6g: audit appends use their own lock. `audit` can be reached from `_read_nonces` while `self.lock` is
        # held (`_drop_nonces`), and `self.lock` is not reentrant, so the audit path must never take it.
        self._audit_lock = threading.Lock()
        # G6c: single-use nonces are persisted next to state.json so a replay captured before a restart is still
        # refused afterwards. If the file is unreadable the replay history is unknown: fail closed for one clock
        # window (see verify) instead of silently accepting a possible replay.
        self.nonce_file = self.dir / "nonces.json"
        self.start_ms = time.time() * 1000.0
        self._nonces, self._nonce_history_ok = self._read_nonces()
        self._rate: dict[str, list[float]] = {}
        self._emergency_rate: dict[str, list[float]] = {}

    # -- G6c: persisted replay protection -------------------------------------------------------------------
    def _read_nonces(self) -> tuple[dict[str, dict[str, float]], bool]:
        """Return (nonces, history_ok). Missing file = no history yet (ok). Corrupt/unreadable = unknown history
        (not ok), which makes ``verify`` refuse requests older than start + clock window and logs one audit line."""
        if not self.nonce_file.exists():
            return {}, True
        for _ in range(50):
            try:
                text = self.nonce_file.read_text(encoding="utf-8")
            except OSError:  # may be being replaced on Windows: retry
                time.sleep(0.02)
                continue
            except ValueError:  # not decodable as text = corrupt
                break
            try:
                raw = json.loads(text)
                if not isinstance(raw, dict):
                    raise ValueError("nonce file is not an object")
                clean: dict[str, dict[str, float]] = {}
                for dev, seen in raw.items():
                    if isinstance(seen, dict):
                        clean[str(dev)] = {str(n): float(t) for n, t in seen.items()
                                           if isinstance(t, (int, float))}
                return clean, True
            except (ValueError, TypeError):
                break  # definitively corrupt: fail closed now, do not retry a bad file
        try:
            self.audit(event="nonce_history_unreadable")  # fail closed; no secrets
        except OSError:
            pass
        return {}, False

    def _save_nonces(self) -> None:
        """Atomically replace nonces.json (temp file + os.replace), retrying while a reader holds it open."""
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.nonce_file.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(self._nonces), encoding="utf-8")
        for _ in range(50):
            try:
                os.replace(tmp, self.nonce_file)
                return
            except PermissionError:
                time.sleep(0.02)
        raise RuntimeError("remote nonces could not be saved")

    def _prune_nonces(self, seen: dict[str, float], now: float) -> None:
        """Drop nonces older than NONCE_TTL_S and, per device, keep at most RATE_PER_MIN * 3 entries (oldest out)."""
        for k in [k for k, t in seen.items() if now - t > NONCE_TTL_S]:
            del seen[k]
        cap = max(1, RATE_PER_MIN * 3)
        if len(seen) > cap:
            for k in sorted(seen, key=seen.get)[: len(seen) - cap]:
                del seen[k]

    def load(self) -> dict:
        """Missing file = defaults (remote access off). A transient read failure (the file being replaced on Windows)
        is retried, never mistaken for "no devices" (found under load: a paired device was refused with 401)."""
        for attempt in range(50):
            if not self.file.exists():
                return {"enabled": False, "devices": {}, "pairings": {}}
            try:
                return json.loads(self.file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                time.sleep(0.02)
        raise RuntimeError("remote state unreadable")  # fail closed: the request errors, nothing is granted

    def save(self, st: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
        for attempt in range(50):
            try:
                os.replace(tmp, self.file)
                return
            except PermissionError:  # a reader holds the file open for an instant (Windows)
                time.sleep(0.02)
        raise RuntimeError("remote state could not be saved")

    def audit(self, **rec) -> None:
        """Append one hash-chained record (G6g).

        ``seq`` and ``prev`` are computed from the actual last line of the file at append time, never from a cached
        value, because two processes write this file (the gateway and the owner CLI). The append is binary, one
        ``write`` per record with a single ``b"\\n"`` terminator, and is serialised in-process by ``_audit_lock`` (it
        must not take ``self.lock``: see ``__init__``) and, best effort, across processes by an advisory lock on
        ``<remote>/audit.lock``. If that lock cannot be taken within ``AUDIT_LOCK_TIMEOUT_S`` the line is appended
        anyway (a decision is never dropped); a concurrent append may then fork the chain, which ``verify_audit``
        reports. A trailing partial line from a crash is hashed as-is as the previous line, after which the append
        writes the missing newline so the new record stays its own line.
        """
        self.dir.mkdir(parents=True, exist_ok=True)
        record = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
        with self._audit_lock:
            with self._audit_os_lock():
                last = _read_last_line(self.audit_file)
                prefix = b""
                if last is None:
                    prev, seq = _ZERO_HASH, 1
                else:
                    previous, terminated = last
                    prev, seq = hashlib.sha256(previous).hexdigest(), 1
                    if not terminated:
                        prefix = b"\n"  # terminate a crash-partial line so the new record stays its own line
                    try:
                        prior = json.loads(previous.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError):
                        prior = None
                    if isinstance(prior, dict):
                        previous_seq = prior.get("seq")
                        if isinstance(previous_seq, int) and not isinstance(previous_seq, bool):
                            seq = previous_seq + 1
                record["seq"] = seq
                record["prev"] = prev
                line = prefix + json.dumps(record).encode("utf-8") + b"\n"
                with open(self.audit_file, "ab") as f:
                    f.write(line)

    @contextlib.contextmanager
    def _audit_os_lock(self):
        """Best-effort cross-process advisory lock with a bounded wait (stdlib only)."""
        try:
            f = open(self.dir / "audit.lock", "a+b", buffering=0)  # D204: a refused write leaves nothing buffered
        except OSError:
            yield False  # cannot even open the lock file: append anyway
            return
        acquired = False
        try:
            if os.name == "nt":
                f.seek(0, os.SEEK_END)
                if f.tell() == 0:
                    try:
                        f.write(b"\0")  # msvcrt locks a byte range; a lock file needs at least one byte
                        f.flush()
                    except PermissionError:
                        pass  # D204: another writer saw it empty too and already holds byte 0; wait for its lock
            deadline = time.monotonic() + AUDIT_LOCK_TIMEOUT_S
            while True:
                if _lock_audit_file(f):
                    acquired = True
                    break
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.02)
            yield acquired
        finally:
            if acquired:
                _unlock_audit_file(f)
            f.close()

    def verify_audit(self) -> dict:
        """G6g: verify this state's audit chain (see the module-level ``verify_audit``)."""
        return verify_audit(self.audit_file)

    # -- owner side (desktop / CLI) -------------------------------------------------------------------------
    def set_enabled(self, on: bool) -> dict:
        with self.lock:
            st = self.load()
            st["enabled"] = bool(on)
            self.save(st)
        self.audit(event="enabled" if on else "disabled", by="owner")
        return {"enabled": bool(on)}

    def start_pairing(self, name: str, projects: list[str]) -> dict:
        """Returns the one-time secret (for the QR code / link fragment) and the confirmation code. Only hashes
        are stored."""
        if not name.strip() or len(name) > 60 or not projects:
            raise ValueError("a device name (<= 60 chars) and at least one project are required")
        pair_secret = secrets.token_urlsafe(32)
        pid = secrets.token_hex(6)
        with self.lock:
            st = self.load()
            now = time.time()
            st["pairings"] = {k: v for k, v in st.get("pairings", {}).items() if v["expires"] > now}
            st["pairings"][pid] = {"secret_sha256": hashlib.sha256(pair_secret.encode()).hexdigest(),
                                   "name": name.strip(), "projects": sorted(set(projects)),
                                   "expires": now + PAIRING_SECONDS}
            self.save(st)
        self.audit(event="pairing_started", pairing=pid, name=name.strip(), projects=sorted(set(projects)))
        import host
        # G6f: no confirmation code here. It is bound to the device that redeems the secret (see redeem); the owner
        # compares the code the phone shows with `pending_devices()` before confirming.
        return {"pairing_id": pid, "pairing_secret": pair_secret, "expires_in_s": PAIRING_SECONDS,
                "host_id": host.identity(self.dir.parent)["host_id"],
                "confirm_with": "compare the code on the phone with `dcc remote pending`, then `dcc remote confirm`"}

    def pending_devices(self) -> list[dict]:
        """G6f: devices waiting for the owner's confirmation, with the device-bound code each phone displays."""
        st = self.load()
        return [{"device_id": k, "name": v.get("name"), "projects": v.get("projects"),
                 "redeemed_utc": v.get("redeemed_utc") or v.get("created_utc"), "confirmation_code": v.get("confirmation_code")}
                for k, v in st["devices"].items() if v.get("status") == "pending"]

    def confirm_device(self, device_id: str, code: str) -> dict:
        with self.lock:
            st = self.load()
            d = st["devices"].get(device_id)
            if not d or d["status"] != "pending":
                raise ValueError("no pending device with that id")
            if not hmac.compare_digest(d["confirmation_code"], code):
                raise ValueError("confirmation code does not match")
            now = time.time()
            d["status"] = "active"
            d["confirmed_utc"] = _utc(now)
            d["expires_utc"] = _utc(now + _device_days(st) * 86400)  # G6e: a session, renewed by re-confirm/renew
            self.save(st)
        self.audit(event="device_confirmed", device=device_id)
        return {"device_id": device_id, "status": "active"}

    def set_device_days(self, days: int) -> dict:
        """G6e: the owner sets the device-session lifetime for confirmations and renewals from now on (1..365)."""
        if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 365:
            raise ValueError("device_days must be an integer from 1 to 365")
        with self.lock:
            st = self.load()
            st["device_days"] = days
            self.save(st)
        self.audit(event="device_days_set", days=days)
        return {"device_days": days}

    def renew(self, device_id: str) -> dict:
        """G6e: owner-side renewal. Only an active device can be renewed (also when it has already expired)."""
        with self.lock:
            st = self.load()
            d = st["devices"].get(device_id)
            if not d or d.get("status") != "active":
                raise ValueError("no active device with that id")
            expires = _utc(time.time() + _device_days(st) * 86400)
            d["expires_utc"] = expires
            self.save(st)
        self.audit(event="device_renewed", device=device_id)
        return {"device_id": device_id, "status": "active", "expires_utc": expires}

    def revoke(self, device_id: str) -> dict:
        with self.lock:
            st = self.load()
            d = st["devices"].get(device_id)
            if not d:
                raise ValueError("unknown device")
            d["status"] = "revoked"
            d.pop("secret_dpapi", None)  # the key is destroyed, not only disabled
            self.save(st)
        self._drop_nonces(device_id)  # G6c: a revoked device leaves no replay history behind
        self.audit(event="device_revoked", device=device_id)
        return {"device_id": device_id, "status": "revoked"}

    def _drop_nonces(self, device_id: str) -> None:
        with self.lock:
            # Re-read first: another RemoteState instance (the gateway vs the CLI) may have written newer nonces.
            disk, ok = self._read_nonces()
            if ok:
                self._nonces = disk
            self._nonces.pop(device_id, None)
            if ok:
                try:
                    self._save_nonces()
                except (OSError, RuntimeError):
                    pass  # state.json already refuses the device; a stale nonce file cannot authenticate it

    def devices(self) -> list[dict]:
        fields = ("name", "projects", "status", "created_utc", "confirmed_utc", "last_seen_utc", "expires_utc")
        return [{"device_id": k, **{x: v[x] for x in fields if x in v}}
                for k, v in self.load()["devices"].items()]

    # -- device side ----------------------------------------------------------------------------------------
    def redeem(self, pair_secret: str) -> dict:
        h = hashlib.sha256(pair_secret.encode()).hexdigest()
        with self.lock:
            st = self.load()
            now = time.time()
            match = next((k for k, v in st.get("pairings", {}).items()
                          if hmac.compare_digest(v["secret_sha256"], h) and v["expires"] > now), None)
            if match is None:
                raise PermissionError("pairing secret invalid, used or expired")
            p = st["pairings"].pop(match)  # single use
            device_id = f"dev-{secrets.token_hex(5)}"
            device_secret = secrets.token_bytes(32)
            confirm = device_confirmation_code(pair_secret, device_id, secrets.token_hex(16))
            st["devices"][device_id] = {"name": p["name"], "projects": p["projects"], "status": "pending",
                                        "confirmation_code": confirm,
                                        "redeemed_utc": _utc(now),
                                        "secret_dpapi": _b64(protect(device_secret)),
                                        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            self.save(st)
        self.audit(event="pairing_redeemed", device=device_id, pairing=match)
        import host
        ident = host.identity(self.dir.parent)  # D59: the device records which host it paired with
        import hostkey
        proof = host_proof(pair_secret, ident["host_id"], device_id)
        hk = hostkey.ensure(self.dir.parent)  # D59 stage 2: the identity key the device pins
        return {"device_id": device_id, "device_key": _b64(device_secret), "confirmation_code": confirm,
                "status": "pending", "projects": p["projects"],
                "host": {"host_id": ident["host_id"], "name": ident.get("name")},
                "host_proof": proof, "host_key": hk,
                "host_key_signature": hostkey.sign(self.dir.parent, hostkey.pairing_message(
                    ident["host_id"], device_id, proof, hk["key_id"]))}

    def _lazy_expiry(self, device_id: str) -> float | None:
        """G6e: give a pre-expiry active device record an ``expires_utc`` without ever locking it out immediately.

        The owner may have confirmed the device just under the default lifetime ago, so confirmation + days is used
        when it is still in the future; otherwise the device starts a fresh default period from now. Persisted with a
        fresh load under ``self.lock``, because the gateway and the owner CLI can both write state.
        """
        with self.lock:
            fresh = self.load()
            d = fresh["devices"].get(device_id)
            if not d or d.get("status") != "active" or not d.get("secret_dpapi"):
                raise PermissionError("device")
            if d.get("expires_utc") is not None:  # another writer set it first
                return _parse_utc(d["expires_utc"])
            now, days = time.time(), _device_days(fresh)
            confirmed = _parse_utc(d.get("confirmed_utc"))
            candidate = confirmed + days * 86400 if confirmed is not None else None
            expiry = candidate if candidate is not None and candidate > now else now + days * 86400
            d["expires_utc"] = _utc(expiry)
            self.save(fresh)
        self.audit(event="device_expiry_set", device=device_id, legacy=True)
        return expiry

    def verify(self, device_id: str, method: str, path: str, ts: str, nonce: str, signature: str, body: bytes,
               budget: str = "general") -> dict:
        """Returns the active device record or raises PermissionError (never says which check failed to the client).
        ``budget`` selects the per-device request budget ("general" or "emergency", G6d); it only changes which
        counter is consumed and never relaxes any authentication check."""
        if not DEVICE_ID_RE.fullmatch(device_id or "") or not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", nonce or ""):
            raise PermissionError("malformed")
        try:
            ts_ms = int(ts)
        except (TypeError, ValueError):
            raise PermissionError("malformed") from None
        if abs(time.time() * 1000 - ts_ms) > CLOCK_WINDOW_MS:
            raise PermissionError("clock")
        if not self._nonce_history_ok and ts_ms < self.start_ms + CLOCK_WINDOW_MS:
            # G6c fail-closed: the persisted replay history is unknown (corrupt nonce file), so a request whose
            # timestamp could predate this process is refused. This is the same 60 s window as the start-time rule
            # and it ends on its own: honest requests resume once "now" passes start + CLOCK_WINDOW_MS.
            raise PermissionError("clock")
        st = self.load()
        d = st["devices"].get(device_id)
        if not d or d.get("status") != "active" or not d.get("secret_dpapi"):
            raise PermissionError("device")
        secret = unprotect(_unb64(d["secret_dpapi"]))
        if not hmac.compare_digest(sign(secret, method, path, ts_ms, nonce, body), signature or ""):
            raise PermissionError("signature")
        # G6e: check the session expiry only AFTER the signature succeeds. A forged request carrying a known device id
        # therefore cannot fill the audit with `device_expired` lines. The refusal is the same "device" reason as an
        # unknown id, so the client receives exactly the same undisclosed 401 body.
        raw_expiry = d.get("expires_utc")
        expires = _parse_utc(raw_expiry)
        if raw_expiry is None:  # legacy record from before expiry existed: set it lazily, then let the request proceed
            expires = self._lazy_expiry(device_id)
        if expires is None or expires <= time.time():  # a malformed present expiry fails closed
            self.audit(event="device_expired", device=device_id)
            raise PermissionError("device")
        with self.lock:
            now = time.time()
            seen = self._nonces.setdefault(device_id, {})
            self._prune_nonces(seen, now)
            if nonce in seen:
                raise PermissionError("replay")
            seen[nonce] = now
            self._save_nonces()  # G6c: persist the accepted nonce under the lock, atomically
            store = self._emergency_rate if budget == "emergency" else self._rate
            limit = EMERGENCY_RATE_PER_MIN if budget == "emergency" else RATE_PER_MIN
            hits = [t for t in store.get(device_id, []) if now - t < 60]
            if len(hits) >= limit:
                store[device_id] = hits
                raise PermissionError("rate")
            hits.append(now)
            store[device_id] = hits
            st = self.load()
            if device_id in st["devices"]:
                st["devices"][device_id]["last_seen_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self.save(st)
        return {"device_id": device_id, **d}


# ------------------------------------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    backend = None  # api.Backend
    remote: RemoteState = None  # type: ignore[assignment]
    server_version = "NEXUS-remote/1"

    def log_message(self, fmt, *args):  # no URL logging
        pass

    def _send(self, code: int, body, headers: dict | None = None) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        allowed = {"127.0.0.1", "localhost"} | set(getattr(self.server, "extra_hosts", ()))
        return host in allowed

    def _limiter(self) -> UnauthenticatedLimiter | None:
        return getattr(self.server, "request_limiter", None)

    def _client_key(self) -> str:
        """G6b: the bucket key (same key for ``check`` and ``charge``).

        The gateway binds 127.0.0.1 and remote phones reach it through Tailscale Serve, a reverse proxy on this
        machine, so the direct peer is *always* 127.0.0.1 for every remote device. Keying only on the direct peer
        would put the owner's phone and every tailnet attacker in one bucket, letting junk requests lock the owner
        out. Serve's Go reverse proxy *appends* the real peer to X-Forwarded-For, so the **last** comma-separated
        entry is the proxy-added address; earlier entries are client-supplied and must be ignored. We trust the
        header only when the direct peer is loopback, and only if the last entry parses as an IP address; anything
        else falls back to the direct peer. A same-machine process could still forge the header, but such a process
        already has stronger capabilities (it can read/write the state and the DPAPI blobs)."""
        peer = self.client_address[0]
        try:
            if not ipaddress.ip_address(peer).is_loopback:
                return peer
        except ValueError:
            return peer
        forwarded = self.headers.get("X-Forwarded-For")
        if not forwarded:
            return peer
        last = forwarded.split(",")[-1].strip()
        try:
            ipaddress.ip_address(last)
        except ValueError:
            return peer
        return last

    def _charge_unauth(self) -> None:
        """G6b: charge the client-address bucket for a request that did not authenticate."""
        lim = self._limiter()
        if lim is not None:
            lim.charge(self._client_key())

    STATIC_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                    ".css": "text/css; charset=utf-8", ".json": "application/json", ".webmanifest": "application/manifest+json",
                    ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon", ".woff2": "font/woff2"}
    CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
           "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

    def _static(self, rel: str) -> None:
        """The mobile web app's static files (no data, no auth). Only files inside the configured directory."""
        root = getattr(self.server, "static_dir", None)
        if root is None:
            return self._send(404, {"error": "no mobile app configured"})
        rel = rel or "index.html"
        target = (root / rel).resolve()
        if root not in target.parents and target != root or not target.is_file() or target.suffix not in self.STATIC_TYPES:
            target = root / "index.html"  # client-side routes fall back to the app shell
            if not target.is_file():
                return self._send(404, {"error": "not found"})
        data = target.read_bytes()
        if target.suffix == ".webmanifest":
            # D59: one installed app per host. A per-host manifest id lets a phone install the app of several hosts
            # side by side (each with its own origin storage and keys); the name says which host it is.
            import host
            ident = host.identity(self.remote.dir.parent, create=False)
            if ident.get("host_id"):
                try:
                    m = json.loads(data)
                    m["id"] = f"/app/?host={ident['host_id']}"
                    label = str(ident.get("name") or "")[:40]
                    if label and label != "This computer":
                        m["name"] = f"{m.get('name', 'NEXUS')} · {label}"
                    data = json.dumps(m).encode()
                except ValueError:
                    pass
        self.send_response(200)
        self.send_header("Content-Type", self.STATIC_TYPES[target.suffix])
        self.send_header("Content-Security-Policy", self.CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self, method: str) -> None:
        if not self._host_ok():
            return self._send(421, {"error": "unexpected host"})
        # G6b: consult the unauthenticated bucket before any state-file read or DPAPI work, so a flood of
        # unauthenticated requests is refused without touching state or DPAPI. Authenticated requests never charge
        # it, so a normally working paired device is never throttled by it (D26).
        lim = self._limiter()
        if lim is not None:
            retry = lim.check(self._client_key())
            if retry is not None:
                self.remote.audit(event="unauthenticated_rate_limited")
                return self._send(429, {"error": "too many requests"}, {"Retry-After": str(retry)})
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if method == "GET" and (not parts or parts[0] == "app"):
            if not self.remote.load().get("enabled"):
                self._charge_unauth()  # disabled-gateway responses before auth are unauthenticated
                return self._send(503, {"error": "remote access is disabled on the workstation"})
            return self._static("/".join(parts[1:]) if parts else "")
        try:  # D72 (review): a negative or malformed length must never mean "read to EOF"
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._charge_unauth()
            return self._send(400, {"error": "bad Content-Length"})
        if length < 0 or length > 64_000:
            self._charge_unauth()
            return self._send(413, {"error": "body too large"})
        body = self.rfile.read(length) if length else b""
        st = self.remote.load()
        if not st.get("enabled"):
            self._charge_unauth()
            return self._send(503, {"error": "remote access is disabled on the workstation"})
        if parts[:2] != ["r", "v1"]:
            self._charge_unauth()
            return self._send(404, {"error": "not found"})
        rest = parts[2:]
        if method == "POST" and rest == ["pair"]:
            self._charge_unauth()  # every pairing attempt, successful or not, is unauthenticated
            try:
                req = json.loads(body or b"{}")
                return self._send(200, self.remote.redeem(str(req.get("pairing_secret", ""))))
            except PermissionError:
                self.remote.audit(event="pairing_refused")
                return self._send(403, {"error": "pairing refused"})
            except ValueError:
                return self._send(400, {"error": "bad request"})
        # G6d: emergency-tier commands use their own per-device budget. The kind is read from the already-read body
        # only to choose the budget; authentication below is unchanged and mandatory (a forged body fails the HMAC).
        budget = "general"
        if method == "POST" and len(rest) >= 3 and rest[0] == "projects" and rest[2:] == ["commands"]:
            try:
                req = json.loads(body or b"{}")
                kind = req.get("kind") if isinstance(req, dict) else None
            except ValueError:
                kind = None
            if isinstance(kind, str) and kind in TIERS["emergency"]:
                budget = "emergency"
        dev_id = self.headers.get("X-Nexus-Device", "")
        try:
            dev = self.remote.verify(dev_id, method, self.path, self.headers.get("X-Nexus-Timestamp", ""),
                                     self.headers.get("X-Nexus-Nonce", ""), self.headers.get("X-Nexus-Signature", ""),
                                     body, budget=budget)
        except PermissionError as exc:
            if str(exc) != "rate":  # a rate-limited authenticated request already consumed its budget
                self._charge_unauth()
            self.remote.audit(event="request_refused", device=dev_id[:70], reason=str(exc), method=method, path=url.path[:120])
            # Rate limiting and clock skew are not revocations: a phone must not discard its pairing for them
            # (owner-decisions #7, D63). Which credential check failed is still never disclosed.
            if str(exc) == "rate":
                return self._send(429, {"error": "too many requests"}, {"Retry-After": "30"})
            if str(exc) == "clock":
                return self._send(401, {"error": "clock", "server_time_ms": int(time.time() * 1000)})
            return self._send(401, {"error": "not authorized"})
        try:
            code, out = self._route(method, rest, parse_qs(url.query), body, dev)
        except KeyError:
            code, out = 404, {"error": "unknown project"}
        except ValueError:
            code, out = 400, {"error": "bad parameter"}
        self.remote.audit(event="request", device=dev["device_id"], method=method, path=url.path[:120], status=code,
                          command=out.get("_kind") if isinstance(out, dict) else None)
        if isinstance(out, dict):
            out.pop("_kind", None)
        return self._send_signed(code, out, dev, self.headers.get("X-Nexus-Nonce", ""))

    def _send_signed(self, code: int, out, dev: dict, nonce: str) -> None:
        import host
        host_id = host.identity(self.remote.dir.parent)["host_id"]
        data = json.dumps(out).encode()
        secret = unprotect(_unb64(dev["secret_dpapi"]))
        sig = response_signature(secret, host_id, nonce, code, data)
        return self._send(code, out, {"X-Nexus-Host": host_id, "X-Nexus-Response-Signature": sig})

    def _route(self, method: str, rest: list[str], q: dict, body: bytes, dev: dict):
        b, allowed = self.backend, set(dev.get("projects") or [])
        if method == "GET" and rest == ["host"]:
            import host
            ident = host.identity(self.remote.dir.parent)
            import hostkey
            hk = hostkey.ensure(self.remote.dir.parent)
            nonce = self.headers.get("X-Nexus-Nonce", "")
            return 200, {"host_id": ident["host_id"], "name": ident.get("name"), "gateway": "nexus-remote/1",
                         "device": {"id": dev["device_id"], "name": dev.get("name")}, "host_key": hk,
                         # D59 stage 2: proof of the pinned key, bound to this request's nonce
                         "key_check": hostkey.sign(self.remote.dir.parent, "\n".join(
                             ["nexus-host-key-check/1", ident["host_id"], nonce]).encode())}
        if method == "GET" and rest == ["projects"]:
            import host
            ident = host.identity(self.remote.dir.parent, create=False)
            return 200, {"projects": [p for p in b.projects() if p["id"] in allowed],
                         "device": {"id": dev["device_id"], "name": dev.get("name")},
                         "host": {"host_id": ident.get("host_id"), "name": ident.get("name")}}
        if len(rest) < 3 or rest[0] != "projects":
            return 404, {"error": "not found"}
        pid, sub = rest[1], rest[2:]
        if pid not in allowed:
            return 403, {"error": "project not authorized for this device"}
        one = lambda k: (q.get(k) or [None])[0]
        if method == "GET":
            if sub == ["snapshot"]:
                return 200, b.snapshot(pid)
            if sub == ["events"]:
                after, limit = int(one("after") or 0), max(1, min(int(one("limit") or 200), 1000))
                return 200, {"events": b.events(pid, after, limit, one("task"), one("run"))}
            if sub == ["conversation"]:
                return 200, b.conversation(pid, int(one("after") or 0), max(1, min(int(one("limit") or 500), 1000)))
            if sub == ["execution"]:
                return 200, b.execution(pid)
            if sub == ["goals"]:
                return 200, b.goals(pid)
            if sub == ["commands"]:
                return 200, {"commands": b.commands(pid, None, 50)}
            if len(sub) == 3 and sub[0] == "tasks" and sub[2] == "diff" and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", sub[1]):
                out = b.task_diff(pid, sub[1])
                return (200, out) if out else (404, {"error": "no diff"})
            return 404, {"error": "not found"}
        if method == "POST" and sub == ["commands"]:
            try:
                req = json.loads(body or b"{}")
            except ValueError:
                return 400, {"error": "invalid json"}
            kind = req.get("kind")
            tier = tier_of(kind) if isinstance(kind, str) else None
            if tier is None:
                return 400, {"error": "unknown or non-remote command", "_kind": kind}
            if tier == "restricted":
                return 403, {"error": "this command needs the workstation (remote step-up not available yet)", "_kind": kind}
            if tier == "standard" and req.get("confirmed") is not True:
                return 428, {"error": "confirmation required for this command", "_kind": kind}
            cid = req.get("command_id")
            prefix = f"{dev['device_id']}-"
            if not isinstance(cid, str) or not cid.startswith(prefix):
                return 400, {"error": f"command_id must start with {prefix}", "_kind": kind}
            code, out = b.submit(pid, {"command_id": cid, "kind": kind, "args": req.get("args", {})},
                                 issued_by=f"device:{dev['device_id']}")
            return code, {**out, "_kind": kind}
        return 405, {"error": "method not allowed"}

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


class GatewayServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, data_root: Path, port: int = 0, extra_hosts: tuple[str, ...] = (), static_dir: Path | None = None):
        import api
        handler = type("BoundRemote", (Handler,), {"backend": api.Backend(data_root), "remote": RemoteState(data_root)})
        self.request_limiter = UnauthenticatedLimiter()  # G6b: set before serving starts
        super().__init__(("127.0.0.1", port), handler)  # loopback only; a private network path is an owner decision (R3)
        self.extra_hosts = tuple(extra_hosts)
        self.static_dir = Path(static_dir).resolve() if static_dir else None
