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
import json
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
        self._nonces: dict[str, dict[str, float]] = {}
        self._rate: dict[str, list[float]] = {}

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
        self.audit(event="device_revoked", device=device_id)
        return {"device_id": device_id, "status": "revoked"}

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

    def verify(self, device_id: str, method: str, path: str, ts: str, nonce: str, signature: str, body: bytes) -> dict:
        """Returns the active device record or raises PermissionError (never says which check failed to the client)."""
        if not DEVICE_ID_RE.fullmatch(device_id or "") or not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", nonce or ""):
            raise PermissionError("malformed")
        try:
            ts_ms = int(ts)
        except (TypeError, ValueError):
            raise PermissionError("malformed") from None
        if abs(time.time() * 1000 - ts_ms) > CLOCK_WINDOW_MS:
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
            for k in [k for k, t in seen.items() if now - t > NONCE_TTL_S]:
                del seen[k]
            if nonce in seen:
                raise PermissionError("replay")
            seen[nonce] = now
            hits = [t for t in self._rate.get(device_id, []) if now - t < 60]
            if len(hits) >= RATE_PER_MIN:
                raise PermissionError("rate")
            hits.append(now)
            self._rate[device_id] = hits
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
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if method == "GET" and (not parts or parts[0] == "app"):
            if not self.remote.load().get("enabled"):
                return self._send(503, {"error": "remote access is disabled on the workstation"})
            return self._static("/".join(parts[1:]) if parts else "")
        try:  # D72 (review): a negative or malformed length must never mean "read to EOF"
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"error": "bad Content-Length"})
        if length < 0 or length > 64_000:
            return self._send(413, {"error": "body too large"})
        body = self.rfile.read(length) if length else b""
        st = self.remote.load()
        if not st.get("enabled"):
            return self._send(503, {"error": "remote access is disabled on the workstation"})
        if parts[:2] != ["r", "v1"]:
            return self._send(404, {"error": "not found"})
        rest = parts[2:]
        if method == "POST" and rest == ["pair"]:
            try:
                req = json.loads(body or b"{}")
                return self._send(200, self.remote.redeem(str(req.get("pairing_secret", ""))))
            except PermissionError:
                self.remote.audit(event="pairing_refused")
                return self._send(403, {"error": "pairing refused"})
            except ValueError:
                return self._send(400, {"error": "bad request"})
        dev_id = self.headers.get("X-Nexus-Device", "")
        try:
            dev = self.remote.verify(dev_id, method, self.path, self.headers.get("X-Nexus-Timestamp", ""),
                                     self.headers.get("X-Nexus-Nonce", ""), self.headers.get("X-Nexus-Signature", ""), body)
        except PermissionError as exc:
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
        super().__init__(("127.0.0.1", port), handler)  # loopback only; a private network path is an owner decision (R3)
        self.extra_hosts = tuple(extra_hosts)
        self.static_dir = Path(static_dir).resolve() if static_dir else None
