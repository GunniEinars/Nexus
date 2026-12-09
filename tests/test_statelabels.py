"""D75: supervisor-state labelling migration on SCRATCH data roots only (never live state). Each protection is paired
with the legitimate path (D26): the Medium supervisor keeps working, rollback restores access."""
import json
import os
import sys
from pathlib import Path

import pytest

import orch

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity labels")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import lowil  # noqa: E402
import statelabels  # noqa: E402


def fake_root(tmp_path):
    root = tmp_path / "root"
    (root / "api").mkdir(parents=True)
    (root / "api" / "endpoint.json").write_text('{"token": "t"}')
    (root / "remote").mkdir()
    (root / "remote" / "state.json").write_text("{}")
    (root / "host.json").write_text("{}")
    st = root / "projects" / "p" / "state"
    (st / "deep").mkdir(parents=True)
    (st / "tasks.json").write_text("{}")
    (st / "deep" / "x.txt").write_text("x")
    (root / "projects" / "p" / "command_center.json").write_text("{}")
    (root / "work").mkdir()
    (root / "work" / "src.py").write_text("print(1)")
    return root


@pytest.mark.needs_medium
def test_apply_denies_low_reads_and_keeps_medium_access_then_rollback_restores(tmp_path):
    root = fake_root(tmp_path)
    assert statelabels.verify(root, tmp_path / "s1")["exposed"]                   # baseline: Low can read today
    r = statelabels.apply(root)
    assert set(r["labelled"]) == {"api", "remote", "host.json", "projects/p/state", "projects/p/command_center.json"}
    v = statelabels.verify(root, tmp_path / "s2")
    assert v["exposed"] == [] and v["checked"] >= 7
    st = root / "projects" / "p" / "state"
    (st / "x.tmp").write_text("{}")                                               # Medium writes, os.replace works
    os.replace(st / "x.tmp", st / "tasks.json")
    assert json.loads((st / "tasks.json").read_text()) == {}
    assert "NWNR" in lowil.label_of(st / "tasks.json")                           # replaced files inherit
    assert statelabels.verify(root, tmp_path / "s3")["exposed"] == []
    assert "NWNR" not in lowil.label_of(root / "work" / "src.py")                 # unprotected areas untouched
    statelabels.rollback(root)
    assert not (root / statelabels.MANIFEST).exists()
    assert "NWNR" not in lowil.label_of(st / "deep" / "x.txt")
    assert len(statelabels.verify(root, tmp_path / "s4")["exposed"]) >= 7         # access restored


@pytest.mark.needs_medium
def test_apply_refuses_twice_and_rollback_needs_a_manifest(tmp_path):
    root = fake_root(tmp_path)
    with pytest.raises(RuntimeError):
        statelabels.rollback(root)
    statelabels.apply(root)
    with pytest.raises(RuntimeError):
        statelabels.apply(root)
    statelabels.rollback(root)


@pytest.mark.needs_medium
def test_supervisor_and_low_worker_on_a_labelled_data_root(make_env, tmp_path):
    """mode1-preview with labelled state: the Medium supervisor dispatches, integrates and records as before; the Low
    worker cannot read the state (task registry, owner config) and its legitimate work is still integrated."""
    rt = {"security_profile": "mode1-preview", "agents_root": str(tmp_path / "agents"),
          "msys_dlls": [str(tmp_path / "fake-git" / "usr" / "bin" / "msys-2.0.dll")]}
    e = make_env(runtime=rt)
    statelabels.apply(e.ws)                                                       # the test env's data root
    try:
        assert statelabels.verify(e.ws, tmp_path / "probe")["exposed"] == []
        t = e.task("L1", "done")
        p = Path(t["prompt_file"])
        targets = [orch.STATE / "tasks.json", e.config_file]
        p.write_text(p.read_text(encoding="utf-8") + "".join(f"\nSTUB-READ: {x}" for x in targets) + "\n",
                     encoding="utf-8")
        e.add(t)
        e.drive(lambda: e.state_of("L1") in ("WORKER_DONE", "DISPATCH_FAILED", "WORKER_FAILED", "RETRY_WAIT"))
        assert e.state_of("L1") == "WORKER_DONE", e.tasks()["L1"].get("history")
        done = json.loads((orch.DONE / "L1.json").read_text(encoding="utf-8"))
        assert done["integrity"] == "Low"
        reads = {k: v for k, v in done["escapes"].items() if k.startswith("read:")}
        assert len(reads) == 2 and all(v.startswith("denied") for v in reads.values()), reads
        assert (Path(e.tasks()["L1"]["worktree"]) / "stub-output.txt").exists()
    finally:
        statelabels.rollback(e.ws)


@pytest.mark.needs_medium
def test_mode0_supervisor_unaffected_by_labels(make_env):
    e = make_env()
    statelabels.apply(e.ws)
    try:
        e.add(e.task("Z1", "done"))
        e.drive(lambda: e.state_of("Z1") == "WORKER_DONE")
    finally:
        statelabels.rollback(e.ws)
