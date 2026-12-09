"""D89: previews of task code run at Low integrity from a clone of the task's committed HEAD, never in the trusted
worktree; the preview serves on loopback (legitimate path), cannot write the trusted worktree, and terminate() ends it."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Low integrity")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import lowpreview  # noqa: E402
import previews  # noqa: E402

SERVER = r'''
import http.server, os, subprocess, sys
w = os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe")
low = "Low Mandatory Level" in subprocess.run([w, "/groups"], capture_output=True, text=True).stdout
try:
    open(os.environ["TRUSTED_PROBE"], "w").write("x"); wrote = True
except OSError:
    wrote = False
body = f"PREVIEW low={low} wrote_trusted={wrote} committed={os.path.exists('committed.txt')}".encode()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", int(os.environ["PORT"])), H).serve_forever()
'''


def git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)


@pytest.mark.needs_medium
def test_preview_runs_at_low_from_a_clone_and_terminates(tmp_path):
    wt = tmp_path / "worktree"
    wt.mkdir()
    git(wt, "init", "-q", "-b", "main")
    git(wt, "config", "user.email", "t@x.invalid")
    git(wt, "config", "user.name", "t")
    (wt / "serve.py").write_text(SERVER, encoding="utf-8")
    (wt / "committed.txt").write_text("c", encoding="utf-8")
    git(wt, "add", ".")
    git(wt, "commit", "-q", "-m", "app")
    (wt / "uncommitted.txt").write_text("u", encoding="utf-8")
    probe = wt / "pwned-by-preview.txt"
    launch = lowpreview.make_launcher(tmp_path / "data", previews_root=tmp_path / "previews", msys_dlls=[])
    port = previews._free_port(previews.DEFAULT_PORT_RANGE) if hasattr(previews, "_free_port") else 48123
    h = launch([sys.executable, "serve.py"], wt, {"PORT": str(port), "TRUSTED_PROBE": str(probe),
                                                    "DEEPSEEK_API_KEY": "must-not-pass"})
    try:
        body = None
        for _ in range(100):
            try:
                body = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1).read().decode()
                break
            except OSError:
                time.sleep(0.2)
        assert body and body.startswith("PREVIEW"), body
        assert "low=True" in body and "wrote_trusted=False" in body and "committed=True" in body
        assert not probe.exists()
        assert not (h.folder / "repo" / "uncommitted.txt").exists()          # only committed work is previewed
        assert h.poll() is None
    finally:
        h.terminate()
    time.sleep(0.5)
    assert h.poll() is not None
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
