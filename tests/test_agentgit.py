"""D79 agent Git copy: verified, byte-identical, protected (Low read/execute but no write), tamper detected, owner
copy untouched. Uses a small fake installation (the real 411 MB provisioning is recorded in EVIDENCE)."""
import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="integrity labels")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import agentgit  # noqa: E402
import lowil  # noqa: E402


@pytest.fixture
def fake_git(tmp_path, monkeypatch):
    src = tmp_path / "owner-git"
    for rel in agentgit.KEY_FILES + ("LICENSE.txt", "usr/share/licenses/x/COPYING", "etc/profile"):
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(rel.encode() * 10)
    monkeypatch.setattr(agentgit, "version_of", lambda root: "2.99.0.windows.1")
    monkeypatch.setattr(agentgit, "check_source", lambda root: {"signer": "CN=Test", "signatures": {}})
    return src, tmp_path / "tools"


def low_write(tmp_path, target):
    work = tmp_path / "lw"
    work.mkdir(exist_ok=True)
    lowil.set_label(work, "LW", no_write_up=True)
    cmd = os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
    out = tmp_path / "lw.txt"
    with open(out, "w") as f:
        p = lowil.spawn_low([cmd, "/c", f"type {target} > nul && echo READ_OK & echo x>> {target} && echo WROTE"],
                            cwd=str(work), env=dict(os.environ), stdout=f)
        p.wait(30)
        p.close()
    return out.read_text(errors="replace")


@pytest.mark.needs_medium
def test_provision_copies_verifies_labels_and_reuses(fake_git, tmp_path):
    src, tools = fake_git
    before = agentgit.manifest_of(src)
    r = agentgit.provision(src, tools)
    dest = Path(r["dest"])
    assert dest == tools / "2.99.0.windows.1" and not r["reused"]
    assert agentgit.verify(dest, full=True)["ok"]
    assert (dest / "LICENSE.txt").exists() and (dest / "usr/share/licenses/x/COPYING").exists()
    assert "NW" in lowil.label_of(dest)
    assert agentgit.manifest_of(src) == before                                   # owner installation untouched
    assert agentgit.provision(src, tools)["reused"] is True                      # one shared copy per version
    assert " " not in str(dest)
    out = low_write(tmp_path, dest / "usr" / "bin" / "bash.exe")
    assert "READ_OK" in out and "WROTE" not in out                               # Low reads, cannot modify
    assert agentgit.verify(dest, full=True)["ok"]


@pytest.mark.needs_medium
def test_tampering_is_detected(fake_git):
    src, tools = fake_git
    dest = Path(agentgit.provision(src, tools)["dest"])
    (dest / "usr/bin/sh.exe").write_bytes(b"trojan")                             # a Medium writer could; Low cannot
    v = agentgit.verify(dest)
    assert not v["ok"] and "modified: usr/bin/sh.exe" in v["problems"]
    (dest / "etc" / "extra.sh").write_text("x")
    assert any("unexpected file" in p for p in agentgit.verify(dest, full=True)["problems"])


@pytest.mark.needs_medium
def test_existing_unverifiable_copy_is_not_reused(fake_git):
    src, tools = fake_git
    dest = Path(agentgit.provision(src, tools)["dest"])
    (dest / "cmd/git.exe").write_bytes(b"changed")
    with pytest.raises(RuntimeError):
        agentgit.provision(src, tools)


@pytest.mark.needs_medium
def test_prune_removes_only_other_copies(fake_git, tmp_path, monkeypatch):
    src, tools = fake_git
    agentgit.provision(src, tools)
    monkeypatch.setattr(agentgit, "version_of", lambda root: "3.0.0.windows.1")
    agentgit.provision(src, tools)
    assert agentgit.prune("3.0.0.windows.1", tools) == ["2.99.0.windows.1"]
    assert (tools / "3.0.0.windows.1").exists() and src.exists()
