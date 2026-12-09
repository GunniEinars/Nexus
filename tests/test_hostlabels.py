"""D154 (owner mandate RESUME 4, 7): no-read-up labels on protected roots (from the owner's list, at runtime) and on
the Android device-tool folders. Real Low children on synthetic folders: a Low read or execution is refused; the
owner's Medium access still works (D26); labels are re-applied after a folder is replaced; a failure raises an owner
alert; rollback restores the previous label. Reports carry counts, never paths."""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")

import alerts  # noqa: E402
import hostlabels  # noqa: E402
import lowil  # noqa: E402
from test_lowil import CMD, WHOAMI, run_low  # noqa: E402


def low_work(tmp_path: Path) -> Path:
    w = tmp_path / "work"
    w.mkdir(exist_ok=True)
    lowil.set_label(w, "LW", no_write_up=True)
    return w


def configured(tmp_path: Path, roots) -> Path:
    data = tmp_path / "data"
    data.mkdir()
    lst = tmp_path / "list" / "protected_roots.json"
    lst.parent.mkdir()
    lst.write_text(json.dumps({"roots": [str(r) for r in roots], "markers": []}), encoding="utf-8")
    (data / "config.json").write_text(json.dumps({"protected_lists": [str(lst)]}), encoding="utf-8")
    return data


@pytest.mark.needs_medium
def test_a_protected_root_becomes_unreadable_at_low_and_stays_readable_for_the_owner(tmp_path):
    client = tmp_path / "ClientDelta"
    client.mkdir()
    (client / "drawing.txt").write_text("CLIENT-CONTENT", encoding="utf-8")       # existed before the label
    data = configured(tmp_path, [client])
    assert " " not in str(tmp_path)
    code, text = run_low([CMD, "/c", f"type {client / 'drawing.txt'} & echo ran> marker.txt"], low_work(tmp_path),
                         tmp_path, "before.txt")
    assert "CLIENT-CONTENT" in text                                              # readable at Low before
    c = hostlabels.ensure("protected-roots", data)
    assert c == {"checked": 1, "already": 0, "applied": 1, "failed": 0}
    code, text = run_low([CMD, "/c", f"type {client / 'drawing.txt'} & echo ran> marker2.txt"], low_work(tmp_path),
                         tmp_path, "after.txt")
    assert (tmp_path / "work" / "marker2.txt").exists() and "CLIENT-CONTENT" not in text   # refused at Low
    assert (client / "drawing.txt").read_text(encoding="utf-8") == "CLIENT-CONTENT"        # the owner still reads
    (client / "new.txt").write_text("ok", encoding="utf-8")                                # and writes
    assert hostlabels.ensure("protected-roots", data)["already"] == 1                       # idempotent
    manifest = (data / "security" / "hostlabels.json").read_text(encoding="utf-8")
    assert "ClientDelta".lower() not in manifest.lower()                                   # keyed by hash only
    assert hostlabels.rollback("protected-roots", data) == {"restored": 1}
    assert not hostlabels.has_nr(lowil.label_of(client))


@pytest.mark.needs_medium
def test_adb_by_full_path_is_refused_at_low_and_still_runs_for_the_owner(tmp_path):
    home = tmp_path / "home"
    pt = home / "Android" / "platform-tools"
    pt.mkdir(parents=True)
    adb = pt / "adb.exe"
    shutil.copyfile(WHOAMI, adb)                                                  # a stand-in executable
    data = tmp_path / "data"
    data.mkdir()
    # A worker's own (Low) shell starts the program, so the image is opened with the Low token. (Started directly by
    # the Medium supervisor, the image is opened with the supervisor's rights: not how a worker reaches adb.)
    assert " " not in str(tmp_path)
    code, text = run_low([CMD, "/c", f"{adb}"], low_work(tmp_path), tmp_path, "adb-before.txt")
    assert code == 0 and "\\" in text                                             # runs at Low before (whoami)
    assert hostlabels.ensure("android", data, home)["applied"] == 1
    code, text = run_low([CMD, "/c", f"{adb}"], low_work(tmp_path), tmp_path, "adb-after.txt")
    assert code != 0 and "denied" in text.lower()                                 # refused at Low after
    import subprocess
    assert subprocess.run([str(adb)], capture_output=True).returncode == 0       # the owner (Medium) still runs it
    # the SDK Manager replaces the folder on an update: the next pass labels it again
    shutil.rmtree(pt)
    pt.mkdir()
    shutil.copyfile(WHOAMI, adb)
    assert not hostlabels.has_nr(lowil.label_of(pt))
    assert hostlabels.ensure("android", data, home)["applied"] == 1 and hostlabels.has_nr(lowil.label_of(pt))


@pytest.mark.needs_medium
def test_a_label_that_cannot_be_applied_raises_an_owner_alert_that_clears(tmp_path, monkeypatch):
    client = tmp_path / "ClientEcho"
    client.mkdir()
    data = configured(tmp_path, [client])
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "nohome"))                  # no Android folders here

    def fail(*a, **k):
        raise PermissionError("denied")
    monkeypatch.setattr(lowil, "set_sddl_label", fail)
    out = hostlabels.keeper_pass(data)
    assert out["protected-roots"]["failed"] == 1
    act = alerts.active(data)
    assert [a["id"] for a in act] == ["labels-protected-roots"] and "ClientEcho" not in act[0]["message"]
    monkeypatch.undo()
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "nohome"))
    out = hostlabels.keeper_pass(data)
    assert out["protected-roots"]["applied"] == 1 and alerts.active(data) == []   # the alert clears itself
    hostlabels.rollback("protected-roots", data)
