"""Wait until the owner is not using local models, then qualify one (INK: "once the model is available and resources
permit"; "do not interrupt my Bionic testing").

Starts qualify_local_model.py only after LM Studio has had NO model loaded for IDLE_MIN consecutive minutes and the
model's memory estimate fits in the RAM free at that moment. Polls once a minute with read-only calls; gives up after
MAX_HOURS. Usage: python wait_and_qualify.py <worker model> [IDLE_MIN=15] [MAX_HOURS=8]"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src" / "command_center"))
import host  # noqa: E402
import localmodels  # noqa: E402

MODEL = sys.argv[1]
IDLE_MIN = int(sys.argv[2]) if len(sys.argv) > 2 else 15
MAX_HOURS = float(sys.argv[3]) if len(sys.argv) > 3 else 8
lms = next((c["path"] for c in host.candidates(host.load_rules(None)["lms"]) if c["auto_select"]), None)
size = next((m.get("size_bytes") for m in localmodels.lmstudio(lms) if m["worker_model"] == MODEL), None)
need = localmodels.memory_estimate_gb(size) or 0
idle_since, end = None, time.time() + MAX_HOURS * 3600
print(f"watching for {MODEL}: need ~{need} GB free and {IDLE_MIN} idle minutes", flush=True)
while time.time() < end:
    r = subprocess.run([lms, "ps", "--json"], capture_output=True, text=True, timeout=60, creationflags=0x08000000)
    try:
        loaded = json.loads(r.stdout or "[]")
    except ValueError:
        loaded = ["unknown"]
    free = host.hardware().get("ram_available_gb") or 0
    if loaded:
        idle_since = None
    elif idle_since is None:
        idle_since = time.time()
    idle = (time.time() - idle_since) / 60 if idle_since else 0
    if idle >= IDLE_MIN and free >= need:
        print(f"idle {idle:.0f} min, free {free} GB: starting qualification", flush=True)
        sys.exit(subprocess.run([sys.executable, str(HERE / "qualify_local_model.py"), MODEL]).returncode)
    time.sleep(60)
print("gave up: the owner kept using local models or memory stayed short", flush=True)
sys.exit(9)
