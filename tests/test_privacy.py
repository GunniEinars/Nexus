"""(j) Privacy guard: a configured protected path is refused, a normal path is allowed (temporary config)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "privacy" / "content_free.py"


@pytest.fixture
def guard_env(tmp_path, monkeypatch):
    protected = tmp_path / "secret-root"
    protected.mkdir()
    normal = tmp_path / "normal"
    normal.mkdir()
    cfg = {"roots": [str(protected)], "markers": ["zz-private-marker"],
           "protected_path_patterns": [r"(?:^|[/\\\s\"'])qual-secret[^/\\\s\"']*"],
           "app_command_patterns": [r"\bsynthapp\.exe\b"]}
    cfg_file = tmp_path / "roots.json"
    cfg_file.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setenv("ADCC_PRIVACY_CONFIG", str(cfg_file))
    import content_free
    return content_free, protected, normal, cfg_file


def test_protected_root_refused_normal_allowed(guard_env):
    cf, protected, normal, _ = guard_env
    ok, why = cf.guard("Read", {"file_path": str(protected / "a.txt")})
    assert not ok and "CONTENT-FREE GUARD" in why
    assert cf.guard("Read", {"file_path": str(normal / "a.txt")})[0]
    assert not cf.guard("Bash", {"command": f'cat "{protected.as_posix()}/a.txt"'})[0]
    assert cf.guard("Bash", {"command": f'cat "{normal.as_posix()}/a.txt"'})[0]
    assert not cf.guard("Glob", {"pattern": "**/*", "path": str(protected)})[0]


def test_marker_pattern_and_app_rules(guard_env, tmp_path):
    cf, protected, normal, _ = guard_env
    assert not cf.guard("Bash", {"command": "ls /x/zz-private-marker/y"})[0]
    assert not cf.guard("Bash", {"command": "ls /x/qual-secret-1/y"})[0]
    # a protected path assembled from quoted pieces
    p = protected.as_posix()
    half = len(p) // 2
    assert not cf.guard("PowerShell", {"command": f"$r = '{p[:half]}' + '{p[half:]}'; Get-Content $r"})[0]
    # .content-protected marker anywhere above
    import privacy_rules
    marked = tmp_path / "marked"
    privacy_rules.mark_protected(marked)
    assert not cf.guard("Read", {"file_path": str(marked / "deep" / "f.txt")})[0]
    # an app command against a protected location gets the application guidance
    ok, why = cf.guard("Bash", {"command": f'synthapp.exe --data "{p}"'})
    assert not ok and "application" in why.lower()


def test_wrapped_invocation_allowed_with_no_shell_operators(guard_env):
    cf, protected, _, _ = guard_env
    p = protected.as_posix()
    assert cf.guard("Bash", {"command": f'python privacy/content_free.py run -- python probe.py "{p}"'}) == (True, "wrapped")
    assert not cf.guard("Bash", {"command": f'python privacy/content_free.py run -- python probe.py "{p}" | head'})[0]


def test_user_folder_enumeration_refused(guard_env):
    cf, *_ = guard_env
    docs = Path.home() / "Documents"
    assert not cf.guard("Bash", {"command": f'Get-ChildItem "{docs}" -Recurse'})[0]
    assert not cf.guard("Glob", {"pattern": "**/*", "path": str(docs)})[0]


def test_recursive_content_search_of_broad_roots_refused_project_search_allowed(guard_env):
    """D114 (2026-12-07 incident): rg / grep -r / findstr /s / Select-String -Recurse walk a tree like a listing."""
    cf, _, normal, _ = guard_env
    home = Path.home()
    for cmd in (f'rg "CONTENT-FREE GUARD unavailable" "{home}"', f'grep -rn x "{home}"', "findstr /s x C:\\*",
                f'Select-String -Path "{home}\\*" -Pattern x -Recurse', "rg -n x C:/Users", "rg x ~"):
        assert not cf.guard("Bash", {"command": cmd})[0], cmd
    for cmd in ("rg -n TODO src", f'rg -n TODO "{normal}"', "grep -rn x .", "git grep x"):
        assert cf.guard("Bash", {"command": cmd}, cwd=str(normal))[0], cmd


def test_hook_claude_exit_codes(guard_env):
    cf, protected, normal, cfg_file = guard_env
    env = {"ADCC_PRIVACY_CONFIG": str(cfg_file), "PYTHONIOENCODING": "utf-8"}
    import os
    env = dict(os.environ, **env)

    def hook(tool, args):
        data = json.dumps({"tool_name": tool, "tool_input": args, "cwd": str(normal)})
        return subprocess.run([sys.executable, str(GUARD), "hook-claude"], input=data, capture_output=True,
                              text=True, env=env, timeout=60)

    r = hook("Read", {"file_path": str(protected / "a.txt")})
    assert r.returncode == 2 and "CONTENT-FREE GUARD" in r.stderr
    assert hook("Read", {"file_path": str(normal / "a.txt")}).returncode == 0
    r = subprocess.run([sys.executable, str(GUARD), "check-json"], capture_output=True, text=True, env=env,
                       input=json.dumps({"tool": "bash", "args": {"command": f"cat {protected.as_posix()}/x"}}))
    assert json.loads(r.stdout)["allow"] is False


def test_selftest_passes(guard_env):
    _, _, _, cfg_file = guard_env
    import os
    r = subprocess.run([sys.executable, str(GUARD), "selftest"], capture_output=True, text=True,
                       env=dict(os.environ, ADCC_PRIVACY_CONFIG=str(cfg_file)), timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert ", 0 failed" in r.stdout


def test_sanitizer_masks_free_text(guard_env):
    cf, *_ = guard_env
    out, stats = cf.sanitize("findings 12 Zorblax C:/some/where/file.txt deadbeefcafe")
    assert "12" in out and "deadbeefcafe" in out and "Zorblax" not in out and "where" not in out
    assert stats["masked"] >= 1


def test_example_config_has_only_placeholders():
    data = json.loads((ROOT / "privacy" / "protected_roots.example.json").read_text(encoding="utf-8"))
    for r in data["roots"]:
        assert r.startswith("<") or "kilo" in r  # generic agent-store entries only


def test_corpus_placeholder_refused(tmp_path, monkeypatch):
    import privacy_rules
    reg = tmp_path / "authorized_corpora.json"
    reg.write_text(json.dumps({"c": {"root": "<placeholder>", "sha256sums": True}}), encoding="utf-8")
    monkeypatch.setattr(privacy_rules, "CORPORA_FILE", reg)
    with pytest.raises(privacy_rules.CorpusAuthorizationError, match="placeholder"):
        privacy_rules.authorized_corpus("c")
    with pytest.raises(privacy_rules.CorpusAuthorizationError, match="not registered"):
        privacy_rules.authorized_corpus("missing")


def test_corpus_sha256sums_verified(tmp_path, monkeypatch):
    import hashlib
    import privacy_rules
    root = tmp_path / "corpus"
    root.mkdir()
    (root / "a.bin").write_bytes(b"synthetic")
    digest = hashlib.sha256(b"synthetic").hexdigest().upper()
    (root / "SHA256SUMS").write_text(f"{digest}  a.bin\n", encoding="utf-8")
    reg = tmp_path / "authorized_corpora.json"
    reg.write_text(json.dumps({"c": {"root": str(root), "sha256sums": True}}), encoding="utf-8")
    monkeypatch.setattr(privacy_rules, "CORPORA_FILE", reg)
    assert privacy_rules.authorized_corpus("c") == root
    (root / "a.bin").write_bytes(b"tampered")
    with pytest.raises(privacy_rules.CorpusAuthorizationError, match="mismatch"):
        privacy_rules.authorized_corpus("c")
