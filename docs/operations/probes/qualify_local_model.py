"""Controlled local coding-agent qualification of ANY discovered local model (D64; owner mandate INK).

Usage: python qualify_local_model.py <worker model>      e.g. lmstudio/thinkingmachines/inkling-2-mini
                                                              ollama/qwen3:4b-instruct-2507-q4_K_M

What it verifies, through the real supervisor code and the real Kilo worker harness in a disposable scratch project
(principal disabled, one worker, loopback only, no cloud provider enabled for the worker):
  1. repository investigation + file modification + tool execution + test execution: a planted bug makes a test fail;
     the worker must find and fix it, add a function with a test, run the tests and commit (handback = WORKER_DONE);
  2. correction: the supervisor sends a CONTINUE correction; the worker must extend its work (second handback);
  3. cancellation: a second task is cancelled while running through the owned Job Object (D34);
  plus: the observed model in normalized events is the local one; the worker had only the local provider; the
  independent test re-run in the worktree passes.

Owner protection (INK): the model is loaded only when it fits in the RAM free NOW and NO other model is loaded
(the owner may be using LM Studio/Bionic); during the run any other model appearing aborts the run; only what this
probe loaded/started is unloaded/stopped. Nothing is downloaded. Results go to stdout (JSON) and to the host's
qualification record (`<data root>/models/qualifications.json`).
"""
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
import host  # noqa: E402
import localmodels  # noqa: E402
import localroute  # noqa: E402

MODEL = sys.argv[1]
CTX = int(os.environ.get("QUAL_CONTEXT", "32768"))
RUN_LIMIT_S = int(os.environ.get("QUAL_RUN_LIMIT_S", "1500"))
PROV, NAME = localroute.split_model(MODEL)
if PROV is None:
    sys.exit(f"{MODEL!r} is not a local model id (ollama/... or lmstudio/...)")
DATA_ROOT = Path(os.environ.get("DCC_DATA_ROOT") or Path.home() / ".dcc")
# LM Studio: our own instance under our own identifier, so an owner's load of the same model is a separate instance
# that we can see, never touch, and yield to (INK).
QUAL_ID = f"nexus-qual-{time.strftime('%H%M%S')}" if PROV == "lmstudio" else NAME
RUN_MODEL = f"lmstudio/{QUAL_ID}" if PROV == "lmstudio" else MODEL
root = Path(os.environ.get("QUAL_ROOT") or Path(tempfile.gettempdir()) / "nexus-qualmodel") / time.strftime("run-%Y%m%dT%H%M%S")
root.mkdir(parents=True, exist_ok=True)
summary: dict = {"model": MODEL, "context": CTX, "run_dir": str(root), "steps": []}
tools = {n: next((c["path"] for c in host.candidates(r) if c["auto_select"]), None)
         for n, r in host.load_rules(DATA_ROOT).items() if n in ("lms", "ollama")}
cleanup: list = []


def step(name, ok, detail=""):
    summary["steps"].append({"step": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)
    return ok


def get(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


def lms(*args, timeout=600):
    return subprocess.run([tools["lms"], *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=0x08000000)


def loaded_now() -> list[str]:
    if PROV == "lmstudio":
        try:
            return [str(m.get("identifier") or m.get("modelKey")) for m in json.loads(lms("ps", "--json").stdout or "[]")]
        except ValueError:
            return []
    return sorted(localroute.loaded_models("ollama", {}) or [])


import atexit  # noqa: E402

_finished = []


def _cleanup_at_exit():
    if not _finished:
        for fn in reversed(cleanup):
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass


atexit.register(_cleanup_at_exit)


def finish(code: int):
    _finished.append(True)
    for fn in reversed(cleanup):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            step("cleanup", False, exc)
    status = "qualified" if summary.get("qualified") else "not_qualified"
    if summary.get("reached_run"):
        localmodels.record_qualification(DATA_ROOT, MODEL, status, f"qualify_local_model.py {root.name}",
                                         {k: summary.get(k) for k in ("duration_s", "observed", "context", "failures")})
    print(json.dumps(summary, indent=2))
    sys.exit(code)


# ------------------------------------------------------------------------------- preconditions (owner protection)
hw = host.hardware()
info = next((m for m in localmodels.discover(DATA_ROOT, tools.get("lms"), hw.get("ram_available_gb"), CTX)
             if m["worker_model"] == MODEL), None)
if not step("model discovered on this computer", info, json.dumps({k: (info or {}).get(k) for k in (
        "params", "quantization", "size_bytes", "tool_use", "vision", "max_context", "memory_estimate_gb")})):
    finish(2)
held = loaded_now()
# Any loaded model -- including the candidate itself -- was loaded by someone else (the owner, e.g. Bionic): a
# qualification would compete with it. Found on the first run 2026-12-05 (the owner had Inkling loaded and busy).
if not step("no model is loaded by anyone else (the owner may be using it)", not held, ", ".join(held) or "none"):
    finish(3)
need, free = info["memory_estimate_gb"], hw.get("ram_available_gb")
if not step("fits in the RAM free now", info["loaded"] or (need and free and need <= free), f"need ~{need} GB, free {free} GB"):
    finish(4)

# --------------------------------------------------------------------------------------------- runtime + model
if PROV == "lmstudio":
    if "not running" in (lms("server", "status").stdout + lms("server", "status").stderr).lower():
        r = lms("server", "start")
        step("LM Studio server started for the qualification (stopped again at the end)", r.returncode == 0, r.stdout[-200:])
        cleanup.append(lambda: lms("server", "stop"))
    t0 = time.time()
    r = lms("load", NAME, "--context-length", str(CTX), "--identifier", QUAL_ID, "--ttl", "1800", "-y", timeout=1800)  # ttl: self-unloads if this probe dies
    cleanup.append(lambda: lms("unload", QUAL_ID))  # only our own instance, by its identifier
    if not step("model loaded as our own instance with the requested context", r.returncode == 0 and QUAL_ID in loaded_now(),
                f"{QUAL_ID}; {round(time.time() - t0)} s; {(r.stdout + r.stderr)[-200:]}"):
        finish(5)
else:
    import ownedjob
    try:
        get("http://127.0.0.1:11434/api/version", 1)
        step("Ollama server already running (not ours; used as is)", True)
    except Exception:  # noqa: BLE001
        job = ownedjob.OwnedJob()
        env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434", OLLAMA_CONTEXT_LENGTH=str(CTX))
        log = open(root / "ollama-serve.log", "wb")
        srv = job.spawn([tools["ollama"], "serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env)
        cleanup.append(lambda: (job.terminate(), srv.wait(timeout=30), job.close(), log.close()))
        for _ in range(60):
            try:
                get("http://127.0.0.1:11434/api/version", 1)
                break
            except Exception:  # noqa: BLE001
                time.sleep(1)
        step("owned Ollama server answers on loopback", True, f"pid {srv.pid}")

# ------------------------------------------------------------------------------------ performance (LAI §9)
def calibrate() -> dict:
    """One short request with a ~1,500-token prompt: time to first token (prefill), generation speed. LM Studio
    reports its own stats on /api/v0; others are timed client-side."""
    import localroute
    base = localroute.base_url(PROV, {})
    filler = "def f(x):\n    return x + 1\n" * 160
    body = {"model": QUAL_ID, "messages": [{"role": "user", "content": filler + "\nReply with the word OK."}],
            "max_tokens": 48, "temperature": 0, "stream": False}
    url = base + ("/api/v0/chat/completions" if PROV == "lmstudio" else "/v1/chat/completions")
    t0 = time.time()
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        out = json.loads(r.read())
    wall = time.time() - t0
    usage, stats = out.get("usage") or {}, out.get("stats") or {}
    ttft = stats.get("time_to_first_token")
    pt = usage.get("prompt_tokens")
    return {"prompt_tokens": pt, "completion_tokens": usage.get("completion_tokens"), "wall_s": round(wall, 1),
            "time_to_first_token_s": ttft, "prefill_tok_s": round(pt / ttft, 1) if pt and ttft else None,
            "generation_tok_s": stats.get("tokens_per_second"), "source": "LM Studio stats" if stats else "client timing"}


SAMPLES: list = []


def sampler(stop_flag):
    import threading
    def run():
        while not stop_flag.is_set():
            try:
                r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                    "(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average"],
                                   capture_output=True, text=True, timeout=30, creationflags=0x08000000)
                cpu = float(r.stdout.strip() or "nan")
            except Exception:  # noqa: BLE001
                cpu = None
            SAMPLES.append({"t": round(time.time()), "free_ram_gb": host.hardware().get("ram_available_gb"), "cpu_pct": cpu})
            stop_flag.wait(30)
    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th


try:
    perf = calibrate()
    summary["performance"] = perf
    step("calibration request answered (prefill and generation speed recorded)", perf.get("completion_tokens"), json.dumps(perf))
except Exception as exc:  # noqa: BLE001
    step("calibration request answered", False, exc)
    finish(6)
import threading  # noqa: E402

_stop = threading.Event()
sampler(_stop)
cleanup.append(lambda: (_stop.set(), summary.update(resources={
    "samples": len(SAMPLES), "min_free_ram_gb": min((x["free_ram_gb"] or 99) for x in SAMPLES) if SAMPLES else None,
    "max_cpu_pct": max((x["cpu_pct"] or 0) for x in SAMPLES) if SAMPLES else None})))

# ------------------------------------------------------------------------------------------- scratch project
toy = json.loads((DATA_ROOT / "projects" / os.environ.get("QUAL_SOURCE_PROJECT", "toy-calc") / "command_center.json")
                 .read_text(encoding="utf-8"))
repo = root / "repo"
subprocess.run(["git", "clone", "-q", toy["main_checkout"], str(repo)], check=True)
for k, v in (("user.name", "nexus-qual"), ("user.email", "qual@example.invalid")):
    subprocess.run(["git", "-C", str(repo), "config", k, v], check=True)
calc = (repo / "calc.py").read_text(encoding="utf-8")
(repo / "calc.py").write_text(calc.replace("return divide(sum(values), len(values))",
                                           "return divide(len(values), sum(values))"), encoding="utf-8")  # planted bug
subprocess.run(["git", "-C", str(repo), "commit", "-qam", "refactor mean"], check=True)
proj = root / "project"
proj.mkdir()
cfg = {"event_store": True, "project_id": "qual-model", "scheduler_authority": "sqlite", "root": str(proj),
       "state_dir": "state", "repo": str(repo), "base_branch": "main", "main_checkout": str(repo),
       "worktree_parent": "worktrees", "worktree_prefix": "wt-", "python": sys.executable,
       "worker_command": toy["worker_command"], "architect_command": toy["architect_command"],
       "runtime": {"model": RUN_MODEL, "architect_model": "opus", "max_workers": 1, "auto_architect": False,
                   "tick_seconds": 5, "local_context": CTX, "local_min_free_ram_gb": 1, "local_allow_load": False,
                   "local_lean_agent": os.environ.get("QUAL_LEAN") == "1"}}
(proj / "command_center.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
os.environ["ADCC_CONFIG"] = str(proj / "command_center.json")
for k in ("ADCC_TASK_ID", "ADCC_ROLE", "DCC_TASK_ID", "DCC_ROLE"):
    os.environ.pop(k, None)
import orch  # noqa: E402

orch.configure(proj / "command_center.json")
orch.ensure_dirs()
summary["reached_run"] = True
preamble = str(REPO / "templates" / "prompts" / "generic_preamble.md")


def new_task(tid, branch, text):
    spec = proj / f"{tid}-spec.md"
    spec.write_text(text, encoding="utf-8")
    try:
        orch.main(["new", "--id", tid, "--branch", branch, "--phase", str(spec), "--scope", "calc.py",
                   "--scope", "test_calc.py", "--preamble", preamble])
    except SystemExit as exc:
        if exc.code not in (None, 0):
            print(f"orch new: {exc.code}")


def drive(tid, until_states, limit_s, watch_owner=True):
    t0 = time.time()
    while time.time() - t0 < limit_s:
        orch.tick(orch.config())
        st = orch.load_tasks()[tid]["state"]
        if st in until_states:
            return st, round(time.time() - t0)
        if watch_owner and [m for m in loaded_now() if m != QUAL_ID]:
            return "OWNER_ACTIVITY", round(time.time() - t0)
        time.sleep(5)
    return orch.load_tasks()[tid]["state"], round(time.time() - t0)


def cancel(tid, why):
    with orch.StateLock():
        tasks = orch.load_tasks()
        res = orch.request_task_cancel(tasks, tid, why)
        orch.save_tasks(tasks)
    return res


def run_tests(wt):
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=wt, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout.strip().splitlines() or [""])[-1]


failures = []
new_task("Q1", "q1-fix-and-mul", "The test suite currently fails. Investigate the repository, find the bug and fix it "
         "with the smallest correct change. Then add `mul(a, b)` returning a * b to calc.py and a test `test_mul` in "
         "test_calc.py. Run `python -m pytest -q` until every test passes, commit your changes, and hand back.")
state, dur = drive("Q1", ("WORKER_DONE", "WORKER_FAILED", "DISPATCH_FAILED", "CANCELLED"), RUN_LIMIT_S)
summary["duration_s"] = dur
if state in ("READY", "RUNNING", "OWNER_ACTIVITY"):
    cancel("Q1", "qualification time limit or owner activity")
    drive("Q1", ("CANCELLED", "WORKER_FAILED"), 120, watch_owner=False)
step("1 investigation, modification, tools, tests and handback within the limit", state == "WORKER_DONE",
     f"state={state} after {dur} s")
if state == "OWNER_ACTIVITY":
    step("another model was loaded during the run: stopped to leave the owner's use undisturbed", False)
t = orch.load_tasks()["Q1"]
wt = t.get("worktree")
if state == "WORKER_DONE" and wt:
    diff = subprocess.run(["git", "-C", wt, "diff", "--stat", "main...HEAD"], capture_output=True, text=True).stdout.strip()
    ok, tail = run_tests(wt)
    fixed = "divide(sum(values), len(values))" in Path(wt, "calc.py").read_text(encoding="utf-8")
    has_mul = "def mul" in Path(wt, "calc.py").read_text(encoding="utf-8")
    step("planted bug fixed and mul added in committed changes", fixed and has_mul and bool(diff), diff.splitlines()[-1:] if diff else "no commits")
    step("independent re-run of the tests passes", ok, tail)
    if not (fixed and has_mul and ok):
        failures.append("task 1 result incorrect")
    # 2. correction
    corr = proj / "Q1-correction.md"  # --continue-prompt takes a FILE (first run passed text: probe bug, 2026-12-05)
    corr.write_text("Correction from review: also add a test `test_mul_negative` for negative numbers in test_calc.py, "
                    "run the tests, commit and hand back.", encoding="utf-8")
    try:
        orch.main(["set", "Q1", "CONTINUE", "--continue-prompt", str(corr)])
    except SystemExit:
        pass
    state2, dur2 = drive("Q1", ("WORKER_DONE", "WORKER_FAILED", "CANCELLED"), RUN_LIMIT_S)
    neg = wt and "test_mul_negative" in Path(wt, "test_calc.py").read_text(encoding="utf-8")
    ok2, tail2 = run_tests(wt)
    step("2 correction applied and handed back again", state2 == "WORKER_DONE" and neg and ok2, f"state={state2} after {dur2} s; {tail2}")
    if not (state2 == "WORKER_DONE" and neg and ok2):
        failures.append("correction")
else:
    failures.append("task 1 did not hand back")
# 3. cancellation
new_task("Q2", "q2-cancel", "Write thorough docstrings for every function in calc.py, run the tests and commit.")
s3, _ = drive("Q2", ("RUNNING",), 120)
time.sleep(20)
res = cancel("Q2", "qualification: cancellation check")
s3, d3 = drive("Q2", ("CANCELLED", "WORKER_FAILED", "WORKER_DONE"), 180, watch_owner=False)
step("3 running worker cancelled through the owned Job Object", s3 == "CANCELLED", f"{res.get('state')} -> {s3} in {d3} s")
if s3 != "CANCELLED":
    failures.append("cancellation")
# provenance
owned = json.loads(Path(t["kilo_config"]).read_text(encoding="utf-8")) if t.get("kilo_config") else {}
step("worker had only the local provider (no cloud fallback)", owned.get("enabled_providers") == [PROV], owned.get("enabled_providers"))
import store  # noqa: E402

s = store.Store(orch.STATE / "dcc.sqlite3", "qual-model")
try:
    evs = [e for e in s.read_since(0, limit=50000) if str(e.get("run_id", "")).startswith("Q1-")]
finally:
    s.close()
models = sorted({str(e.get("model")) for e in evs if e.get("model")})
tool_events = sum(1 for e in evs if e["kind"].startswith("tool."))
usage = [e for e in evs if e["kind"] == "usage.observed"]
first_in = (usage[0]["payload"].get("input_tokens") if usage else None)
summary["observed"] = {"events": len(evs), "tool_events": tool_events, "models": models, "steps": len(usage),
                       "first_step_input_tokens": first_in,
                       "last_step_input_tokens": usage[-1]["payload"].get("input_tokens") if usage else None,
                       "lean_agent": bool(cfg["runtime"].get("local_lean_agent", False))}
step("observed model is the local one; tool calls recorded", models and all(QUAL_ID in m for m in models) and tool_events > 0,
     f"models={models} tool_events={tool_events}")
summary["failures"] = failures
summary["qualified"] = not failures and all(x["ok"] for x in summary["steps"] if not x["step"].startswith("cleanup"))
finish(0 if summary["qualified"] else 1)
