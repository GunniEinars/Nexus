"""Mobile visual checkpoint (LAI §13): real NEXUS Mobile pages from the loopback gateway in a headless Edge "phone"
(390x844, isolated profile), paired through the real flow and confirmed on the workstation CLI; then the device is
revoked and remote access disabled again. Loopback only; nothing leaves the computer.

Usage: python mobile_gallery.py <out dir> [project=dcc-auto]"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src" / "command_center"))
OUT = Path(sys.argv[1])
PROJECT = sys.argv[2] if len(sys.argv) > 2 else "dcc-auto"
PY = sys.executable
LAUNCHER = str(Path.home() / ".dcc" / "bin" / "dcc.py")
STATIC = str(REPO / "apps" / "desktop" / "dist-mobile")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT, CDP = 47124, 9341
OUT.mkdir(parents=True, exist_ok=True)


def dcc(*a):
    r = subprocess.run([PY, LAUNCHER, *a], capture_output=True, text=True, timeout=120)
    return r.stdout


def cdp_page():
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{CDP}/json/list", timeout=2) as r:
                pages = [t for t in json.loads(r.read()) if t["type"] == "page"]
            if pages:
                return pages[0]
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
    raise SystemExit("no Edge page")


serve = subprocess.Popen([PY, LAUNCHER, "remote", "serve", "--port", str(PORT), "--static", STATIC, "--max-seconds", "600"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="nexus-mobile-edge-")
edge = None
dev = None
try:
    time.sleep(3)
    dcc("remote", "enable")
    pairing = json.loads(dcc("remote", "pair", "--name", "Visual checkpoint (headless)", "--project", PROJECT))
    import ownedjob  # D72 (G15a): Edge runs in an owned Job Object and ends through it (D34)
    edge_job = ownedjob.OwnedJob()
    edge = edge_job.spawn([EDGE, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={profile}",
                             "--window-size=390,844", "--no-first-run", "--disable-extensions",
                             f"http://127.0.0.1:{PORT}/app/pair#{pairing['pairing_secret']}"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp_page()
    drive = subprocess.Popen(["node", str(Path(__file__).with_name("mobile_gallery_drive.mjs")), str(CDP), str(OUT), PROJECT,
                              str(PORT)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    # pairing: wait for the device to appear pending, confirm it with the shown code
    for _ in range(40):
        devs = json.loads(dcc("remote", "status"))["devices"]
        pend = [d for d in devs if d.get("status") == "pending" and d.get("name", "").startswith("Visual checkpoint")]
        if pend:
            dev = pend[-1]["device_id"]
            break
        time.sleep(1)
    if not dev:
        raise SystemExit("device did not pair")
    code = {d["device_id"]: d["confirmation_code"] for d in json.loads(dcc("remote", "pending"))}[dev]  # G6f/D84
    print(dcc("remote", "confirm", dev, code).strip())
    out, err = drive.communicate(timeout=300)
    print(out.strip(), err.strip()[-500:])
finally:
    if dev:
        print("revoke:", dcc("remote", "revoke", dev).strip())
    print("disable:", dcc("remote", "disable").strip())
    if edge:
        edge_job.terminate()  # the whole owned Edge tree (D34)
        edge_job.close()
    serve.terminate()
