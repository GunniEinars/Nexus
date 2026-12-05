"""Low-integrity process launch and integrity labels (security Mode 1; owner mandates SEC/ISO; D73).

- `spawn_low(argv, cwd, env)`: start a child whose primary token is a duplicate of ours lowered to Low integrity
  (S-1-16-4096). No privilege is needed. Its children stay Low. The parent keeps its own Medium token.
- `set_label(path, level, no_read_up, no_write_up)`: set the mandatory integrity label of a file or folder the owner
  owns (Medium or Low; raising above our own level needs SeRelabelPrivilege and fails). Folder labels inherit to new
  children (OICI).
- `label_of(path)`: read the label (diagnostics and tests).

What this does NOT do (honest guarantees, docs/security/THREAT_MODEL.md):
- It does not isolate network or localhost.
- It does not protect unlabelled user files from reading.
- It does not isolate Low processes from each other.

Windows only; ctypes over advapi32/kernel32; no dependency.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

LOW_SID = "S-1-16-4096"
MEDIUM_SID = "S-1-16-8192"
SE_GROUP_INTEGRITY = 0x00000020
TokenIntegrityLevel = 25
SE_FILE_OBJECT = 1
LABEL_SECURITY_INFORMATION = 0x00000010
SYSTEM_MANDATORY_LABEL_NO_WRITE_UP = 0x1
SYSTEM_MANDATORY_LABEL_NO_READ_UP = 0x2
CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
CREATE_SUSPENDED = 0x00000004


class _SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


class _TOKEN_MANDATORY_LABEL(ctypes.Structure):
    _fields_ = [("Label", _SID_AND_ATTRIBUTES)]


class _STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE), ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD)]


def _api():
    a, k = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    a.DuplicateTokenEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HANDLE)]
    a.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    a.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    a.GetLengthSid.argtypes = [ctypes.c_void_p]
    a.CreateProcessAsUserW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p,
                                       ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p,
                                       wintypes.LPCWSTR, ctypes.POINTER(_STARTUPINFO),
                                       ctypes.POINTER(_PROCESS_INFORMATION)]
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                                                       ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    a.GetSecurityDescriptorSacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
                                            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
    a.SetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    a.SetNamedSecurityInfoW.restype = wintypes.DWORD
    a.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    a.GetNamedSecurityInfoW.restype = wintypes.DWORD
    a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                                                       ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.LocalFree.argtypes = [ctypes.c_void_p]
    k.ResumeThread.argtypes = [wintypes.HANDLE]
    return a, k


def low_token():
    """A primary token: a duplicate of ours with integrity level Low. Caller closes it."""
    a, k = _api()
    TOKEN_DUPLICATE, TOKEN_QUERY, TOKEN_ASSIGN_PRIMARY, TOKEN_ADJUST_DEFAULT = 0x2, 0x8, 0x1, 0x80
    cur = wintypes.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), TOKEN_DUPLICATE | TOKEN_QUERY | TOKEN_ASSIGN_PRIMARY |
                              TOKEN_ADJUST_DEFAULT, ctypes.byref(cur)):
        raise ctypes.WinError(ctypes.get_last_error())
    dup = wintypes.HANDLE()
    try:
        if not a.DuplicateTokenEx(cur, 0x02000000, None, 2, 1, ctypes.byref(dup)):  # MAXIMUM_ALLOWED, impersonation, primary
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k.CloseHandle(cur)
    sid = ctypes.c_void_p()
    if not a.ConvertStringSidToSidW(LOW_SID, ctypes.byref(sid)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        tml = _TOKEN_MANDATORY_LABEL(_SID_AND_ATTRIBUTES(sid, SE_GROUP_INTEGRITY))
        size = ctypes.sizeof(tml) + a.GetLengthSid(sid)
        if not a.SetTokenInformation(dup, TokenIntegrityLevel, ctypes.byref(tml), size):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k.LocalFree(sid)
    return dup


class LowProcess:
    """Minimal handle around a Low-integrity child (pid, wait, returncode). Use an owned Job Object to manage it."""

    def __init__(self, pi):
        self.pid, self._hp, self._ht = pi.dwProcessId, pi.hProcess, pi.hThread
        self.returncode = None

    def wait(self, timeout: float | None = None) -> int:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        r = k.WaitForSingleObject(self._hp, 0xFFFFFFFF if timeout is None else int(timeout * 1000))
        if r == 0x102:
            raise subprocess.TimeoutExpired("low process", timeout)
        code = wintypes.DWORD()
        k.GetExitCodeProcess(self._hp, ctypes.byref(code))
        self.returncode = code.value
        return self.returncode

    @property
    def handle(self):
        return self._hp

    def close(self):
        k = ctypes.WinDLL("kernel32")
        for h in (self._hp, self._ht):
            if h:
                k.CloseHandle(h)
        self._hp = self._ht = None


def resolve_exe(name: str) -> str:
    """Full path of an executable: absolute as given, else PATH, else the Windows system folder. Never a bare name
    (a bare name would let CreateProcess search the working directory first)."""
    import shutil
    if os.path.isabs(name):
        return name
    found = shutil.which(name)
    if found:
        return found
    sysdir = Path(os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows") / "System32"
    for cand in (name, name + ".exe"):
        if (sysdir / cand).is_file():
            return str(sysdir / cand)
    raise FileNotFoundError(f"executable not found: {name}")


def spawn_low(argv: list[str], cwd: str | None = None, env: dict | None = None, stdout=None, stderr=None,
              suspended: bool = False) -> LowProcess:
    """Start argv at Low integrity. stdout/stderr may be open file objects (inheritable handles are set up)."""
    import msvcrt
    a, k = _api()
    tok = low_token()
    try:
        si = _STARTUPINFO()
        si.cb = ctypes.sizeof(si)
        inherit = False
        if stdout is not None or stderr is not None:
            si.dwFlags = 0x100  # STARTF_USESTDHANDLES
            def h(f):
                if f is None:
                    return None
                hh = msvcrt.get_osfhandle(f.fileno())
                os.set_handle_inheritable(hh, True)
                return hh
            si.hStdOutput, si.hStdError = h(stdout), h(stderr if stderr is not None else stdout)
            si.hStdInput = None
            inherit = True
        pi = _PROCESS_INFORMATION()
        exe = resolve_exe(argv[0])  # full path: no search-order hijack
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline([exe, *argv[1:]]))
        envblock = None
        if env is not None:
            block = "".join(f"{kk}={vv}\0" for kk, vv in sorted(env.items(), key=lambda x: x[0].upper())) + "\0"
            envblock = ctypes.create_unicode_buffer(block, len(block))
        flags = CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT | (CREATE_SUSPENDED if suspended else 0)
        if not a.CreateProcessAsUserW(tok, exe, cmdline, None, None, inherit, flags,
                                      ctypes.cast(envblock, ctypes.c_void_p) if envblock is not None else None,
                                      cwd, ctypes.byref(si), ctypes.byref(pi)):
            raise ctypes.WinError(ctypes.get_last_error())
        return LowProcess(pi)
    finally:
        k.CloseHandle(tok)


def resume(proc: LowProcess) -> None:
    k = ctypes.WinDLL("kernel32")
    k.ResumeThread(proc._ht)


def set_label(path: str | os.PathLike, level: str = "ME", no_read_up: bool = False, no_write_up: bool = True,
              inherit: bool = True) -> None:
    """Set the mandatory label of a file or folder (level 'ME' Medium or 'LW' Low)."""
    a, k = _api()
    policy = ("NW" if no_write_up else "") + ("NR" if no_read_up else "")
    flags = "OICI" if inherit and Path(path).is_dir() else ""
    sddl = f"S:(ML;{flags};{policy};;;{level})"
    sd = ctypes.c_void_p()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        present, defaulted = wintypes.BOOL(), wintypes.BOOL()
        sacl = ctypes.c_void_p()
        if not a.GetSecurityDescriptorSacl(sd, ctypes.byref(present), ctypes.byref(sacl), ctypes.byref(defaulted)):
            raise ctypes.WinError(ctypes.get_last_error())
        rc = a.SetNamedSecurityInfoW(str(path), SE_FILE_OBJECT, LABEL_SECURITY_INFORMATION, None, None, None, sacl)
        if rc != 0:
            raise ctypes.WinError(rc)
    finally:
        k.LocalFree(sd)


def label_of(path: str | os.PathLike) -> str:
    """The SDDL of the label (e.g. 'S:(ML;OICI;NWNR;;;ME)'), or '' when none is set."""
    a, k = _api()
    sd = ctypes.c_void_p()
    rc = a.GetNamedSecurityInfoW(str(path), SE_FILE_OBJECT, LABEL_SECURITY_INFORMATION, None, None, None, None,
                                 ctypes.byref(sd))
    if rc != 0:
        raise ctypes.WinError(rc)
    try:
        s = wintypes.LPWSTR()
        if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(sd, 1, LABEL_SECURITY_INFORMATION,
                                                                      ctypes.byref(s), None):
            raise ctypes.WinError(ctypes.get_last_error())
        out = s.value or ""
        k.LocalFree(s)
        return out
    finally:
        k.LocalFree(sd)
