"""D160 (owner, 2026-12-10): the installed app never opens a WebView2 debugging port because of an environment
override; only the explicit owner/test flag NEXUS_ALLOW_WEBVIEW_DEBUG=1 allows it. The Rust rule is unit-tested by
cargo (run here so the mutation catalogue can prove it); every update's start check also launches the installed app
with a debugging port requested and fails if it opens (appinstall.smoke)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import appinstall

ROOT = Path(__file__).resolve().parents[1]
TAURI = ROOT / "apps" / "desktop" / "src-tauri"


@pytest.mark.needs_medium  # Rust is not qualified at Low (D153); the canonical gate runs it
@pytest.mark.real_home("cargo and its toolchain live in the owner's ~/.cargo")
@pytest.mark.skipif(not (TAURI / "Cargo.toml").is_file(), reason="no desktop sources in this checkout")
def test_the_app_drops_webview_debug_overrides_unless_the_owner_flag_is_set():
    env = dict(os.environ)
    extra = [str(p) for p in (Path.home() / ".cargo" / "bin", Path("C:/msys64/mingw64/bin")) if p.is_dir()]
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    cargo = shutil.which("cargo", path=env["PATH"])
    assert cargo, "cargo is required on the canonical gate's host (a skip here would hide the D160 check)"
    dist = TAURI.parent / "dist"  # the app embeds the built frontend; a fresh worktree has none (dist/ is ignored)
    if not dist.is_dir():
        dist.mkdir()
        (dist / "index.html").write_text("<!doctype html><title>test build</title>", encoding="utf-8")
    env.setdefault("CARGO_TARGET_DIR", str(Path(os.environ.get("TEMP", str(TAURI))) / "nexus-cargo-test-target"))
    r = subprocess.run([cargo, "test", "--quiet", "webview_debug_overrides"], cwd=str(TAURI), env=env,
                       capture_output=True, text=True, timeout=1800)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "1 passed" in r.stdout, r.stdout[-1000:]


@pytest.mark.needs_medium  # install() sets a Medium label
@pytest.mark.skipif(sys.platform != "win32", reason="Windows GUI")
def test_the_start_check_fails_an_app_that_opens_a_requested_debugging_port(tmp_path):
    from test_appinstall import _python_app
    root = tmp_path / "data"
    exe, comps = _python_app(tmp_path)
    appinstall.install(exe, root, "0123456789ab", "app", comps)
    script = tmp_path / "leaky.py"
    script.write_text(
        "import json, os, re, socket, sys, tkinter\n"
        "port = int(re.search(r'port=(\\d+)', os.environ['WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS']).group(1))\n"
        "srv = socket.socket(); srv.bind(('127.0.0.1', port)); srv.listen()\n"
        "root = tkinter.Tk(); root.title('leaky NEXUS')\n"
        "def beat():\n"
        "    d = os.path.join(os.environ['DCC_DATA_ROOT'], 'app', 'heartbeats'); os.makedirs(d, exist_ok=True)\n"
        "    json.dump({'pid': os.getpid(), 'api_ok': True, 'projects': 1}, open(os.path.join(d, f'{os.getpid()}.json'), 'w'))\n"
        "root.after(300, beat); root.mainloop()\n", encoding="utf-8")
    ok, detail = appinstall.smoke(root, timeout=60, argv=[sys.executable, str(script)])
    assert not ok and "debugging port" in detail
