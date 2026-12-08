"""Tailscale route guard for NEXUS Mobile (D133, owner mandate DECIDE9 §6).

The approved cross-network route (D132) is Tailscale Personal with Serve inside the tailnet only. NEXUS never configures
Tailscale itself; the owner does (written steps). NEXUS only VERIFIES, at keeper start and periodically, that the
configuration still matches what the owner approved:

* Serve exposes exactly HTTPS 443 and forwards only to the mobile gateway's fixed loopback port (never the local API
  or any other port; no TCP forwarders);
* Funnel is off everywhere (no public exposure);
* tailnet lock is enabled; this node's key expiry is on.

On any difference the mobile remote path is DISABLED and an owner alert is written; `dcc remote enable` is refused until
the owner acknowledges (`dcc remote tailnet-ack`). Not installed = the remote path is simply unavailable (no alert).
Port mapping off (`TS_DISABLE_PORTMAPPER`) and the tailnet policy (ACL, no funnel nodeAttr) are verified by the owner at
install and listed by `dcc remote doctor`; the CLI cannot prove them, and that is disclosed, not assumed.

Agents never run the tailscale CLI (path-boundary plugin, privacy rules and Kilo bash denies, D133); this module runs in
the owner's keeper and CLI only.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

API_PORT_DEFAULT = 51800


def find_cli() -> str | None:
    hit = shutil.which("tailscale")
    if hit:
        return hit
    pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
    return str(pf) if pf.is_file() else None


def _runner(cli: str):
    def run(*args: str) -> tuple[int, str]:
        r = subprocess.run([cli, *args], capture_output=True, text=True, timeout=30,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        return r.returncode, r.stdout
    return run


def _local_port(proxy: str) -> int | None:
    p = proxy.strip().lower()
    for prefix in ("http://127.0.0.1:", "http://localhost:", "https+insecure://127.0.0.1:", "https+insecure://localhost:"):
        if p.startswith(prefix):
            try:
                return int(p[len(prefix):].split("/", 1)[0])
            except ValueError:
                return None
    return None


def check(gateway_port: int | None, run=None, api_port: int = API_PORT_DEFAULT) -> dict:
    """{state: not_configured|ok|drift|error, problems: [...]} - read-only. Not installed is the normal
    local-only state (D140): "remote: not configured, local-only"."""
    if run is None:
        cli = find_cli()
        if cli is None:
            return {"state": "not_configured", "problems": [], "message": "remote: not configured, local-only"}
        run = _runner(cli)
    problems = []
    rc, out = run("serve", "status", "--json")
    if rc != 0:
        return {"state": "error", "problems": ["`tailscale serve status` failed (is Tailscale running?)"]}
    try:
        serve = json.loads(out or "{}") or {}
    except ValueError:
        return {"state": "error", "problems": ["unreadable `tailscale serve status --json` output"]}
    if any(bool(v) for v in (serve.get("AllowFunnel") or {}).values()):
        problems.append("Funnel is enabled (public internet exposure)")
    for port, h in (serve.get("TCP") or {}).items():
        if str(port) != "443":
            problems.append(f"Serve exposes tailnet port {port} (only 443 is approved)")
        if isinstance(h, dict) and h.get("TCPForward"):
            problems.append(f"Serve forwards raw TCP on {port} to {h.get('TCPForward')}")
    if not gateway_port:
        if serve.get("Web"):
            problems.append("no approved gateway port is recorded (dcc remote tailnet-expect --port N)")
    for site, web in (serve.get("Web") or {}).items():
        for path, handler in ((web or {}).get("Handlers") or {}).items():
            proxy = (handler or {}).get("Proxy")
            target = _local_port(proxy) if proxy else None
            if path != "/":
                problems.append(f"Serve handler on {site}{path}: only '/' is approved")
            if proxy is None:
                problems.append(f"Serve handler on {site}{path} is not a proxy (files or text are not approved)")
            elif target == api_port:
                problems.append(f"Serve forwards {site}{path} to the local API port {api_port}")
            elif gateway_port and target != gateway_port:
                problems.append(f"Serve forwards {site}{path} to {proxy}, not the mobile gateway port {gateway_port}")
    rc, out = run("lock", "status", "--json")
    try:
        lock = json.loads(out or "{}") if rc == 0 else {}
    except ValueError:
        lock = {}
    if not lock.get("Enabled"):
        problems.append("tailnet lock is not enabled")
    rc, out = run("status", "--json")
    try:
        st = json.loads(out or "{}") if rc == 0 else {}
    except ValueError:
        st = {}
    me = st.get("Self") or {}
    if me and not me.get("KeyExpiry"):
        problems.append("this node's key expiry is disabled")
    return {"state": "drift" if problems else "ok", "problems": problems}


def _paths(root: Path) -> tuple[Path, Path]:
    d = Path(root) / "remote"
    d.mkdir(parents=True, exist_ok=True)
    return d / "tailnet.json", d / "tailnet-alert.json"


def expected_port(root: Path) -> int | None:
    cfg, _ = _paths(root)
    try:
        return int(json.loads(cfg.read_text(encoding="utf-8")).get("gateway_port") or 0) or None
    except (OSError, ValueError):
        return None


def set_expected_port(root: Path, port: int) -> dict:
    if not 1024 <= int(port) <= 65535 or int(port) == API_PORT_DEFAULT:
        raise ValueError("the mobile gateway port must be 1024..65535 and not the local API port")
    cfg, _ = _paths(root)
    cfg.write_text(json.dumps({"gateway_port": int(port), "set_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}),
                   encoding="utf-8")
    return {"gateway_port": int(port)}


def alert(root: Path) -> dict | None:
    _, a = _paths(root)
    try:
        return json.loads(a.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def enforce(root: Path, result: dict, remote_state) -> dict:
    """On drift: disable the mobile path and raise the owner alert (kept until acknowledged). Returns the action."""
    if result.get("state") != "drift":
        return {"action": "none", "state": result.get("state")}
    _, a = _paths(root)
    a.write_text(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "problems": result["problems"]}, indent=2), encoding="utf-8")
    was = bool(remote_state.load().get("enabled"))
    remote_state.set_enabled(False)
    return {"action": "disabled_and_alerted", "was_enabled": was, "problems": result["problems"]}


def acknowledge(root: Path) -> bool:
    _, a = _paths(root)
    if a.exists():
        a.unlink()
        return True
    return False
