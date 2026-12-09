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


@pytest.mark.needs_medium
def test_parent_stays_medium():
    text = subprocess.run([WHOAMI, "/groups"], capture_output=True, text=True, errors="replace").stdout
    assert "Medium Mandatory Level" in text or "High Mandatory Level" in text


def test_resolve_exe_never_returns_bare_name():
    assert os.path.isabs(lowil.resolve_exe("cmd"))
    with pytest.raises(FileNotFoundError):
        lowil.resolve_exe("definitely-not-an-exe-7f3a")


@pytest.mark.needs_medium
def test_label_set_and_read(tmp_path):
    d = tmp_path / "prot"
    d.mkdir()
    lowil.set_label(d, "ME", no_read_up=True, no_write_up=True)
    lab = lowil.label_of(d)
    assert "ML" in lab and "NW" in lab and "NR" in lab and "ME" in lab


@pytest.mark.needs_medium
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


@pytest.mark.needs_medium
def test_low_child_cannot_write_unlabelled_medium_folder(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    run_low([CMD, "/c", f"echo x> {plain / 'w.txt'} & echo ran> marker.txt"], work, tmp_path)
    assert (work / "marker.txt").exists()
    assert not (plain / "w.txt").exists()


# --- N5: msys namespace guard (D26: squat denied AND the legitimate Medium join still works) ---

PROBE = r'''
import sys
sys.path.insert(0, sys.argv[1])
import lowil
st, h = lowil.create_directory_object(sys.argv[2])
print(hex(st))
'''


def _low_create(tmp_path, name):
    probe = tmp_path / "probe.py"
    probe.write_text(PROBE, encoding="utf-8")
    work = tmp_path / "w"
    work.mkdir(exist_ok=True)
    lowil.set_label(work, "LW", no_write_up=True)
    code, text = run_low([sys.executable, str(probe), os.path.dirname(lowil.__file__), name], work, tmp_path,
                         name=f"probe-{abs(hash(name))}.txt")
    return text.strip()


def test_msys_key_matches_the_runtime_formula():
    # recorded on this host: the owner's runtime printed this name (EVIDENCE_SECURITY 2026-12-05)
    p = r"\??\C:\Users\goe\AppData\Local\Programs\Git\usr\bin\msys-2.0.dll"
    assert lowil.msys_key(p) == "d7eb2de32c348957"


@pytest.mark.needs_medium
def test_guard_denies_a_low_squat_and_keeps_the_medium_join(tmp_path):
    fake_dll = str(tmp_path / f"fake-{os.getpid()}" / "msys-2.0.dll")
    name = lowil.msys_namespace_names(lowil.msys_key(fake_dll))[0]
    g = lowil.MsysNamespaceGuard([fake_dll])
    try:
        assert len(g.handles) == 2
        assert _low_create(tmp_path, name) == "0xc0000022"            # Low squat / join denied
        st, h = lowil.create_directory_object(name)                    # owner's Medium msys still joins
        assert h is not None, hex(st)
        ctypes_close(h)
    finally:
        g.close()


def test_low_can_create_an_unguarded_namespace(tmp_path):
    """Positive control for the probe, and the exposure N5 describes."""
    name = lowil.msys_namespace_names(lowil.msys_key(str(tmp_path / f"unguarded-{os.getpid()}.dll")))[0]
    assert _low_create(tmp_path, name) in ("0x0", "0x40000000")


def test_guard_refuses_a_squatted_namespace(tmp_path):
    """Fail closed: if Low already holds the namespace the guard raises instead of joining it."""
    fake_dll = str(tmp_path / f"squat-{os.getpid()}" / "msys-2.0.dll")
    name = lowil.msys_namespace_names(lowil.msys_key(fake_dll))[0]
    holder = tmp_path / "hold.py"
    holder.write_text(PROBE.replace("print(hex(st))", "print(hex(st), flush=True)\nimport time; time.sleep(20)"),
                      encoding="utf-8")
    work = tmp_path / "w2"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    out = tmp_path / "hold.txt"
    with open(out, "w") as f:
        p = lowil.spawn_low([sys.executable, str(holder), os.path.dirname(lowil.__file__), name], cwd=str(work),
                            env=dict(os.environ), stdout=f)
    try:
        import time
        end = time.time() + 20
        while time.time() < end and "0x" not in out.read_text():
            time.sleep(0.2)
        assert out.read_text().strip() in ("0x0", "0x40000000")
        with pytest.raises(PermissionError):
            lowil.MsysNamespaceGuard([fake_dll])
    finally:
        import ctypes
        ctypes.WinDLL("kernel32").TerminateProcess(p.handle, 1)
        p.close()


def ctypes_close(h):
    import ctypes
    ctypes.WinDLL("kernel32").CloseHandle(h)
