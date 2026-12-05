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
* **Audit.** Every decision is appended to `<data root>/remote/audit.jsonl` (no secrets, no message text).

Device secrets are stored encrypted with Windows DPAPI (current user), so a copied state file is useless elsewhere.
"""
from __future__ import annotations

import base64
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

TIERS = {
    "emergency": {"emergency_stop", "pause", "drain", "stop", "cancel_task", "cancel_principal"},
    "standard": {"resume", "owner_message", "set_priority", "set_task_state", "set_execution",
                 "goal_pause", "goal_resume", "goal_review"},
    "restricted": {"approve", "new_principal_session", "goal_create", "goal_edit", "goal_cancel",
                   "set_model", "set_capacity"},
}


def tier_of(kind: str) -> str | None:
    return next((t for t, kinds in TIERS.items() if kind in kinds), None)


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
class RemoteState:
    """`<data root>/remote/state.json` (enabled flag, devices, pending pairings) + audit log. Thread-safe."""

    def __init__(self, data_root: Path):
        self.dir = Path(data_root) / "remote"
        self.file = self.dir / "state.json"
        self.audit_file = self.dir / "audit.jsonl"
        self.lock = threading.Lock()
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
        self.dir.mkdir(parents=True, exist_ok=True)
        rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
        with open(self.audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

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
        confirm = f"{int.from_bytes(hashlib.sha256(('confirm:' + pair_secret).encode()).digest()[:4], 'big') % 1_000_000:06d}"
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
        return {"pairing_id": pid, "pairing_secret": pair_secret, "confirmation_code": confirm,
                "expires_in_s": PAIRING_SECONDS, "host_id": host.identity(self.dir.parent)["host_id"]}

    def confirm_device(self, device_id: str, code: str) -> dict:
        with self.lock:
            st = self.load()
            d = st["devices"].get(device_id)
            if not d or d["status"] != "pending":
                raise ValueError("no pending device with that id")
            if not hmac.compare_digest(d["confirmation_code"], code):
                raise ValueError("confirmation code does not match")
            d["status"] = "active"
            d["confirmed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            self.save(st)
        self.audit(event="device_confirmed", device=device_id)
        return {"device_id": device_id, "status": "active"}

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
        return [{"device_id": k, **{x: v[x] for x in ("name", "projects", "status", "created_utc", "last_seen_utc") if x in v}}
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
            confirm = f"{int.from_bytes(hashlib.sha256(('confirm:' + pair_secret).encode()).digest()[:4], 'big') % 1_000_000:06d}"
            st["devices"][device_id] = {"name": p["name"], "projects": p["projects"], "status": "pending",
                                        "confirmation_code": confirm,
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
