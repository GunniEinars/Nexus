"""Capability broker prototype (track T2; docs/security/CAPABILITY_BROKER.md; D76).

One named pipe per agent run, created by the Medium supervisor side:
- the pipe name has 128 random bits but is NOT the credential;
- DACL: the owner's user SID and SYSTEM only; mandatory label Low (no policy), so Low clients can connect;
- **caller authentication**: on every connection the server takes the client's process id from the kernel
  (GetNamedPipeClientProcessId) and requires (a) the process is in THIS run's Job Object (IsProcessInJob) and (b) its
  integrity is Low. A secret in the environment would be readable by any other Low process; job membership is set by
  the supervisor and cannot be changed by the agent;
- the **issuer** comes from the server's construction (e.g. "worker:T7A"), never from the request;
- a closed, schema-checked verb set dispatched to a handler; requests are length-prefixed JSON, at most 64 KB;
  a per-pipe rate limit; every decision is passed to an audit callback.

Nothing here executes commands. Owner-only kinds are never brokered (the handler decides per verb).
"""
from __future__ import annotations

import ctypes
import json
import os
import secrets
import struct
import threading
import time
from ctypes import wintypes

PIPE_PREFIX = "\\\\.\\pipe\\nexus-"
MAX_MSG = 64_000
RATE_PER_MIN = 120
OWNER_ONLY = frozenset({"approve", "set_model", "set_capacity", "set_execution", "goal_review", "goal_edit",
                        "goal_cancel", "new_principal_session", "remote_pair", "remote_enable", "runtime_promote"})

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_a = ctypes.WinDLL("advapi32", use_last_error=True)
_k.CreateNamedPipeW.restype = wintypes.HANDLE
_k.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
_k.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_k.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
_k.GetNamedPipeClientProcessId.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)]
_k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k.FlushFileBuffers.argtypes = [wintypes.HANDLE]
_k.CloseHandle.argtypes = [wintypes.HANDLE]
_k.OpenProcess.restype = wintypes.HANDLE
_k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
_k.GetCurrentProcess.restype = wintypes.HANDLE
_k.LocalFree.argtypes = [ctypes.c_void_p]
_a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                                                    ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
_a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_a.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                   ctypes.POINTER(wintypes.DWORD)]
_a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
_a.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
_a.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
_a.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
_a.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]

INVALID_HANDLE = wintypes.HANDLE(-1).value


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", wintypes.BOOL)]


def _token_info(hproc, cls: int) -> ctypes.Array | None:
    tok = wintypes.HANDLE()
    if not _a.OpenProcessToken(hproc, 0x8, ctypes.byref(tok)):  # TOKEN_QUERY
        return None
    try:
        n = wintypes.DWORD()
        _a.GetTokenInformation(tok, cls, None, 0, ctypes.byref(n))
        buf = ctypes.create_string_buffer(n.value or 256)
        if not _a.GetTokenInformation(tok, cls, buf, len(buf), ctypes.byref(n)):
            return None
        return buf
    finally:
        _k.CloseHandle(tok)


def current_user_sid() -> str:
    buf = _token_info(_k.GetCurrentProcess(), 1)  # TokenUser
    sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
    s = wintypes.LPWSTR()
    _a.ConvertSidToStringSidW(sid, ctypes.byref(s))
    try:
        return s.value
    finally:
        _k.LocalFree(s)


def integrity_rid(hproc) -> int | None:
    buf = _token_info(hproc, 25)  # TokenIntegrityLevel
    if buf is None:
        return None
    sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
    cnt = _a.GetSidSubAuthorityCount(sid)[0]
    return _a.GetSidSubAuthority(sid, cnt - 1)[0]


def _read_exact(h, n: int) -> bytes | None:
    out = b""
    while len(out) < n:
        buf = ctypes.create_string_buffer(n - len(out))
        got = wintypes.DWORD()
        if not _k.ReadFile(h, buf, len(buf), ctypes.byref(got), None) and ctypes.get_last_error() != 234:  # MORE_DATA
            return None
        if got.value == 0:
            return None
        out += buf.raw[:got.value]
    return out


def _write_all(h, data: bytes) -> None:
    done = wintypes.DWORD()
    _k.WriteFile(h, data, len(data), ctypes.byref(done), None)
    _k.FlushFileBuffers(h)


class Broker:
    """Serves one agent run. `handler(issuer, verb, args) -> dict` implements the verbs; `verbs` is the allowed set.
    `audit(record)` receives every decision (no request bodies beyond the verb)."""

    def __init__(self, job_handle, issuer: str, verbs: set[str], handler, audit=None, require_low: bool = True):
        if OWNER_ONLY & set(verbs):
            raise ValueError(f"owner-only verbs cannot be brokered: {sorted(OWNER_ONLY & set(verbs))}")
        self.job, self.issuer, self.verbs, self.handler = job_handle, issuer, frozenset(verbs), handler
        # Workers must be Low. The Option-B principal is Medium: job membership still binds the issuer, but the
        # channel cannot bind a Medium caller's behaviour (it can bypass it), so the issuer is labelled accordingly.
        self.require_low = require_low
        self.audit = audit or (lambda rec: None)
        self.name = PIPE_PREFIX + secrets.token_hex(16)
        self._stop = threading.Event()
        self._hits: list[float] = []
        sddl = f"D:P(A;;GA;;;{current_user_sid()})(A;;GA;;;SY)S:(ML;;;;;LW)"
        self._sd = ctypes.c_void_p()
        if not _a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(self._sd), None):
            raise ctypes.WinError(ctypes.get_last_error())
        self._thread = threading.Thread(target=self._serve, name="nexus-broker", daemon=True)

    def start(self) -> "Broker":
        self._ready = threading.Event()
        self._thread.start()
        self._ready.wait(5)
        return self

    def _new_instance(self):
        sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), self._sd, False)
        # PIPE_ACCESS_DUPLEX | FILE_FLAG_FIRST_PIPE_INSTANCE (first only); byte mode; reject remote clients
        h = _k.CreateNamedPipeW(self.name, 0x3, 0x0 | 0x8, 255, MAX_MSG, MAX_MSG, 0, ctypes.byref(sa))
        if h in (None, INVALID_HANDLE):
            raise ctypes.WinError(ctypes.get_last_error())
        return h

    def _serve(self):
        first = True
        while not self._stop.is_set():
            h = self._new_instance()
            if first:
                self._ready.set()
                first = False
            ok = _k.ConnectNamedPipe(h, None) or ctypes.get_last_error() == 535  # PIPE_CONNECTED
            try:
                if ok and not self._stop.is_set():
                    self._one(h)
            except Exception as exc:  # noqa: BLE001 - one bad client never stops the broker
                self.audit({"decision": "error", "error": type(exc).__name__})
            finally:
                _k.DisconnectNamedPipe(h)
                _k.CloseHandle(h)

    def _authenticate(self, h) -> tuple[bool, str, int]:
        pid = wintypes.ULONG()
        if not _k.GetNamedPipeClientProcessId(h, ctypes.byref(pid)):
            return False, "no client pid", 0
        hp = _k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not hp:
            return False, "client process not inspectable", pid.value
        try:
            inside = wintypes.BOOL()
            if not _k.IsProcessInJob(hp, self.job, ctypes.byref(inside)) or not inside.value:
                return False, "client is not in this run's job", pid.value
            if self.require_low and integrity_rid(hp) != 0x1000:
                return False, "client is not Low integrity", pid.value
            return True, "", pid.value
        finally:
            _k.CloseHandle(hp)

    def _one(self, h):
        ok, why, pid = self._authenticate(h)
        if not ok:
            self.audit({"decision": "refused", "reason": why, "pid": pid, "issuer": self.issuer})
            return _write_all(h, _frame({"ok": False, "error": "unauthenticated"}))
        head = _read_exact(h, 4)
        if head is None:
            return
        (n,) = struct.unpack("<I", head)
        if n > MAX_MSG:
            self.audit({"decision": "refused", "reason": "too large", "pid": pid, "issuer": self.issuer})
            return  # disconnect without reading or answering: a flush would wait on a client still writing
        raw = _read_exact(h, n) if n else b""
        try:
            req = json.loads(raw or b"{}")
            verb, args = req.get("verb"), req.get("args") or {}
            if not isinstance(verb, str) or not isinstance(args, dict):
                raise ValueError("bad request")
        except (ValueError, AttributeError):
            return _write_all(h, _frame({"ok": False, "error": "bad request"}))
        now = time.time()
        self._hits = [t for t in self._hits if now - t < 60]
        if len(self._hits) >= RATE_PER_MIN:
            self.audit({"decision": "refused", "reason": "rate", "verb": verb, "issuer": self.issuer})
            return _write_all(h, _frame({"ok": False, "error": "rate limited"}))
        self._hits.append(now)
        if verb in OWNER_ONLY or verb not in self.verbs:
            self.audit({"decision": "refused", "reason": "verb not allowed", "verb": verb, "issuer": self.issuer})
            return _write_all(h, _frame({"ok": False, "error": f"verb not allowed: {verb[:40]}"}))
        try:
            result = self.handler(self.issuer, verb, args)
            self.audit({"decision": "served", "verb": verb, "issuer": self.issuer, "pid": pid})
            return _write_all(h, _frame({"ok": True, "issuer": self.issuer, "result": result}))
        except Exception as exc:  # noqa: BLE001 - reported as a stable error, detail to the audit
            self.audit({"decision": "failed", "verb": verb, "issuer": self.issuer, "error": type(exc).__name__})
            return _write_all(h, _frame({"ok": False, "error": "verb failed"}))

    def close(self):
        self._stop.set()
        try:  # unblock ConnectNamedPipe
            with open(self.name, "r+b", buffering=0) as f:
                f.write(struct.pack("<I", 0))
        except OSError:
            pass
        self._thread.join(5)
        if self._sd:
            _k.LocalFree(self._sd)
            self._sd = None


def _frame(obj: dict) -> bytes:
    data = json.dumps(obj).encode("utf-8")
    return struct.pack("<I", len(data)) + data


def request(pipe: str, verb: str, args: dict | None = None, timeout: float = 10) -> dict:
    """Client side (runs inside the agent): one request, one response."""
    data = json.dumps({"verb": verb, "args": args or {}}).encode("utf-8")
    end = time.time() + timeout
    while True:
        try:
            f = open(pipe, "r+b", buffering=0)
            break
        except OSError:
            if time.time() > end:
                raise
            time.sleep(0.05)
    with f:
        f.write(struct.pack("<I", len(data)) + data)
        head = f.read(4)
        (n,) = struct.unpack("<I", head)
        return json.loads(f.read(n))


def parse_cli_args(items: list[str]) -> dict:
    """`key=value ...` (or a single JSON object) -> args."""
    if len(items) == 1 and items[0].lstrip().startswith("{"):
        return json.loads(items[0])
    out = {}
    for it in items:
        k, sep, v = it.partition("=")
        if not sep or not k:
            raise SystemExit(f"argument {it!r} is not key=value")
        out[k] = v
    return out


if __name__ == "__main__":  # `python broker.py <verb> [key=value ...]` for agents; pipe from ADCC_BROKER_PIPE
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    import sys
    pipe = os.environ.get("ADCC_BROKER_PIPE")
    if not pipe or len(sys.argv) < 2:
        sys.exit("usage: broker.py <verb> [key=value ...]  (ADCC_BROKER_PIPE must be set)")
    print(json.dumps(request(pipe, sys.argv[1], parse_cli_args(sys.argv[2:]))))
