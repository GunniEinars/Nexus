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

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        try:
            return self.wait(0)
        except subprocess.TimeoutExpired:
            return None

    def kill(self) -> None:
        if self._hp:
            ctypes.WinDLL("kernel32").TerminateProcess(wintypes.HANDLE(self._hp), 1)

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


def console_flags(inherit_console: bool, has_console: bool) -> int:
    """D201: inherit the caller's console only when there is one (the desktop terminal's pseudo console). From a
    console-less caller (pythonw: the windowless suite, the update) "inherit" would give the child a NEW visible
    console window, so it gets a hidden one instead."""
    return 0 if inherit_console and has_console else CREATE_NO_WINDOW


def _has_console() -> bool:
    return bool(ctypes.windll.kernel32.GetConsoleOutputCP())


def spawn_low(argv: list[str], cwd: str | None = None, env: dict | None = None, stdout=None, stderr=None,
              suspended: bool = False, stdin=None, inherit_console: bool = False) -> LowProcess:
    """Start argv at Low integrity. stdin/stdout/stderr may be open file objects or raw Windows handles (ints);
    they are made inheritable for the child. `inherit_console` attaches the child to the caller's console instead of
    a hidden one (D90: the Low terminal shell inside the owner's pseudo console)."""
    import msvcrt
    a, k = _api()
    tok = low_token()
    try:
        si = _STARTUPINFO()
        si.cb = ctypes.sizeof(si)
        inherit = False
        if stdout is not None or stderr is not None or stdin is not None:
            si.dwFlags = 0x100  # STARTF_USESTDHANDLES
            def h(f):
                if f is None:
                    return None
                hh = f if isinstance(f, int) else msvcrt.get_osfhandle(f.fileno())
                os.set_handle_inheritable(hh, True)
                return hh
            si.hStdOutput, si.hStdError = h(stdout), h(stderr if stderr is not None else stdout)
            si.hStdInput = h(stdin)
            inherit = True
        pi = _PROCESS_INFORMATION()
        import nowindow
        cflags = console_flags(inherit_console, _has_console())
        argv = nowindow.console_python(list(argv), cflags)  # D201: never a console-less pythonw child at Low either
        exe = resolve_exe(argv[0])  # full path: no search-order hijack
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline([exe, *argv[1:]]))
        envblock = None
        if env is not None:
            block = "".join(f"{kk}={vv}\0" for kk, vv in sorted(env.items(), key=lambda x: x[0].upper())) + "\0"
            envblock = ctypes.create_unicode_buffer(block, len(block))
        flags = cflags | CREATE_UNICODE_ENVIRONMENT |             (CREATE_SUSPENDED if suspended else 0)
        nowindow.guard()  # D201: direct CreateProcess spawns are runaway-guarded too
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
    set_sddl_label(path, f"S:(ML;{flags};{policy};;;{level})")


def clear_label(path: str | os.PathLike) -> None:
    """Remove an explicit mandatory label (the object falls back to the implicit Medium no-write-up); inherited
    labels on children are removed by the same call's propagation."""
    set_sddl_label(path, "S:")


def set_sddl_label(path: str | os.PathLike, sddl: str) -> None:
    """Set the label part of `sddl` (e.g. 'S:(ML;OICI;NWNR;;;ME)' or 'S:' for none) on a file or folder."""
    a, k = _api()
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


# --- msys2 namespace guard (finding N5; research/mode1-blockers.md A.4) ---------------------------------------------
# The msys2 runtime (Git Bash) keeps its shared state under \BaseNamedObjects\msys-2.0S5-<key> and
# \Sessions\BNOLINKS\<session>\msys-2.0S5-<key>, created with OBJ_OPENIF and no mandatory label. If a Low process creates
# them first, the owner's Medium Git Bash later joins a namespace whose shared memory Low can write. The supervisor
# therefore creates and holds these directories at Medium (implicit Medium no-write-up label) before any Low agent runs.

MSYS_SHARED_ID = "msys-2.0S5"
CYG_SHARED_DIR_ACCESS = 0x1 | 0x2 | 0x4 | 0x8 | 0x00020000  # QUERY|TRAVERSE|CREATE_OBJECT|CREATE_SUBDIRECTORY|READ_CONTROL
_MSYS_SDDL = "D:(A;;CCDCLCSWRC;;;WD)"  # the runtime's own DACL (Everyone => CYG_SHARED_DIR_ACCESS); no label => Medium


def msys_key(dll_path: str) -> str:
    """The runtime's installation key: hash_path_name(0, NT path of msys-2.0.dll), upper-cased (cygheap.cc)."""
    p = str(dll_path)
    if not p.startswith("\\??\\"):
        p = "\\??\\" + os.path.realpath(p)
    h = 0
    for ch in p.upper():
        h = (ord(ch) + (h << 6) + (h << 16) - h) & 0xFFFFFFFFFFFFFFFF
    return "%016x" % h


def msys_namespace_names(key: str) -> list[str]:
    k = ctypes.WinDLL("kernel32")
    sid = wintypes.DWORD()
    k.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
    return [f"\\BaseNamedObjects\\{MSYS_SHARED_ID}-{key}",
            f"\\Sessions\\BNOLINKS\\{sid.value}\\{MSYS_SHARED_ID}-{key}"]


class _UNICODE_STRING(ctypes.Structure):
    _fields_ = [("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT), ("Buffer", wintypes.LPWSTR)]


class _OBJECT_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Length", wintypes.ULONG), ("RootDirectory", wintypes.HANDLE),
                ("ObjectName", ctypes.POINTER(_UNICODE_STRING)), ("Attributes", wintypes.ULONG),
                ("SecurityDescriptor", ctypes.c_void_p), ("SecurityQualityOfService", ctypes.c_void_p)]


def create_directory_object(name: str, sddl: str | None = _MSYS_SDDL, access: int = CYG_SHARED_DIR_ACCESS):
    """NtCreateDirectoryObject with OBJ_OPENIF (as msys does). Returns (NTSTATUS, handle or None)."""
    nt = ctypes.WinDLL("ntdll")
    a, _k = _api()
    sd = ctypes.c_void_p()
    if sddl and not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
        raise ctypes.WinError(ctypes.get_last_error())
    us = _UNICODE_STRING(len(name) * 2, len(name) * 2 + 2, name)
    oa = _OBJECT_ATTRIBUTES(ctypes.sizeof(_OBJECT_ATTRIBUTES), None, ctypes.pointer(us), 0x40 | 0x80, sd or None, None)
    h = wintypes.HANDLE()
    st = nt.NtCreateDirectoryObject(ctypes.byref(h), access, ctypes.byref(oa)) & 0xFFFFFFFF
    if sd:
        _k.LocalFree(sd)
    return st, (h if st < 0x80000000 else None)


class MsysNamespaceGuard:
    """Holds the owner's msys namespace directories open at Medium. Fails closed: raises if any cannot be held
    (e.g. a Low process already squats it; the owner should then close Git Bash windows and retry)."""

    def __init__(self, dll_paths):
        self.handles, self.names = [], []
        try:
            for dll in dll_paths:
                for name in msys_namespace_names(msys_key(dll)):
                    st, h = create_directory_object(name)
                    if h is None:
                        raise PermissionError(f"cannot hold msys namespace {name}: NTSTATUS {st:#x}")
                    if ";LW)" in label_of_handle(h):
                        ctypes.WinDLL("kernel32").CloseHandle(h)
                        raise PermissionError(f"msys namespace {name} is Low-labelled (squatted); refusing Mode 1")
                    self.handles.append(h)
                    self.names.append(name)
        except BaseException:
            self.close()
            raise

    def close(self):
        k = ctypes.WinDLL("kernel32")
        for h in self.handles:
            k.CloseHandle(h)
        self.handles = []


def label_of_handle(h) -> str:
    """The label SDDL of a kernel object handle ('' when none)."""
    a, k = _api()
    a.GetSecurityInfo.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    a.GetSecurityInfo.restype = wintypes.DWORD
    sd = ctypes.c_void_p()
    if a.GetSecurityInfo(h, 6, LABEL_SECURITY_INFORMATION, None, None, None, None, ctypes.byref(sd)) != 0:  # SE_KERNEL_OBJECT
        return ""
    try:
        s = wintypes.LPWSTR()
        if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(sd, 1, LABEL_SECURITY_INFORMATION,
                                                                      ctypes.byref(s), None):
            return ""
        out = s.value or ""
        k.LocalFree(s)
        return out
    finally:
        k.LocalFree(sd)


def _upload_pack_main(repo: str) -> int:
    """`python lowil.py upload-pack <repo>`: the --upload-pack program for fetching from an UNTRUSTED clone (safeint).
    Runs `git upload-pack` at Low integrity, so any config or hook in the clone acts only at Low. The environment is
    minimal (no secrets); git's protocol variable is passed through."""
    import msvcrt as _m  # noqa: F401  (Windows only)
    k = ctypes.WinDLL("kernel32")
    k.GetStdHandle.restype = wintypes.HANDLE
    hin, hout, herr = (k.GetStdHandle(n) for n in (-10, -11, -12))
    git = resolve_exe("git")
    env = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
           "PATH": os.pathsep.join([os.path.dirname(git), os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                                                      "System32")]),
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
    for name in ("GIT_PROTOCOL",):
        if os.environ.get(name):
            env[name] = os.environ[name]
    p = spawn_low([git, "upload-pack", repo], cwd=repo, env=env, stdin=hin, stdout=hout, stderr=herr)
    try:
        return p.wait()
    finally:
        p.close()


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    if len(sys.argv) == 3 and sys.argv[1] == "upload-pack":
        sys.exit(_upload_pack_main(sys.argv[2]))
    sys.exit("usage: lowil.py upload-pack <repo>")
