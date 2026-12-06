"""W3 UI native end-to-end against a REAL project supervisor (default dcc-auto): launch the freshly built desktop on
that project's native lane with a loopback DevTools port, drive the Visual feedback view (w3_ui_drive.mjs), then
close the instance gracefully and release the lane. Only the lane lock, native.py launch/close and the project's
own command inbox are used; the running supervisor executes the commands (no in-process ticks).

Usage: python qualify_w3_ui.py [PROJECT] [OUT_DIR] [DRIVER.mjs] [DRIVER ARGS...]   (default driver: w3_ui_drive.mjs)"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PROJECT = sys.argv[1] if len(sys.argv) > 1 else "dcc-auto"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else REPO / "docs" / "design" / "screenshots" / "2026-12-05")
os.environ["ADCC_CONFIG"] = str(Path.home() / ".dcc" / "projects" / PROJECT / "command_center.json")
for k in ("ADCC_TASK_ID", "ADCC_ROLE"):
    os.environ.pop(k, None)
sys.path.insert(0, str(REPO / "src" / "command_center"))
import orch  # noqa: E402
import native  # noqa: E402

orch.configure(os.environ["ADCC_CONFIG"])
DRIVER = sys.argv[3] if len(sys.argv) > 3 else "w3_ui_drive.mjs"
PKG, CDP = "QUALW3UI", 9339
exe = str(REPO / "apps" / "desktop" / "src-tauri" / "target" / "release" / "dcc-desktop.exe")
try:
    orch.main(["heavy", "acquire", "--package", PKG, "--lane", "native", "--pid", str(os.getpid()),
               "--summary", "W3 UI native end-to-end"])
except SystemExit:
    pass
rc = 1
try:
    if native.launch(PKG, "W3 UI native end-to-end", CDP, 120, [exe]) != 0:
        print("FAIL launch")
    else:
        time.sleep(8)
        OUT.mkdir(parents=True, exist_ok=True)
        rc = subprocess.run(["node", str(Path(__file__).with_name(DRIVER)), str(CDP), str(OUT), *sys.argv[4:]]).returncode
finally:
    print("close:", native.close(PKG))
    try:
        orch.main(["heavy", "release", "--package", PKG, "--lane", "native"])
    except SystemExit:
        pass
print("RESULT", "PASS" if rc == 0 else "FAIL")
sys.exit(rc)
