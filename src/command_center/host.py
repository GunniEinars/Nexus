"""Host identity, environment discovery and host profile (DECISIONS D59; owner mandate HOST).

NEXUS runs on more than one Windows computer. Nothing here assumes a particular user, organisation, profile path or
installed software: tool locations come from `config/discovery.json` (+ the owner's `<data root>/config.json`
"discovery" additions, searched first), environment variables are expanded on the current computer, and every
result is reported as found/not found — never guessed.

`<data root>/host.json` holds this host's stable identity (`host_id`, random, created once) and owner-editable
settings (display name, resource policy). The discovered profile is written separately to `host-profile.json` and is
rebuilt on demand. Neither file is ever synchronized to another host (C12): a second computer creates its own.

Probes are read-only: `--version` of discovered executables, and HTTP GET to LOOPBACK endpoints of local inference
runtimes (Ollama, LM Studio) with a short timeout. Nothing is started, installed or configured.
"""
from __future__ import annotations

import glob
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DISCOVERY_FILE = Path(__file__).resolve().parents[2] / "config" / "discovery.json"
HOST_ID_RE = re.compile(r"^h-[0-9a-f]{20}$")
SHIM_SUFFIXES = (".cmd", ".bat", ".ps1")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")  # D72 (G13): unique temp name
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    import time
    for attempt in range(40):  # a concurrent reader can briefly block the replace on Windows (sharing violation)
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def _read_json(p: Path) -> dict:
    """Read a JSON file another process may be replacing right now (Windows sharing violations) (D72)."""
    import time
    for attempt in range(40):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)
    return {}


class host_lock:
    """D72 (G13): cross-process exclusive lock for read-modify-write of host.json (O_EXCL lock file)."""

    def __init__(self, data_root: Path, timeout: float = 15.0):
        self.path, self.timeout = Path(data_root) / "host.json.lock", timeout

    def __enter__(self):
        import time
        self.path.parent.mkdir(parents=True, exist_ok=True)
        end = time.time() + self.timeout
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return self
            except (FileExistsError, PermissionError):  # Windows: a lock being deleted reports access denied
                try:  # a lock older than the timeout belongs to a dead process
                    if time.time() - self.path.stat().st_mtime > self.timeout:
                        self.path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.time() > end:
                    raise TimeoutError("host.json is locked")
                time.sleep(0.05)

    def __exit__(self, *exc):
        os.close(self.fd)
        self.path.unlink(missing_ok=True)


# ------------------------------------------------------------------------------------------------- identity
def identity(data_root: Path, create: bool = True) -> dict:
    """This host's identity and owner settings. Created once with a random id; never derived from the machine name,
    user or hardware (those are neither stable nor private)."""
    p = data_root / "host.json"
    if p.is_file():
        h = _read_json(p)
        if HOST_ID_RE.match(str(h.get("host_id", ""))):
            return h
        raise SystemExit(f"{p} has an invalid host_id; fix or remove it (a new id means re-pairing every device)")
    if not create:
        return {}
    with host_lock(data_root):  # D72 (G13): only one process creates the identity
        if p.is_file():
            return identity(data_root, create=False)
        return _create_identity(data_root, p)


def _create_identity(data_root: Path, p: Path) -> dict:
    h = {"schema": "nexus.host/1", "host_id": f"h-{secrets.token_hex(10)}", "created_utc": _utc(),
         "name": "This computer",
         "resources": {"max_parallel_workers": None, "local_inference": {"max_ram_gb": None, "max_vram_gb": None,
                                                                         "allowed": True}},
         "_comment": "Owner-editable: name (shown on paired devices), resources. host_id identifies this host to "
                     "paired devices; changing it invalidates every pairing."}
    _write(p, h)
    return h


# ------------------------------------------------------------------------------------------------ discovery
def expand(pattern: str, env: dict | None = None) -> str:
    env = os.environ if env is None else env
    return re.sub(r"%([A-Za-z0-9_()]+)%", lambda m: env.get(m.group(1), env.get(m.group(1).upper(), m.group(0))),
                  pattern)


def load_rules(data_root: Path | None = None, rules_file: Path | None = None) -> dict:
    rules = json.loads((rules_file or DISCOVERY_FILE).read_text(encoding="utf-8"))
    if rules.get("schema") != "nexus.discovery/1":
        raise ValueError("unsupported discovery schema")
    tools = {k: dict(v) for k, v in rules["tools"].items()}
    if data_root is not None and (data_root / "config.json").is_file():
        extra = json.loads((data_root / "config.json").read_text(encoding="utf-8")).get("discovery") or {}
        for name, add in extra.items():
            t = tools.setdefault(name, {"role": "tool", "which": [name], "patterns": []})
            t["patterns"] = list(add.get("patterns") or []) + list(t.get("patterns") or [])  # owner's first
    return tools


def candidates(rule: dict, env: dict | None = None, which=shutil.which) -> list[dict]:
    """Every existing file for a tool, PATH hits first, then patterns (newest glob match first); de-duplicated.
    Each entry says whether it may be auto-selected (a real .exe) or is only reported (a script shim)."""
    found: list[str] = []
    for n in rule.get("which") or []:
        w = which(n)
        if w:
            found.append(os.path.normpath(w))
    for pat in rule.get("patterns") or []:
        x = expand(pat, env)
        if "%" in x:
            continue  # variable not defined on this computer
        found += [os.path.normpath(g) for g in sorted(glob.glob(x), reverse=True)]
    out, seen = [], set()
    for f in found:
        k = os.path.normcase(os.path.abspath(f))
        if k in seen:
            continue
        seen.add(k)
        shim = f.lower().endswith(SHIM_SUFFIXES)
        out.append({"path": f, "auto_select": not shim,
                    **({"note": "script shim: reported only; configure the executable explicitly"} if shim else {})})
    return out


def managed_tool(path: str) -> bool:
    """D98 (G21): a binary NEXUS installed and verified itself, under ~/.nexus-tools/<tool>/<version>/. Only these may
    run with the owner's real profile, at Medium, because the credential folders are closed to Low readers."""
    try:
        root = (Path.home() / ".nexus-tools").resolve()
        p = Path(path).resolve()
    except OSError:
        return False
    return p.is_file() and root in p.parents and len(p.relative_to(root).parts) == 3


def _run_version_probe(path: str, timeout: float, args: tuple[str, ...] = ("--version",),
                       real_profile: bool = False, agy_log: bool = False) -> tuple[int | None, str]:
    """G17 (D85): a discovered executable is untrusted. Its `--version` runs at Low integrity inside an owned Job
    Object (terminated on timeout), with a minimal environment (no credentials, no user PATH) and its output captured
    to a Low-labelled scratch folder. Falls back to a plain bounded run only where Low execution is unavailable
    (non-Windows)."""
    if sys.platform != "win32":
        r = subprocess.run([path, *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + "\n" + (r.stderr or "")
    import tempfile
    import lowil
    import ownedjob
    work = Path(tempfile.mkdtemp(prefix="nexus-probe-"))
    try:
        lowil.set_label(work, "LW", no_write_up=True)
        sysroot = os.environ.get("SystemRoot", r"C:\Windows")
        env = {"SystemRoot": sysroot, "PATH": os.pathsep.join([str(Path(path).parent), str(Path(sysroot) / "System32")]),
               "TEMP": str(work), "TMP": str(work), "USERPROFILE": str(work), "HOME": str(work),
               "LOCALAPPDATA": str(work), "APPDATA": str(work), "NO_COLOR": "1"}
        if real_profile:  # D92 status probes: the harness must find the owner's sign-in state (read only)
            if not managed_tool(path):  # D98 (G21): only a NEXUS-managed, verified binary reads the owner's profile
                return None, "refused: real-profile status probes run only for NEXUS-managed binaries (G21)"
            for k in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME"):
                if os.environ.get(k):
                    env[k] = os.environ[k]
            env["AGY_CLI_DISABLE_AUTO_UPDATE"] = "true"
        job = ownedjob.OwnedJob()
        out_file = work / "out.txt"
        try:
            with open(out_file, "w", encoding="utf-8", errors="replace") as out:
                pre = ["--log-file", str(work / "agy.log")] if agy_log else []  # auth record goes to the log
                if real_profile:  # D98 (G21): credential folders are no-read-up for Low, so this read runs at Medium
                    proc = job.spawn([path, *pre, *args], cwd=str(work), env=env, stdout=out,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
                else:
                    proc = job.spawn_low([path, *pre, *args], cwd=str(work), env=env, stdout=out)
                try:
                    code = proc.wait(timeout)
                except subprocess.TimeoutExpired:
                    job.terminate()
                    code = None
                finally:
                    getattr(proc, "close", lambda: None)()  # a Popen (Medium) has no close()
        finally:
            job.close()
        text = out_file.read_text(encoding="utf-8", errors="replace")
        if agy_log and (work / "agy.log").exists():  # read here, deleted with the folder below
            text += "\n" + (work / "agy.log").read_text(encoding="utf-8", errors="replace")
        return code, text
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def version(path: str, timeout: float = 30) -> str | None:
    if path.lower().endswith(SHIM_SUFFIXES):
        return None
    try:
        code, text = _run_version_probe(path, timeout)
    except (OSError, subprocess.TimeoutExpired, PermissionError):
        return None
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if code != 0 or not lines:
        return None
    hits = [l for l in lines if re.search(r"\d+\.\d+", l)]  # e.g. Ollama prints a "could not connect" warning first
    pick = next((l for l in hits if not l.lower().startswith("warning")), hits[0] if hits else lines[0])
    return pick[:200]


_AGY_ROW = re.compile(r"^([^\t]+)\t([^\t]*Limit Remaining)\t(\d{1,3}(?:\.\d+)?)%\t(\d{4}-\d{2}-\d{2}T[\d:]{8}Z)$")
_AGY_AUTH = re.compile(r"authMethod=([A-Za-z_-]+),\s*quotaProject=([^\s,]*)")
_AGY_MODEL = re.compile(r"^(gemini-[a-z0-9.-]+)\t(.+)$")


def harness_status(harness: str, path: str, timeout: float = 90) -> dict:
    """D92 (AUTH8 §3): what Connections may show about an integrated harness, measured, never assumed. Read-only
    commands, no inference: Antigravity `usage` and `models`; Codex `login status`. They read the owner's sign-in, so
    they run at Medium in an owned job and only for NEXUS-managed binaries (D98, G21). The account
    e-mail that agy logs is never returned. Anything not measured is reported as unknown, never invented."""
    if path.lower().endswith(SHIM_SUFFIXES):
        return {"state": "unknown", "reason": "script shim; configure the executable"}
    try:
        if harness == "antigravity":
            code, text = _run_version_probe(path, timeout, ("usage",), real_profile=True, agy_log=True)
            rows = [{"pool": m.group(1).strip(), "limit": m.group(2).strip(), "remaining_pct": float(m.group(3)),
                     "resets_utc": m.group(4)}
                    for m in (_AGY_ROW.match(l.strip()) for l in text.splitlines()) if m]
            auth = _AGY_AUTH.search(text)
            route = None
            if auth:
                route = ("personal_google_oauth" if auth.group(1).lower() == "consumer" and not auth.group(2)
                         else "refused_non_personal_or_cloud_project")
            mcode, mtext = _run_version_probe(path, timeout, ("models",), real_profile=True)
            models = [{"id": m.group(1), "label": m.group(2).strip()}
                      for m in (_AGY_MODEL.match(l.strip()) for l in mtext.splitlines()) if m] if mcode == 0 else []
            efforts = sorted({mm["id"].rsplit("-", 1)[-1] for mm in models
                              if mm["id"].rsplit("-", 1)[-1] in ("low", "medium", "high", "xhigh", "max")})
            signed_in = code == 0 and bool(rows)
            return {"state": "signed_in" if signed_in else ("not_signed_in" if "not logged into" in text.lower()
                                                            else "unknown"),
                    "auth_route": route or "unknown", "quota": rows, "models": models, "reasoning_profiles": efforts,
                    "billing": {"authorized": "included quota of the owner's personal Google account (AUTH8)",
                                "enforced": ["useG1Credits:false per session", "no Gemini API key", "no ADC",
                                             "no Cloud quota project", "stop at exhaustion"]}}
        if harness == "codex":
            code, text = _run_version_probe(path, timeout, ("login", "status"), real_profile=True)
            low = text.lower()
            if "not logged in" in low:
                state, route = "not_signed_in", "none"
            elif "chatgpt" in low:
                state, route = "signed_in", "chatgpt"
            elif "api key" in low or "api_key" in low:
                state, route = "refused", "api_key_route_not_authorized"
            else:
                state, route = "unknown", "unknown"
            return {"state": state, "auth_route": route, "quota": None, "models": None,
                    "notes": "Codex reports no quota or model list without a session; shown as unknown",
                    "billing": {"authorized": "existing ChatGPT plan entitlements only (AUTH8)",
                                "enforced": ["OPENAI_API_KEY/CODEX_API_KEY/OPENAI_BASE_URL stripped",
                                             "API-key login refused", "no paid fallback"]}}
    except (OSError, subprocess.TimeoutExpired, PermissionError) as exc:
        return {"state": "unknown", "reason": type(exc).__name__}
    return {"state": "unknown", "reason": "no status probe for this harness"}


def loopback_probe(url: str, timeout: float = 1.5) -> dict:
    """GET a local runtime endpoint. Refuses anything that is not loopback (this is discovery, not networking)."""
    m = re.match(r"^http://(127\.0\.0\.1|localhost|\[::1\]):(\d{1,5})/", url)
    if not m:
        return {"reachable": False, "error": "not a loopback URL; not probed"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as r:
            body = r.read(65536)
        info: dict = {"reachable": True, "status": r.status}
        try:
            j = json.loads(body)
            if isinstance(j, dict) and "version" in j:
                info["version"] = str(j["version"])[:40]
            if isinstance(j, dict) and isinstance(j.get("data"), list):
                info["models_listed"] = len(j["data"])
        except ValueError:
            pass
        return info
    except Exception as exc:  # noqa: BLE001 - not running is the normal case
        return {"reachable": False, "error": type(exc).__name__}


def hardware() -> dict:
    """CPU/RAM always (stdlib + kernel32); GPUs via CIM when available, labelled with its known limit."""
    hw: dict = {"os": platform.platform(), "machine": platform.machine(), "logical_cpus": os.cpu_count()}
    if sys.platform == "win32":
        import ctypes

        class MEMSTAT(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEMSTAT(dwLength=ctypes.sizeof(MEMSTAT))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            hw["ram_gb"] = round(m.ullTotalPhys / 2**30, 1)
            hw["ram_available_gb"] = round(m.ullAvailPhys / 2**30, 1)
        try:
            ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
            r = subprocess.run([str(ps) if ps.is_file() else "powershell", "-NoProfile", "-NonInteractive", "-Command",
                                "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json"],
                               capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
            g = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
            g = [g] if isinstance(g, dict) else g
            hw["gpus"] = [{"name": str(x.get("Name"))[:80],
                           "adapter_ram_gb": round(x["AdapterRAM"] / 2**30, 1) if x.get("AdapterRAM") else None}
                          for x in g]
            hw["gpu_note"] = "AdapterRAM from Win32_VideoController is capped at 4 GB by the API; not a VRAM measurement"
        except (OSError, subprocess.TimeoutExpired, ValueError):
            hw["gpus"] = None
    return hw


_PF = {"avx": 39, "avx2": 40, "avx512f": 41}  # IsProcessorFeaturePresent ids
_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def cpu_info() -> dict:
    """CPU identity and the instruction-set features local inference cares about (LAI §5). Windows only."""
    out: dict = {}
    if sys.platform != "win32":
        return out
    import ctypes
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            out["name"] = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except OSError:
        pass
    k32 = ctypes.windll.kernel32
    out["features"] = sorted(f for f, i in _PF.items() if k32.IsProcessorFeaturePresent(i))
    return out


def gpu_registry() -> list[dict]:
    """Display adapters with their dedicated memory from the driver's registry entry (64-bit qwMemorySize, accurate
    above 4 GB unlike Win32_VideoController.AdapterRAM). Read-only."""
    gpus = []
    if sys.platform != "win32":
        return gpus
    import winreg
    try:
        cls = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS)
    except OSError:
        return gpus
    i = 0
    while True:
        try:
            sub = winreg.EnumKey(cls, i)
        except OSError:
            break
        i += 1
        if not re.fullmatch(r"\d{4}", sub):
            continue
        try:
            with winreg.OpenKey(cls, sub) as k:
                name = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                try:
                    mem = int(winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0])
                except OSError:
                    raw = winreg.QueryValueEx(k, "HardwareInformation.MemorySize")[0]
                    mem = int.from_bytes(raw, "little") if isinstance(raw, bytes) else int(raw)
        except (OSError, ValueError):
            continue
        vendor = ("nvidia" if re.search(r"nvidia|geforce|rtx|quadro", name, re.I) else
                  "amd" if re.search(r"amd|radeon", name, re.I) else "intel" if re.search(r"intel", name, re.I) else "other")
        gpus.append({"name": name[:100], "vendor": vendor, "dedicated_memory_gb": round(mem / 2**30, 1) if mem else None,
                     "memory_source": "driver registry (qwMemorySize); integrated GPUs report a reserved carve-out, not usable VRAM"})
    return gpus


def nvidia_live() -> list[dict] | None:
    """Live NVIDIA memory and utilisation via nvidia-smi when the driver provides it; None when not present."""
    exe = shutil.which("nvidia-smi") or str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe")
    if not Path(exe).is_file():
        return None
    try:
        r = subprocess.run([exe, "--query-gpu=name,memory.total,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    rows = []
    for line in r.stdout.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) == 4:
            rows.append({"name": p[0], "vram_total_gb": round(float(p[1]) / 1024, 1), "vram_free_gb": round(float(p[2]) / 1024, 1),
                         "utilization_pct": float(p[3])})
    return rows


def inference_backends(tools: dict) -> dict:
    """Acceleration backends each runtime has INSTALLED (not verified: a backend counts as verified on this host only
    after a run used it — recorded by qualifications). LAI §5: never claim an unverified backend."""
    out: dict = {}
    oll = (tools.get("ollama") or {}).get("selected")
    if oll:
        lib = Path(oll).parent / "lib" / "ollama"
        if lib.is_dir():
            names = sorted(d.name for d in lib.iterdir() if d.is_dir())
            out["ollama"] = {"installed": ["cpu"] + names, "status": "installed, not verified"}
    lms = (tools.get("lms") or {}).get("selected")
    if lms:
        try:
            r = subprocess.run([lms, "runtime", "ls"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, creationflags=NO_WINDOW)
            engines, selected = [], None
            for line in r.stdout.splitlines():
                m = re.match(r"\s*(llama\.cpp-[\w.-]+@[\w.]+)\s*(\S*)", line)
                if m:
                    engines.append(m.group(1))
                    if m.group(2) in ("✓", "\u2713"):
                        selected = m.group(1)
            out["lmstudio"] = {"installed": engines, "selected": selected, "status": "installed, not verified"}
        except (OSError, subprocess.TimeoutExpired):
            pass
    return out


def discover(data_root: Path, probe_versions: bool = True, probe_runtimes: bool = True,
             rules_file: Path | None = None) -> dict:
    """Build this host's profile: identity, hardware, tools/harnesses/local runtimes found. Writes host-profile.json."""
    ident = identity(data_root)
    tools = {}
    for name, rule in load_rules(data_root, rules_file).items():
        c = candidates(rule)
        if probe_versions:
            for e in c[:3]:
                e["version"] = version(e["path"])
        entry = {"role": rule.get("role", "tool"), "found": c, "selected": next((e["path"] for e in c if e["auto_select"]), None)}
        if rule.get("harness"):
            entry["harness"] = rule["harness"]
            manifest = DISCOVERY_FILE.parent / "adapters" / f"{rule['harness']}.json"
            entry["adapter_manifest"] = manifest.is_file()
            if manifest.is_file():
                try:
                    # drafts say "qualified": false; the established manifests (kilo, claude-code) carry no flag
                    entry["qualified"] = json.loads(manifest.read_text(encoding="utf-8")).get("qualified", True) is not False
                except (OSError, ValueError):
                    entry["qualified"] = False
            if probe_versions and entry["selected"] and rule["harness"] in ("antigravity", "codex"):
                entry["status"] = harness_status(rule["harness"], entry["selected"])
        if rule.get("endpoint") and probe_runtimes:
            endpoint = rule["endpoint"]
            if name == "lms":  # D64: the owner's LM Studio server may not be on the default port (found: 1235)
                import localroute
                port = localroute.lmstudio_port()
                if port:
                    endpoint = re.sub(r":\d+/", f":{port}/", endpoint, count=1)
            entry["endpoint"] = endpoint
            rule = {**rule, "endpoint": endpoint}
            entry["service"] = loopback_probe(rule["endpoint"])
        tools[name] = entry
    hw = hardware()
    hw["cpu"] = cpu_info()
    hw["gpus_registry"] = gpu_registry()
    nv = nvidia_live()
    if nv is not None:
        hw["nvidia"] = nv
    hw["backends"] = inference_backends(tools)
    import localmodels  # D64: models each local runtime has on this computer (never loads or unloads anything)
    lms = (tools.get("lms") or {}).get("selected")
    local = localmodels.discover(data_root, lms, hw.get("ram_available_gb")) if probe_runtimes else []
    prof = {"schema": "nexus.host-profile/1", "host_id": ident["host_id"], "name": ident.get("name"),
            "discovered_utc": _utc(), "python": sys.executable, "data_root": str(data_root),
            "hardware": hw, "tools": tools, "local_models": local,
            "notes": ["found = present on disk/PATH; reachable = loopback service answered now; nothing was started "
                      "or installed", "adapter_manifest false = NEXUS cannot drive this harness yet (draft or none)"]}
    _write(data_root / "host-profile.json", prof)
    return prof


def summary(prof: dict) -> list[str]:
    out = [f"host {prof['host_id']} ({prof.get('name')}), data root {prof['data_root']}"]
    hw = prof["hardware"]
    out.append(f"  {hw.get('os')}; {hw.get('logical_cpus')} logical CPUs; RAM {hw.get('ram_gb', '?')} GB; "
               f"GPUs: {', '.join(g['name'] for g in hw.get('gpus') or []) or 'unknown'}")
    for name, t in prof["tools"].items():
        sel = t["selected"] or ("shim only: " + t["found"][0]["path"] if t["found"] else "not found")
        ver = next((e.get("version") for e in t["found"] if e["path"] == t["selected"]), None)
        svc = t.get("service")
        svc_s = "" if svc is None else ("; service reachable" + (f" v{svc['version']}" if svc.get("version") else "")
                                         if svc.get("reachable") else "; service not running")
        drv = "" if "adapter_manifest" not in t else ("" if t["adapter_manifest"] else "; no adapter yet")
        out.append(f"  {name:<9} {t['role']:<13} {sel}{f' ({ver})' if ver else ''}{svc_s}{drv}")
    for m in prof.get("local_models") or []:
        q = m["qualification"]["status"]
        fit = "" if m.get("fits_now") is None else (" fits in free RAM" if m["fits_now"] else " does NOT fit in free RAM now")
        out.append(f"  model    {m['worker_model']:<48} {m.get('params') or '?'} {m.get('quantization') or ''}"
                   f" ~{m.get('memory_estimate_gb')} GB{fit}; tools={'yes' if m['tool_use'] else 'no'}"
                   f" vision={'yes' if m['vision'] else 'no'}; {q}")
    return out
