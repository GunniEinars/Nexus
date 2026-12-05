"""Does Kilo honour provider options.timeout? A loopback fake OpenAI-compatible server delays the response headers by
DELAY s; Kilo runs once with timeout < DELAY (expect an error near the timeout) and once with timeout > DELAY (expect
success). No real provider is contacted."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DELAY = 12
KILO = r"C:\Users\goe\.trae\extensions\kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe"
hits = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"object": "list", "data": [{"id": "fake-model", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        hits.append(time.time())
        time.sleep(DELAY)
        chunk = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "fake-model",
                 "choices": [{"index": 0, "delta": {"role": "assistant", "content": "PONG"}, "finish_reason": None}]}
        end = {**chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for c in (chunk, end):
                self.wfile.write(f"data: {json.dumps(c)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
work = Path(tempfile.mkdtemp())
for timeout_ms in (4000, 30000):
    cfg = {"enabled_providers": ["fakelocal"], "provider": {"fakelocal": {
        "npm": "@ai-sdk/openai-compatible", "name": "fake", "options": {"baseURL": f"http://127.0.0.1:{port}/v1", "timeout": timeout_ms},
        "models": {"fake-model": {"name": "fake-model", "tool_call": False, "limit": {"context": 8192, "output": 256}}}}}}
    p = work / f"cfg-{timeout_ms}.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    env = dict(os.environ, KILO_CONFIG=str(p))
    hits.clear()
    t0 = time.time()
    try:
        r = subprocess.run([KILO, "run", "--format", "json", "--dir", str(work), "-m", "fakelocal/fake-model", "say PONG"],
                           capture_output=True, text=True, timeout=120, env=env, creationflags=0x08000000)
        out = (r.stdout + r.stderr)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        out, rc = "TIMEOUT(120s)", None
    dt = round(time.time() - t0, 1)
    got = "PONG" in out
    err = next((l for l in out.splitlines() if "rror" in l or "imeout" in l), "")[:200]
    print(json.dumps({"timeout_ms": timeout_ms, "seconds": dt, "rc": rc, "requests": len(hits), "got_reply": got, "error_line": err}))
srv.shutdown()
