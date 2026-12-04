"""Stub architect CLI used instead of `claude -p` in tests (no model, no paid session).

Prints stream-json-shaped lines the runner reads (`session_id` in an init and a result event) and exits 0. The
prompt arrives on stdin (never on the command line); the result reports its length and the argv for the tests.
With env ADCC_STUB_ARCH_SLEEP it sleeps first, so a test can observe the lease while the "architect" runs.
"""
import json
import os
import sys
import time

prompt = sys.stdin.read()
print(json.dumps({"type": "system", "subtype": "init", "session_id": "stub-architect-session",
                  "apiKeySource": os.environ.get("ADCC_STUB_ARCH_KEYSOURCE", "none")}), flush=True)
time.sleep(float(os.environ.get("ADCC_STUB_ARCH_SLEEP", "0")))
print(json.dumps({"type": "result", "session_id": "stub-architect-session", "argv": sys.argv[1:],
                  "stdin_chars": len(prompt), "claudecode_env": "CLAUDECODE" in os.environ}))
sys.exit(0)
