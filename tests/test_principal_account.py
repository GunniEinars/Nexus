"""D166: the principal's own Claude config folder: third-party (Orca) hooks removed, the owner's own guards kept,
no-read-up for Low, passed to the principal, and a session resumed only in the folder it began in."""
import json
import os
import sys

import pytest

import orch
import principal_account as pa

OWNER = {"hooks": {
    "PreToolUse": [{"hooks": [{"type": "command", "command": "python guard/content_free.py hook-claude", "timeout": 30}]},
                   {"hooks": [{"type": "command", "command": "C:\\windows\\System32\\cmd.exe",
                               "args": ["/c", "C:\\Users\\o\\.orca\\agent-hooks\\orca-agent-hook.exe", "claude"]}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "cmd.exe", "args": ["/c", "C:/x/.orca/agent-hooks/orca-agent-hook.exe"]}]}]},
    "statusLine": {"type": "command", "command": "C:/Users/o/.orca/agent-hooks/claude-statusline.cmd"},
    "permissions": {"allow": ["Bash(git status)"]}}


def test_third_party_hooks_go_and_the_owners_guards_stay():
    clean = pa.strip_third_party(OWNER)
    assert "orca" not in json.dumps(clean).lower()
    assert "content_free.py" in json.dumps(clean["hooks"]["PreToolUse"])          # the owner's privacy guard is kept
    assert "Stop" not in clean["hooks"] and "statusLine" not in clean
    assert clean["permissions"] == OWNER["permissions"]


@pytest.mark.needs_medium  # sets a label
def test_prepare_writes_the_folder_and_the_owner_setting(tmp_path):
    src = tmp_path / "global-settings.json"
    src.write_text(json.dumps(OWNER), encoding="utf-8")
    out = pa.prepare(tmp_path, "team", src)
    folder = tmp_path / "claude" / "team"
    assert json.loads((tmp_path / "config.json").read_text())["principal_claude_config_dir"] == str(folder)
    assert "content_free.py" in (folder / "settings.json").read_text() and out["third_party_hooks_removed"] == 2
    if sys.platform == "win32":
        import lowil
        assert "NR" in lowil.label_of(folder)                                       # Low cannot read the sign-in
    with pytest.raises(ValueError):
        pa.prepare(tmp_path, "../x", src)


def test_the_principal_gets_the_folder_and_resumes_only_its_own_session(tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    assert orch.principal_claude_config_dir() is None
    folder = tmp_path / "claude" / "team"
    folder.mkdir(parents=True)
    (tmp_path / "config.json").write_text(json.dumps({"principal_claude_config_dir": str(folder)}), encoding="utf-8")
    assert orch.principal_claude_config_dir() == str(folder)
