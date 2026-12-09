"""Stub architect CLI used instead of `claude -p` in tests (no model, no paid session).

Prints stream-json-shaped lines the runner reads (`session_id` in an init and a result event) and exits 0. The
prompt arrives on stdin (never on the command line). With `--input-format stream-json` the stub speaks the
streaming protocol: the prompt is a JSON user message, an `interrupt` control request ends the turn with
`error_during_execution` / `aborted_tools`, and the stub exits only after stdin is closed (like the real CLI).
With env ADCC_STUB_ARCH_SLEEP it "works" that long first, so a test can observe the lease or cancel it.
"""
import json
import os
import queue
import sys
import threading
import time

key_source = os.environ.get("ADCC_STUB_ARCH_KEYSOURCE", "none")
sleep_s = float(os.environ.get("ADCC_STUB_ARCH_SLEEP", "0"))
streaming = "--input-format" in sys.argv


def out(obj):
    print(json.dumps(obj), flush=True)


limit_once = os.environ.get("ADCC_STUB_ARCH_LIMIT_ONCE")  # D159: report a Claude usage limit on the first run only
if not streaming and limit_once and not os.path.exists(limit_once):
    prompt = sys.stdin.read()
    open(limit_once, "w").write("limited")
    out({"type": "system", "subtype": "init", "session_id": "stub-architect-session", "apiKeySource": key_source})
    out({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "rateLimitType": "five_hour",
                                                         "resetsAt": int(time.time()) + 3}})
    out({"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your limit",
         "session_id": "stub-architect-session"})
    sys.exit(0)

if not streaming:
    prompt = sys.stdin.read()
    out({"type": "system", "subtype": "init", "session_id": "stub-architect-session", "apiKeySource": key_source})
    time.sleep(sleep_s)
    out({"type": "result", "session_id": "stub-architect-session", "argv": sys.argv[1:], "stdin_chars": len(prompt),
         "claudecode_env": "CLAUDECODE" in os.environ})
    sys.exit(0)

lines: "queue.Queue[str | None]" = queue.Queue()
threading.Thread(target=lambda: ([lines.put(l) for l in sys.stdin], lines.put(None)), daemon=True).start()
first = json.loads(lines.get())
prompt = first["message"]["content"]
out({"type": "system", "subtype": "init", "session_id": "stub-architect-session", "apiKeySource": key_source})
out({"type": "assistant", "session_id": "stub-architect-session",
     "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "long"}}]}})
end, interrupted = time.time() + sleep_s, None
while time.time() < end and interrupted is None:
    try:
        ln = lines.get(timeout=0.1)
    except queue.Empty:
        continue
    if ln is None:
        break
    msg = json.loads(ln)
    if msg.get("type") == "control_request" and msg["request"].get("subtype") == "interrupt":
        interrupted = msg["request_id"]
if interrupted:
    out({"type": "control_response", "response": {"subtype": "success", "request_id": interrupted,
                                                   "response": {"still_queued": []}}})
    out({"type": "result", "subtype": "error_during_execution", "is_error": True, "terminal_reason": "aborted_tools",
         "session_id": "stub-architect-session", "argv": sys.argv[1:], "stdin_chars": len(prompt)})
else:
    out({"type": "result", "subtype": "success", "session_id": "stub-architect-session", "argv": sys.argv[1:],
         "stdin_chars": len(prompt), "claudecode_env": "CLAUDECODE" in os.environ})
while lines.get() is not None:  # the real CLI exits only when its input ends
    pass
sys.exit(1 if interrupted else 0)
