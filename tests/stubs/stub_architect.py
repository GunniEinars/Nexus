"""Stub architect CLI used instead of `claude -p` in tests (no model, no paid session).

Prints the JSON result shape the runner reads (`session_id`) and exits 0. With env ADCC_STUB_ARCH_SLEEP it
sleeps first, so a test can observe the lease while the "architect" runs.
"""
import json
import os
import sys
import time

time.sleep(float(os.environ.get("ADCC_STUB_ARCH_SLEEP", "0")))
print(json.dumps({"type": "result", "session_id": "stub-architect-session", "argv_len": len(sys.argv)}))
sys.exit(0)
