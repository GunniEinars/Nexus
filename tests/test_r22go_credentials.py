"""R22GO (owner conditions on R22A, D123): a service key saved from the app reaches only the encrypted store.

* The local API and the remote gateway have no credential route, read or write; their legitimate routes still work.
* After a save, no file under the data folder holds the key (only the DPAPI ciphertext, which is not the key), and the
  metadata file holds no property of the key (no length).
* A failed save (refused, or failing inside the store) never prints the key.
* The desktop app reaches the store only through Tauri commands granted to the local main window: no other window,
  no remote content, every command declared in build.rs; the launcher gets the key on stdin (never argv), without a
  console window, and the native side has no logging that could print it.
Synthetic secrets only; nothing here calls a provider."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import commands
import pytest
from test_api import get, post, served  # noqa: F401 - fixture
from test_gateway import pair, remote  # noqa: F401 - fixture

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "command_center"
TAURI = ROOT / "apps" / "desktop" / "src-tauri"


def _runtime_snapshot_without_desktop() -> bool:
    """True only inside a runtime snapshot (`dcc runtime snapshot` writes MANIFEST.json with the commit and the file
    list) that carries no desktop sources. The repository has no MANIFEST.json, so there a moved or deleted Tauri file
    fails instead of skipping (owner mandate PRINCIPLE, note 1)."""
    m = ROOT / "MANIFEST.json"
    if not m.is_file():
        return False
    try:
        man = json.loads(m.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    files = man.get("files") or {}
    names = files if isinstance(files, list) else list(files)
    return bool(man.get("commit")) and not any(str(n).replace("\\", "/").startswith("apps/desktop/") for n in names)


IN_SNAPSHOT = _runtime_snapshot_without_desktop()
NEEDS_TAURI = pytest.mark.skipif(IN_SNAPSHOT, reason="runtime snapshot without desktop sources; the repository gate "
                                                    "runs this check")
SECRET = "sk-synthetic-r22go-not-a-real-key-9876543210"

CREDENTIAL_PATHS = ["credentials", "credential", "keys", "secrets", "settings/keys", "settings/credentials",
                    "credentials/deepseek", "services/keys", "providers/keys"]


def dcc(root, *args, stdin=None):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(root)
    return subprocess.run([sys.executable, str(SRC / "dcc.py"), *args], input=stdin, capture_output=True, text=True,
                          env=env, timeout=120)


def leaks(text_or_bytes) -> bool:
    b = text_or_bytes if isinstance(text_or_bytes, bytes) else text_or_bytes.encode("utf-8", "replace")
    return any(form in b for form in (SECRET.encode("utf-8"), SECRET.encode("utf-16-le"), SECRET[-16:].encode()))


# 1. API ----------------------------------------------------------------------------------------------------------

def test_the_api_has_no_credential_route_and_its_legitimate_routes_still_answer(served):  # noqa: F811
    srv, _, _ = served
    for p in CREDENTIAL_PATHS:
        code, body, _ = get(srv, f"/v1/{p}")
        assert code == 404, (p, code, body)
        code, body, _ = get(srv, f"/v1/projects/proj/{p}")
        assert code == 404, (p, code, body)
        code, _ = post(srv, f"/v1/{p}", {"name": "deepseek", "secret": SECRET})
        assert code == 405, p                                             # only the fixed writable routes
    code, body = post(srv, "/v1/projects/proj/commands",
                         {"command_id": "c-cred-0001", "kind": "set_credential", "args": {"name": "deepseek",
                                                                                         "secret": SECRET}})
    assert code == 400 and not leaks(json.dumps(body))                    # no command kind carries a key
    assert not any("cred" in k or "secret" in k or "key" in k for k in commands.KINDS)
    assert "credstore" not in (SRC / "api.py").read_text(encoding="utf-8")
    code, body, _ = get(srv, "/v1/providers")                             # legitimate path (D26)
    assert code == 200 and not leaks(json.dumps(body))
    assert get(srv, "/v1/autonomy")[0] == 200 and get(srv, "/v1/projects")[0] == 200


# 2. Gateway ------------------------------------------------------------------------------------------------------

def test_the_gateway_has_no_credential_route_and_a_paired_device_still_works(remote):  # noqa: F811
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    assert dev.call("GET", "/r/v1/projects")[0] == 200                    # legitimate path (D26)
    for path in CREDENTIAL_PATHS:
        assert dev.call("GET", f"/r/v1/{path}")[0] == 404, path
        assert dev.call("GET", f"/r/v1/projects/alpha/{path}")[0] == 404, path
        code, body, *_ = dev.call("POST", f"/r/v1/{path}", {"name": "deepseek", "secret": SECRET, "confirmed": True})
        assert code in (404, 405), (path, code)
        assert not leaks(json.dumps(body))
    code, body, *_ = dev.call("POST", "/r/v1/projects/alpha/commands",
                              {"command_id": f"{dev.id}-cred-001", "kind": "set_credential", "confirmed": True,
                               "args": {"name": "deepseek", "secret": SECRET}})
    assert code == 400 and not leaks(json.dumps(body))
    assert "credstore" not in (SRC / "gateway.py").read_text(encoding="utf-8")


# 3. Data folder after a save -------------------------------------------------------------------------------------

@pytest.mark.needs_medium
def test_after_a_save_no_file_under_the_data_folder_holds_the_key(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    r = dcc(root, "credentials", "set", "deepseek", "--stdin", stdin=SECRET + "\n")
    assert r.returncode == 0, r.stderr                                    # legitimate path: stored
    assert json.loads(r.stdout)["stored"] is True and not leaks(r.stdout + r.stderr)
    files = [p for p in root.rglob("*") if p.is_file()]
    assert root / "credentials" / "deepseek.bin" in files
    for f in files:
        assert not leaks(f.read_bytes()), f                               # ciphertext and metadata alike
    meta = json.loads((root / "credentials" / "deepseek.json").read_text(encoding="utf-8"))
    assert set(meta) == {"name", "set_utc"}                               # no length or other property of the key
    assert str(len(SECRET)) not in json.dumps(meta).replace(meta["set_utc"], "")
    import credstore                                                       # the store still returns the key itself
    assert credstore.get_secret(root, "deepseek") == SECRET


# 4. A failed save ------------------------------------------------------------------------------------------------

@pytest.mark.needs_medium
def test_a_failed_save_never_prints_the_key(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    r = dcc(root, "credentials", "set", "deepseek", "--stdin", stdin=SECRET * 100 + "\n")   # refused: too long
    assert r.returncode == 2 and "refused" in r.stdout and not leaks(r.stdout + r.stderr)
    (root / "credentials").write_text("not a folder", encoding="utf-8")   # the store itself fails
    r = dcc(root, "credentials", "set", "deepseek", "--stdin", stdin=SECRET + "\n")
    assert r.returncode != 0 and not leaks(r.stdout + r.stderr)
    (root / "credentials").unlink()                                       # legitimate path afterwards
    r = dcc(root, "credentials", "set", "deepseek", "--stdin", stdin=SECRET + "\n")
    assert r.returncode == 0 and not leaks(r.stdout + r.stderr)


# 5. Tauri: capabilities, launcher argv, native logs --------------------------------------------------------------

def test_the_tauri_checks_skip_only_in_a_runtime_snapshot(tmp_path, monkeypatch):
    """The skip is decided by the snapshot manifest, never by a missing file: in the repository both files exist."""
    global ROOT
    if not IN_SNAPSHOT:
        assert (TAURI / "tauri.conf.json").is_file() and (TAURI / "src" / "main.rs").is_file()
    real = ROOT
    try:
        ROOT = tmp_path                                                    # no manifest: a repository, never skip
        assert _runtime_snapshot_without_desktop() is False
        (tmp_path / "MANIFEST.json").write_text(json.dumps({"commit": "abc", "files": {"src/x.py": "h"}}),
                                                encoding="utf-8")
        assert _runtime_snapshot_without_desktop() is True                 # a snapshot without desktop sources
        (tmp_path / "MANIFEST.json").write_text(json.dumps({"commit": "abc", "files": {
            "apps/desktop/src-tauri/tauri.conf.json": "h"}}), encoding="utf-8")
        assert _runtime_snapshot_without_desktop() is False                # a snapshot that has them runs the checks
    finally:
        ROOT = real


def _handlers() -> list[str]:
    main = (TAURI / "src" / "main.rs").read_text(encoding="utf-8")
    m = re.search(r"generate_handler!\[([^\]]*)\]", main)
    return [h.strip() for h in m.group(1).split(",") if h.strip()]


@NEEDS_TAURI
def test_credential_commands_are_granted_only_to_the_local_main_window():
    conf = json.loads((TAURI / "tauri.conf.json").read_text(encoding="utf-8"))
    assert [w["label"] for w in conf["app"]["windows"]] == ["main"]
    assert not any("url" in w and str(w["url"]).startswith("http") for w in conf["app"]["windows"])
    caps = sorted(p.name for p in (TAURI / "capabilities").iterdir())
    assert caps == ["default.json"]                                       # no other capability can grant them
    cap = json.loads((TAURI / "capabilities" / "default.json").read_text(encoding="utf-8"))
    assert cap["windows"] == ["main"] and "remote" not in cap and "webviews" not in cap
    perms = [p if isinstance(p, str) else p.get("identifier") for p in cap["permissions"]]
    assert all(p == "core:default" or p.startswith("allow-") for p in perms)  # no shell, fs, http or opener (D23)
    handlers = _handlers()
    for cmd in ("credential_services", "credential_set", "credential_remove"):
        assert cmd in handlers and "allow-" + cmd.replace("_", "-") in perms
    build = (TAURI / "build.rs").read_text(encoding="utf-8")
    declared = re.findall(r'"([a-z_]+)"', re.search(r"COMMANDS: &\[&str\] = &\[([^\]]*)\]", build).group(1))
    assert sorted(declared) == sorted(handlers)                           # undeclared commands would be ungated
    assert sorted("allow-" + h.replace("_", "-") for h in handlers) == sorted(p for p in perms if p != "core:default")


@NEEDS_TAURI
def test_the_launcher_gets_the_key_on_stdin_without_a_window_and_nothing_native_logs_it():
    main = (TAURI / "src" / "main.rs").read_text(encoding="utf-8")
    body = main[main.index("fn credential_set("):]
    body = body[:body.index("\n}\n")]
    assert '.args(["credentials", "set", &name, "--stdin"])' in body     # argv: name and the flag only
    assert body.count(".arg(") == 1 and ".arg(&launcher)" in body
    assert "Stdio::piped()" in body and "stdin.write_all(key.as_bytes())" in body
    assert ".creation_flags(CREATE_NO_WINDOW)" in body
    assert not re.search(r"format!\([^;]*\b(key|secret)\b", body)            # no message is built from the key
    for rs in (TAURI / "src").glob("*.rs"):
        src = rs.read_text(encoding="utf-8")
        code = src[:src.index("#[cfg(test)]")] if "#[cfg(test)]" in src else src
        for macro in ("println!", "eprintln!", "print!", "eprint!", "dbg!", "log::", "tracing::"):
            assert macro not in code, (rs.name, macro)
    assert "env(" not in body                                             # never through the environment either
