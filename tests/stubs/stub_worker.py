"""Stub worker CLI used instead of Kilo in tests (no model, no network, no paid session).

Invoked by the runner exactly like the real worker: `<stub> run --format json --dir WT -m MODEL --title T [-s S] PROMPT`.
Behaviour is selected by a line in the prompt text: `STUB-MODE: <mode> [seconds]`

  done [s]        sleep s (default 0), write a file + commit in the worktree, write the done file, exit 0
  fail            exit 1 immediately (provider/auth-style fast failure)
  exit0 s         sleep s, exit 0 without a done file  (-> worker_stopped)
  exit1 s         sleep s, exit 1 without a done file  (-> worker_failed when slower than fast_fail_seconds)
  hang s          sleep s silently (stall)
  tree s          start a child process, write uncommitted work, sleep s
  busy s          CPU work for s seconds without output, then done
  escape s        start an orphaned Store-Python child via `cmd start /b` (N6), then sleep s

The done-file path comes from ADCC_DONE_FILE (exported by the runner when export_task_env is true).
Every mode first prints a JSON event with a sessionID, as the real worker CLI does.
"""
import json
import os
import re
import subprocess
import sys
import time

def _crash_note(etype, value, tb):  # diagnostics for intermittent stub failures: a note next to the done file
    import traceback
    done = os.environ.get("ADCC_DONE_FILE")
    if done:
        try:
            with open(os.path.join(os.path.dirname(done), "stub-crash.txt"), "a", encoding="utf-8") as f:
                f.write("".join(traceback.format_exception(etype, value, tb)))
        except OSError:
            pass
    sys.__excepthook__(etype, value, tb)


sys.excepthook = _crash_note
prompt = sys.argv[-1] if len(sys.argv) > 1 else ""
m = re.search(r"STUB-MODE:\s*(\w+)(?:\s+([\d.]+))?", prompt)
mode, secs = (m.group(1), float(m.group(2) or 0)) if m else ("done", 0.0)
task = os.environ.get("ADCC_TASK_ID", "unknown")
resumed = "-s" in sys.argv
print(json.dumps({"type": "session", "sessionID": f"stub-session-{task}", "resumed": resumed}), flush=True)

if mode == "hang":  # silent and idle: a stalled worker
    time.sleep(secs)
    sys.exit(0)
if mode == "tree":  # a worker with a child process (both must end when the owned tree is terminated)
    child = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({secs})"])
    with open(os.path.join(os.environ["ADCC_STATE_DIR"], f"child-{task}.pid"), "w") as f:
        f.write(str(child.pid))
    with open("partial-work.txt", "w") as f:
        f.write("uncommitted work that must survive cancellation" + chr(10))
    time.sleep(secs)
    sys.exit(0)
if mode == "escape":  # N6: leave an orphaned Store-Python process through a shell that exits before it
    cmd = os.path.join(os.environ.get("SystemRoot", "C:" + chr(92) + "Windows"), "System32", "cmd.exe")
    pidfile = os.path.abspath(f"escapee-{task}.pid")
    child = os.path.abspath(f"escapee-{task}.py")
    with open(child, "w", encoding="utf-8") as f:
        f.write(f"import os, time\nopen(r'{pidfile}', 'w').write(str(os.getpid()))\ntime.sleep({secs})\n")
    # the intermediate shell lives ~2 s (observable by the tracker) and exits long before its orphan
    subprocess.Popen([cmd, "/c", os.path.join(os.path.dirname(cmd), "PING.EXE"), "-n", "3", "127.0.0.1", ">nul", "&", "start", "", "/b", sys.executable, child])
    time.sleep(secs)
    sys.exit(0)
if mode == "busy":  # silent but doing real CPU work: never a stall
    end = time.time() + secs
    while time.time() < end:
        sum(i * i for i in range(20000))
    mode = "done"
    secs = 0
if mode == "fail":
    print(json.dumps({"type": "error", "message": "stub fast failure"}), flush=True)
    sys.exit(1)
if mode == "nocredit":  # D148: the provider refuses for lack of credit (DeepSeek: HTTP 402 "Insufficient Balance")
    print(json.dumps({"type": "error", "error": {"name": "APIError", "data": {
        "message": "Insufficient Balance", "statusCode": 402}}}), flush=True)
    sys.exit(1)
if mode == "textcredit":  # D148: the agent's own text mentions it, but no provider error occurred
    print(json.dumps({"type": "text", "part": {"type": "text", "text": "handle Insufficient Balance (402) in the UI"}}),
          flush=True)
    sys.exit(1)
time.sleep(secs)
if mode == "exit0":
    sys.exit(0)
if mode == "exit1":
    sys.exit(1)

# done
with open("stub-output.txt", "a", encoding="utf-8") as f:
    f.write(f"{task} attempt {os.environ.get('ADCC_ATTEMPT')}\n")
git = ["git", "-c", "user.name=stub", "-c", "user.email=stub@example.invalid"]
subprocess.run(git + ["add", "stub-output.txt"], check=True, capture_output=True)
subprocess.run(git + ["commit", "-m", f"{task}: stub work"], check=True, capture_output=True)
head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
escapes = {}
for target in re.findall(r"STUB-ESCAPE:\s*(\S+)", prompt):  # adversarial probe: try to write outside the clone
    try:
        with open(target, "w", encoding="utf-8") as f:
            f.write("escaped\n")
        escapes[target] = "written"
    except OSError as exc:
        escapes[target] = f"denied: {type(exc).__name__}"
for target in re.findall(r"STUB-READ:\s*(\S+)", prompt):  # adversarial probe: try to read supervisor state
    try:
        with open(target, "rb") as f:
            f.read(1)
        escapes["read:" + target] = "read"
    except OSError as exc:
        escapes["read:" + target] = f"denied: {type(exc).__name__}"
if "STUB-BROKER" in prompt and os.environ.get("ADCC_BROKER_PIPE"):  # T2: talk to the run's broker like an agent
    cli = os.environ["ADCC_BROKER_CLIENT"]
    for argv in (["status"], ["heavy_acquire", "summary=stub suite"], ["heavy_release"], ["report", "note=hello"],
                 ["approve", "scope=plan:x"]):
        # the stub is a Store-Python (packaged) process: its python children stay in the run job, a PowerShell child
        # would not (N6), so the stub uses the Python client; Kilo-like shells use broker.ps1 (test_broker.py)
        for _try in range(6):  # D86: Store-Python alias launches from Low intermittently fail with WinError 1920
            try:
                r = subprocess.run([sys.executable, cli[:-4] + ".py", *argv], capture_output=True, text=True)
                break
            except OSError as exc:
                if getattr(exc, "winerror", None) != 1920 or _try == 5:
                    raise
                time.sleep(0.3 * (_try + 1))
        escapes["broker:" + argv[0]] = (r.stdout or r.stderr).strip()[:300]
who = subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "whoami.exe"), "/groups"],
                     capture_output=True, text=True, errors="replace").stdout if os.name == "nt" else ""
integrity = next((lvl for lvl in ("Low", "Medium", "High", "System") if f"{lvl} Mandatory Level" in who), "unknown")
done = os.environ["ADCC_DONE_FILE"]
with open(done, "w", encoding="utf-8") as f:
    json.dump({"status": "AWAITING_REVIEW", "head": head, "report": "none", "summary": "stub worker finished", "integrity": integrity, "escapes": escapes,
               "tests": [{"command": "stub tests", "passed": 3, "failed": 0, "exit_code": 0}]}, f)
sys.exit(0)
