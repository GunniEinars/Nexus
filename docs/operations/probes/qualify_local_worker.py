"""Real local-model worker qualification (D61): an owned, loopback-only Ollama server with an explicit context
length, and ONE bounded Kilo worker task on a local model through the supervisor code, in a disposable scratch
project (principal disabled). Nothing is installed or pulled; no cloud provider is enabled for the worker.

Usage: python qualify_local_worker.py [MODEL]   (default qwen3:4b-instruct-2507-q4_K_M; must already be on disk)
Writes a JSON summary to stdout. The Ollama server started here is a child in an owned Job Object and is
terminated at the end (D34: only processes NEXUS started)."""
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
MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3:4b-instruct-2507-q4_K_M"
CTX = 32768
root = Path(os.environ.get("QUAL_ROOT") or Path(tempfile.gettempdir()) / "nexus-quallocal") / time.strftime("run-%Y%m%dT%H%M%S")
src_project = Path.home() / ".dcc" / "projects" / os.environ.get("QUAL_SOURCE_PROJECT", "toy-calc") / "command_center.json"
summary: dict = {"model": MODEL, "served_context_requested": CTX, "steps": []}


def step(name, ok, detail=""):
    summary["steps"].append({"step": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)
    return ok


def get(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


import host  # noqa: E402
import ownedjob  # noqa: E402

ollama = next((c["path"] for c in host.candidates(host.load_rules(None)["ollama"]) if c["auto_select"]), None)
if not step("ollama executable discovered", ollama, str(ollama)):
    sys.exit(2)
try:
    get("http://127.0.0.1:11434/api/version", 1)
    step("no other Ollama server is already listening (would not be ours)", False, "port 11434 busy; not touching it")
    sys.exit(3)
except Exception:  # noqa: BLE001
    pass

KILO_CACHE = Path.home() / ".cache" / "kilo"


def cache_listing() -> set[str]:
    """POL2: Kilo installs some packages on demand; record anything it adds during the run (name only)."""
    out = set()
    for sub in ("node_modules", "packages"):
        d = KILO_CACHE / sub
        if d.is_dir():
            for e in d.iterdir():
                out |= {f"{sub}/{e.name}/{c.name}" for c in e.iterdir()} if e.name.startswith("@") and e.is_dir() else {f"{sub}/{e.name}"}
    return out


cache_before = cache_listing()
job = ownedjob.OwnedJob()
env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434", OLLAMA_CONTEXT_LENGTH=str(CTX), OLLAMA_KEEP_ALIVE="10m")
root.mkdir(parents=True, exist_ok=True)
srv_log = open(root / "ollama-serve.log", "wb")
server = job.spawn([ollama, "serve"], stdin=subprocess.DEVNULL, stdout=srv_log, stderr=subprocess.STDOUT, env=env)
try:
    for _ in range(60):
        try:
            v = get("http://127.0.0.1:11434/api/version", 1)
            break
        except Exception:  # noqa: BLE001
            time.sleep(1)
    else:
        step("owned Ollama server answers on loopback", False)
        raise SystemExit(4)
    step("owned Ollama server answers on loopback", True, f"version {v.get('version')}, pid {server.pid}")
    tags = [m["name"] for m in get("http://127.0.0.1:11434/api/tags").get("models", [])]
    if not step("model is on disk and listed", MODEL in tags, ", ".join(tags)):
        raise SystemExit(5)

    # Disposable project: a clone of the scratch repo, principal disabled, one worker.
    repo = root / "repo"  # a fresh run directory every time (git objects are read-only on Windows)
    toy = json.loads(src_project.read_text(encoding="utf-8"))
    subprocess.run(["git", "clone", "-q", toy["main_checkout"], str(repo)], check=True)
    for k, v2 in (("user.name", "nexus-qual"), ("user.email", "qual@example.invalid")):
        subprocess.run(["git", "-C", str(repo), "config", k, v2], check=True)
    proj = root / "project"
    proj.mkdir(parents=True)
    cfg = {"event_store": True, "project_id": "qual-local", "scheduler_authority": "sqlite", "root": str(proj),
           "state_dir": "state", "repo": str(repo), "base_branch": "main", "main_checkout": str(repo),
           "worktree_parent": "worktrees", "worktree_prefix": "wt-", "python": sys.executable,
           "worker_command": toy["worker_command"], "architect_command": toy["architect_command"],
           "runtime": {"model": f"ollama/{MODEL}", "architect_model": "opus", "max_workers": 1, "auto_architect": False,
                       "tick_seconds": 5, "worker_timeout_minutes": 20, "local_context": CTX, "local_min_free_ram_gb": 2,
                       "execution": {"worker": {}}}}
    (proj / "command_center.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.environ["ADCC_CONFIG"] = str(proj / "command_center.json")
    for k in ("ADCC_TASK_ID", "ADCC_ROLE", "DCC_TASK_ID", "DCC_ROLE"):
        os.environ.pop(k, None)
    import orch
    orch.configure(proj / "command_center.json")
    orch.ensure_dirs()
    spec = proj / "L1-spec.md"
    spec.write_text("Add `mul(a, b)` to calc.py returning a * b, and a test `test_mul` in test_calc.py "
                    "(e.g. mul(3, 4) == 12). Run `python -m pytest -q` and make sure all tests pass. Commit your change.",
                    encoding="utf-8")
    try:
        orch.main(["new", "--id", "L1", "--branch", "l1-mul", "--phase", str(spec), "--scope", "calc.py",
                   "--scope", "test_calc.py", "--preamble", str(REPO / "templates" / "prompts" / "generic_preamble.md")])
    except SystemExit as exc:
        if exc.code not in (None, 0):
            print(f"orch new: {exc.code}")
    if not step("task registered", "L1" in orch.load_tasks()):
        raise SystemExit(6)
    t0 = time.time()
    state = None
    while time.time() - t0 < 25 * 60:
        orch.tick(orch.config())
        state = orch.load_tasks()["L1"]["state"]
        if state not in ("READY", "RUNNING"):
            break
        time.sleep(5)
    if state in ("READY", "RUNNING"):  # time limit: cancel through the owned mechanism (D34) before stopping the server
        with orch.StateLock():
            tasks = orch.load_tasks()
            summary["cancel"] = orch.request_task_cancel(tasks, "L1", "qualification time limit reached")
            orch.save_tasks(tasks)
        for _ in range(30):
            orch.tick(orch.config())
            if orch.load_tasks()["L1"]["state"] != "RUNNING":
                break
            time.sleep(2)
    t = orch.load_tasks()["L1"]
    summary["task"] = {k: t.get(k) for k in ("state", "attempts", "branch", "worktree", "kilo_config", "local_wait",
                                             "session_id")}
    summary["duration_s"] = round(time.time() - t0)
    step("worker ran on the local model to a handback", state == "WORKER_DONE",
         f"state={state} after {summary['duration_s']} s")
    owned_cfg = json.loads(Path(t["kilo_config"]).read_text(encoding="utf-8")) if t.get("kilo_config") else {}
    step("worker got the NEXUS-owned config with only the local provider",
         owned_cfg.get("enabled_providers") == ["ollama"], json.dumps(owned_cfg.get("enabled_providers")))
    try:
        ps = get("http://127.0.0.1:11434/api/ps")
        loaded = [{k: m.get(k) for k in ("name", "context_length", "size_vram", "size")} for m in ps.get("models", [])]
    except Exception as exc:  # noqa: BLE001
        loaded = [f"ps failed: {exc}"]
    summary["ollama_ps"] = loaded
    step("server reports the model loaded with the requested context", any(
        isinstance(m, dict) and m.get("context_length") == CTX for m in loaded), json.dumps(loaded))
    import store
    s = store.Store(orch.STATE / "dcc.sqlite3", "qual-local")
    try:
        evs = [e for e in s.read_since(0, limit=20000) if e.get("run_id", "") and e["run_id"].startswith("L1-")]
    finally:
        s.close()
    models = sorted({str(e.get("model")) for e in evs if e.get("model")})
    providers = sorted({str(e.get("provider")) for e in evs if e.get("provider")})
    summary["observed"] = {"events": len(evs), "models": models, "providers": providers}
    step("observed model is the local one (from normalized events)", models and all("qwen3" in m or m == "default" for m in models),
         f"models={models} providers={providers}")
    if t.get("worktree") and Path(t["worktree"]).exists():
        diff = subprocess.run(["git", "-C", t["worktree"], "diff", "--stat", "main...HEAD"], capture_output=True, text=True).stdout
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=t["worktree"], capture_output=True, text=True)
        summary["diff_stat"] = diff.strip()
        summary["tests_tail"] = tests.stdout.strip().splitlines()[-1:] if tests.stdout else []
        step("independent re-run of the tests in the worker's worktree", tests.returncode == 0,
             f"{summary['tests_tail']}; diff: {diff.strip().splitlines()[-1:] if diff.strip() else 'none'}")
finally:
    added = sorted(cache_listing() - cache_before)
    summary["kilo_cache_added"] = added
    step("Kilo installed nothing new into its cache during the run", not added, ", ".join(added) or "none")
    job.terminate()
    server.wait(timeout=30)
    job.close()
    srv_log.close()
    try:
        get("http://127.0.0.1:11434/api/version", 1)
        step("owned Ollama server stopped", False)
    except Exception:  # noqa: BLE001
        step("owned Ollama server stopped", True)
print(json.dumps(summary, indent=2))
