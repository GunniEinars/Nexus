"""Mode 1 building block (D73): Low-integrity launch and mandatory labels. Adversarial OS-level tests on scratch folders
only (never live state). Each control is tested on the legitimate path as well as the denied path (D26)."""
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import lowil  # noqa: E402

SYS32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
CMD = os.path.join(SYS32, "cmd.exe")
WHOAMI = os.path.join(SYS32, "whoami.exe")


def run_low(argv, cwd, tmp_path, name="out.txt"):
    out = tmp_path / name
    with open(out, "w") as f:
        p = lowil.spawn_low(argv, cwd=str(cwd), env=dict(os.environ), stdout=f)
        try:
            code = p.wait(60)
        finally:
            p.close()
    return code, out.read_text(errors="replace")


def test_child_runs_at_low_integrity(tmp_path):
    code, text = run_low([WHOAMI, "/groups"], tmp_path, tmp_path)
    assert code == 0, text
    assert "Low Mandatory Level" in text
    assert "Medium Mandatory Level" not in text


def test_parent_stays_medium():
    text = subprocess.run([WHOAMI, "/groups"], capture_output=True, text=True, errors="replace").stdout
    assert "Medium Mandatory Level" in text or "High Mandatory Level" in text


def test_resolve_exe_never_returns_bare_name():
    assert os.path.isabs(lowil.resolve_exe("cmd"))
    with pytest.raises(FileNotFoundError):
        lowil.resolve_exe("definitely-not-an-exe-7f3a")


def test_label_set_and_read(tmp_path):
    d = tmp_path / "prot"
    d.mkdir()
    lowil.set_label(d, "ME", no_read_up=True, no_write_up=True)
    lab = lowil.label_of(d)
    assert "ML" in lab and "NW" in lab and "NR" in lab and "ME" in lab


def test_low_child_denied_read_and_write_on_nwnr_folder(tmp_path):
    prot = tmp_path / "prot"
    prot.mkdir()
    (prot / "secret.txt").write_text("TOPSECRET")
    lowil.set_label(prot, "ME", no_read_up=True, no_write_up=True)
    lowil.set_label(prot / "secret.txt", "ME", no_read_up=True, no_write_up=True)
    work = tmp_path / "work"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    assert " " not in str(tmp_path)  # cmd arguments below are unquoted
    code, text = run_low([CMD, "/c", f"type {prot / 'secret.txt'} & echo x> {prot / 'new.txt'} & echo ran> marker.txt"],
                         work, tmp_path)
    assert (work / "marker.txt").exists(), text  # the command really ran at Low
    assert "TOPSECRET" not in text
    assert not (prot / "new.txt").exists()
    # the Medium parent keeps full access
    assert (prot / "secret.txt").read_text() == "TOPSECRET"
    (prot / "parent.txt").write_text("ok")
    assert (prot / "parent.txt").read_text() == "ok"


def test_low_child_can_work_in_low_labelled_folder(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    code, text = run_low([CMD, "/c", "echo hello> made.txt & type made.txt"], work, tmp_path)
    assert code == 0, text
    assert "hello" in text
    assert (work / "made.txt").exists()


def test_low_child_cannot_write_unlabelled_medium_folder(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    run_low([CMD, "/c", f"echo x> {plain / 'w.txt'} & echo ran> marker.txt"], work, tmp_path)
    assert (work / "marker.txt").exists()
    assert not (plain / "w.txt").exists()
