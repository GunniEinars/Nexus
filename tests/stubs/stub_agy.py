"""Stub Antigravity CLI (`agy`) for dispatch tests (D92): no network, no model, no quota.

`usage`: prints a usage row in the verified 1.5.25 shape (`STUB_AGY_REMAINING`, default 100) and, on stderr, agy's own
auth record (`STUB_AGY_AUTH`, default `consumer`; `STUB_AGY_PROJECT`, default empty). Exit `STUB_AGY_USAGE_RC`.
Anything else is a headless run (`-p PROMPT ...`): it records its argv and environment names to `STUB_AGY_RECORD`,
prints documented stream-json events, writes a file and commits it in its workspace (the cwd), and writes the done
file at ADCC_DONE_FILE (which the runner points inside the workspace).
"""
import json
import os
import subprocess
import sys

args = sys.argv[1:]
log_file = None
if args[:1] == ["--log-file"]:  # agy writes its auth record to the log file, not stderr (verified 1.5.25)
    log_file, args = args[1], args[2:]
if args[:1] == ["usage"]:
    print(f"Gemini Models\tWeekly Limit Remaining\t{os.environ.get('STUB_AGY_REMAINING', '100')}%\t2026-12-13T17:37:53Z")
    print(f"I1206 server_oauth.go:221] applyAuthResult: email=stub@example.invalid, "
          f"authMethod={os.environ.get('STUB_AGY_AUTH', 'consumer')}, quotaProject={os.environ.get('STUB_AGY_PROJECT', '')}",
          file=open(log_file, "w", encoding="utf-8") if log_file else sys.stderr)
    sys.exit(int(os.environ.get("STUB_AGY_USAGE_RC", "0")))

rec = os.environ.get("STUB_AGY_RECORD")
if rec:
    with open(rec, "w", encoding="utf-8") as f:
        json.dump({"argv": args, "env": sorted(os.environ), "cwd": os.getcwd()}, f)
events = [
    {"type": "init", "conversation_id": "conv-stub-1", "cwd": os.getcwd(), "model": "gemini-4-hydrogen-medium",
     "permission_mode": "auto"},
    {"type": "step_update", "step_index": 0, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "Working."},
    {"type": "result", "status": "SUCCESS", "conversation_id": "conv-stub-1",
     "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}},
]
for e in events:
    print(json.dumps(e), flush=True)
with open("agy-stub-output.txt", "w", encoding="utf-8") as f:
    f.write("written by the agy stub\n")
subprocess.run(["git", "add", "agy-stub-output.txt"], check=True, capture_output=True)
subprocess.run(["git", "-c", "user.email=stub@x.invalid", "-c", "user.name=stub", "commit", "-q", "-m", "agy stub"],
               check=True, capture_output=True)
head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
with open(os.environ["ADCC_DONE_FILE"], "w", encoding="utf-8") as f:
    json.dump({"status": "AWAITING_REVIEW", "head": head, "report": "none", "summary": "agy stub finished",
               "tests": [{"command": "stub tests", "passed": 1, "failed": 0, "exit_code": 0}]}, f)
sys.exit(0)
