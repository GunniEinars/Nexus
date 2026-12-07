"""Stub Codex CLI for dispatch tests (D96): no network, no model, no entitlement use.

`login status`: prints STUB_CODEX_LOGIN (default "Logged in using ChatGPT"), exit 0.
`exec ...`: records argv, environment names and the stdin prompt to STUB_CODEX_RECORD, prints `codex exec --json`
events (thread.started, turn.started, item.completed, turn.completed with usage), writes a file and commits in its
workspace (the --cd directory), and writes the done file at ADCC_DONE_FILE.
"""
import json
import os
import subprocess
import sys

args = sys.argv[1:]
if args[:2] == ["login", "status"]:
    print(os.environ.get("STUB_CODEX_LOGIN", "Logged in using ChatGPT"))
    sys.exit(0)

prompt = sys.stdin.read() if "-" in args else ""
rec = os.environ.get("STUB_CODEX_RECORD")
if rec:
    with open(rec, "w", encoding="utf-8") as f:
        json.dump({"argv": args, "env": sorted(os.environ), "prompt": prompt, "cwd": os.getcwd(),
                   "path0": os.environ.get("PATH", "").split(os.pathsep)[0]}, f)
cwd = args[args.index("--cd") + 1] if "--cd" in args else os.getcwd()
for ev in ({"type": "thread.started", "thread_id": "thread-stub-1"}, {"type": "turn.started"},
           {"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "done"}},
           {"type": "turn.completed", "usage": {"input_tokens": 12, "cached_input_tokens": 0, "output_tokens": 3}}):
    print(json.dumps(ev), flush=True)
with open(os.path.join(cwd, "codex-stub-output.txt"), "w", encoding="utf-8") as f:
    f.write("written by the codex stub\n")
subprocess.run(["git", "-C", cwd, "add", "codex-stub-output.txt"], check=True, capture_output=True)
subprocess.run(["git", "-C", cwd, "-c", "user.email=stub@x.invalid", "-c", "user.name=stub", "commit", "-q", "-m",
                "codex stub"], check=True, capture_output=True)
head = subprocess.run(["git", "-C", cwd, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
with open(os.environ["ADCC_DONE_FILE"], "w", encoding="utf-8") as f:
    json.dump({"status": "AWAITING_REVIEW", "head": head, "report": "none", "summary": "codex stub finished",
               "tests": [{"command": "stub tests", "passed": 1, "failed": 0, "exit_code": 0}]}, f)
sys.exit(0)
