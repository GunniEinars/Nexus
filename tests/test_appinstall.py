"""C4A: the built NEXUS app is copied out of the repository into a versioned per-user folder and Start-menu and
desktop shortcuts point at the current copy (D11: plain files and .lnk files, no installer, no registry, no
administrator rights). Every test uses ``tmp_path`` for the data root and passes its own shortcut folders, so no
test ever writes to the real Start menu or Desktop (D110). D26: the legitimate path is exercised, not only refusals.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

import appinstall

V1, V2, V3, V4, V5 = (f"{n:012x}" for n in range(1, 6))


def pe_bytes(payload: bytes = b"synthetic NEXUS build") -> bytes:
    """A minimal valid 64-bit Windows program header with no DLL imports (D157: install checks that the program can
    start, so a test 'program' must at least be one), followed by a payload that makes each build distinct."""
    import struct
    dos = b"MZ" + bytes(0x3A) + struct.pack("<I", 0x40)
    coff = struct.pack("<HHIIIHH", 0x8664, 0, 0, 0, 0, 240, 0x22)
    opt = struct.pack("<H", 0x20B) + bytes(238)
    return dos + b"PE" + bytes(2) + coff + opt + payload


def make_exe(path: Path, payload: bytes = b"synthetic NEXUS build") -> Path:
    path.write_bytes(pe_bytes(payload))
    return path


def version_record(data_root: Path, version: str) -> dict:
    return json.loads((appinstall.app_root(data_root) / version / "version.json").read_text(encoding="utf-8"))


def current_record(data_root: Path) -> dict:
    return json.loads((appinstall.app_root(data_root) / "current.json").read_text(encoding="utf-8"))


def set_installed_utc(data_root: Path, version: str, utc: str) -> None:
    path = appinstall.app_root(data_root) / version / "version.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["installed_utc"] = utc
    path.write_text(json.dumps(record), encoding="utf-8")


def same_path(a, b) -> bool:
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


# -------------------------------------------------------------------------------------------- install core
@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_install_copies_the_exe_and_records_current(tmp_path):
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    data = tmp_path / "data"

    out = appinstall.install(exe, data, V1, "NEXUS first build")

    dest = appinstall.app_root(data) / V1 / "NEXUS.exe"
    assert dest.is_file() and dest.read_bytes() == exe.read_bytes()
    assert out["version"] == V1 and same_path(out["path"], dest) and out["previous"] is None
    assert out["sha256"] == hashlib.sha256(exe.read_bytes()).hexdigest()
    record = version_record(data, V1)
    assert record["version"] == V1 and record["label"] == "NEXUS first build" and record["sha256"] == out["sha256"]
    assert record["installed_utc"]
    assert current_record(data) == {"version": V1, "previous": None}
    cur = appinstall.current(data)
    assert cur is not None and cur["version"] == V1 and cur["label"] == "NEXUS first build"


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_reinstall_same_version_is_idempotent(tmp_path):
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    data = tmp_path / "data"
    appinstall.install(exe, data, V1, "build one")
    dest = appinstall.app_root(data) / V1 / "NEXUS.exe"
    mtime = dest.stat().st_mtime_ns
    installed_utc = version_record(data, V1)["installed_utc"]

    import time
    time.sleep(0.05)
    out = appinstall.install(exe, data, V1, "build one")

    assert out["sha256"] == version_record(data, V1)["sha256"]
    assert dest.stat().st_mtime_ns == mtime                     # same sha256 -> no copy
    assert version_record(data, V1)["installed_utc"] == installed_utc
    assert current_record(data) == {"version": V1, "previous": None}


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_previous_tracks_the_version_that_was_current(tmp_path):
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    data = tmp_path / "data"
    assert appinstall.install(exe, data, V1, "one")["previous"] is None
    assert appinstall.install(exe, data, V2, "two")["previous"] == V1
    assert appinstall.install(exe, data, V3, "three")["previous"] == V2
    # Re-installing the current version leaves `previous` unchanged.
    assert appinstall.install(exe, data, V3, "three")["previous"] == V2
    assert current_record(data) == {"version": V3, "previous": V2}
    # Installing an older version makes it current again, exactly like a rollback.
    assert appinstall.install(exe, data, V1, "one")["previous"] == V3
    assert current_record(data) == {"version": V1, "previous": V3}


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_select_makes_an_installed_version_current_and_refuses_unknown(tmp_path):
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    data = tmp_path / "data"
    appinstall.install(exe, data, V1, "one")
    appinstall.install(exe, data, V2, "two")
    assert current_record(data) == {"version": V2, "previous": V1}

    out = appinstall.select(data, V1)
    assert out["version"] == V1 and out["previous"] == V2
    assert current_record(data) == {"version": V1, "previous": V2}
    assert appinstall.current(data)["label"] == "one"

    with pytest.raises(ValueError):
        appinstall.select(data, V3)                    # not installed
    with pytest.raises(ValueError):
        appinstall.select(data, "ABCDEF012345")        # not a valid id, and certainly not installed


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_prune_keeps_current_and_previous_and_skips_an_undeletable_exe(tmp_path, monkeypatch):
    data = tmp_path / "data"
    versions = [V1, V2, V3, V4, V5]
    for n, version in enumerate(versions, start=1):
        make_exe(tmp_path / f"{version}.exe", payload=f"build {version}".encode())
        appinstall.install(tmp_path / f"{version}.exe", data, version, f"build {n}")
        set_installed_utc(data, version, f"2026-01-0{n}T00:00:00+00:00")
    # Current is the oldest version; previous is the newest. Both must survive any prune.
    appinstall.select(data, V1)
    assert current_record(data) == {"version": V1, "previous": V5}

    real_unlink = Path.unlink

    def fake_unlink(self, *args, **kwargs):
        if self.name == "NEXUS.exe" and self.parent.name == V2:
            raise PermissionError("the executable is running")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)

    removed = appinstall.prune(data, keep=2)

    assert removed == [V3]                                    # newest two (V5, V4) kept; V1 current; V2 locked
    root = appinstall.app_root(data)
    assert not (root / V3).exists()
    assert (root / V2 / "NEXUS.exe").is_file()                # skipped, not deleted
    assert (root / V1 / "NEXUS.exe").is_file() and (root / V5 / "NEXUS.exe").is_file()
    assert (root / V4 / "NEXUS.exe").is_file()


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_invalid_version_and_label_are_refused_and_a_messy_label_is_cleaned(tmp_path):
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    data = tmp_path / "data"
    for bad in ("ABCDEF012345", "abcdef01234", "abcdef0123456", "../abcdef012345", "", None):
        with pytest.raises(ValueError):
            appinstall.install(exe, data, bad, "label")
    for bad_label in ("", "   ", "\x01\x02\x03", "x" * 121, None):
        with pytest.raises(ValueError):
            appinstall.install(exe, data, V1, bad_label)

    appinstall.install(exe, data, V1, "  NEXUS\x00 command \x1fcenter  ")   # control characters are stripped
    assert version_record(data, V1)["label"] == "NEXUS command center"


# ----------------------------------------------------------------------------------------------- shortcuts
@pytest.mark.skipif(sys.platform != "win32", reason="a real .lnk is created through WScript.Shell")
def test_write_and_read_a_shortcut(tmp_path):
    exe = make_exe(tmp_path / "NEXUS.exe")
    lnk = tmp_path / "NEXUS.lnk"

    appinstall.write_shortcut(lnk, exe, tmp_path, "NEXUS command center", icon=exe)
    assert lnk.is_file()
    back = appinstall.read_shortcut(lnk)
    assert back is not None
    assert same_path(back["target"], exe)
    assert same_path(back["workdir"], tmp_path)
    assert back["description"] == "NEXUS command center"

    # Replacing an existing shortcut points it at the new target.
    other = make_exe(tmp_path / "NEXUS-new.exe")
    appinstall.write_shortcut(lnk, other, other.parent, "NEXUS command center", icon=other)
    assert same_path(appinstall.read_shortcut(lnk)["target"], other)


def test_read_missing_shortcut_is_none(tmp_path):
    assert appinstall.read_shortcut(tmp_path / "does-not-exist.lnk") is None


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
@pytest.mark.skipif(sys.platform != "win32", reason="a real .lnk is created through WScript.Shell")
def test_ensure_shortcuts_rewrites_a_shortcut_that_points_at_an_old_version(tmp_path):
    data = tmp_path / "data"
    dirs = {"start_menu": tmp_path / "StartMenu", "desktop": tmp_path / "Desktop"}
    for folder in dirs.values():
        folder.mkdir()
    exe1 = make_exe(tmp_path / "build1.exe", payload=b"build one")
    exe2 = make_exe(tmp_path / "build2.exe", payload=b"build two")
    appinstall.install(exe1, data, V1, "one")

    first = appinstall.ensure_shortcuts(data, dirs)
    for name in ("start_menu", "desktop"):
        assert first[name]["ok"] is True
        assert same_path(first[name]["target"], appinstall.app_root(data) / V1 / "NEXUS.exe")
        assert (dirs[name] / "NEXUS.lnk").is_file()

    appinstall.install(exe2, data, V2, "two")
    second = appinstall.ensure_shortcuts(data, dirs)
    for name in ("start_menu", "desktop"):
        assert second[name]["ok"] is True
        assert same_path(second[name]["target"], appinstall.app_root(data) / V2 / "NEXUS.exe")
        assert same_path(appinstall.read_shortcut(dirs[name] / "NEXUS.lnk")["target"],
                         appinstall.app_root(data) / V2 / "NEXUS.exe")

    st = appinstall.status(data, dirs)
    assert st["current"]["version"] == V2 and st["previous"] == V1
    assert st["shortcuts"]["start_menu"]["exists"] is True
    assert st["shortcuts"]["start_menu"]["points_at_current"] is True
    assert st["shortcuts"]["desktop"]["points_at_current"] is True

    appinstall.remove_shortcuts(dirs)
    assert not (dirs["start_menu"] / "NEXUS.lnk").exists()
    assert not (dirs["desktop"] / "NEXUS.lnk").exists()


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_a_missing_shortcut_folder_is_reported_not_raised(tmp_path):
    data = tmp_path / "data"
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    appinstall.install(exe, data, V1, "one")
    dirs = {"start_menu": tmp_path / "missing-start", "desktop": tmp_path / "missing-desktop"}

    out = appinstall.ensure_shortcuts(data, dirs)

    for name in ("start_menu", "desktop"):
        assert out[name]["ok"] is False
        assert out[name]["reason"]
        assert out[name]["path"].endswith("NEXUS.lnk")
        assert not (dirs[name] / "NEXUS.lnk").exists()
    assert not dirs["start_menu"].exists() and not dirs["desktop"].exists()


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
def test_status_reports_versions_with_labels_and_shortcut_state(tmp_path):
    data = tmp_path / "data"
    exe = make_exe(tmp_path / "NEXUS-build.exe")
    appinstall.install(exe, data, V1, "one")
    appinstall.install(exe, data, V2, "two")
    dirs = {"start_menu": tmp_path / "StartMenu", "desktop": tmp_path / "Desktop"}

    st = appinstall.status(data, dirs)

    assert st["current"]["version"] == V2 and st["current"]["label"] == "two"
    assert st["previous"] == V1
    labels = {entry["version"]: entry["label"] for entry in st["installed"]}
    assert labels == {V1: "one", V2: "two"}
    assert st["shortcuts"]["start_menu"]["exists"] is False
    assert st["shortcuts"]["start_menu"]["points_at_current"] is False


# Owner mandate SIGN 4: a Low-integrity process (a worker) cannot write where the owner's app lives, so it cannot
# replace the program the owner launches or repoint its shortcut; the owner's own install still works (D26).
@pytest.mark.needs_medium
@pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")
def test_a_low_process_cannot_replace_the_installed_app_or_its_shortcut(tmp_path):
    import lowil
    cmd = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")

    def low(command):  # paths unquoted: list2cmdline's \" escapes are not cmd syntax (tmp paths have no spaces)
        p = lowil.spawn_low([cmd, "/c", command], cwd=str(tmp_path), env=dict(os.environ))
        try:
            p.wait(60)
        finally:
            p.close()

    root = tmp_path / "data"
    root.mkdir()
    lowil.set_label(root, "LW", no_write_up=True)          # worst case: the data root itself is writable by Low
    control = root / "control"
    control.mkdir()
    low(f'echo probe> {control / "low.txt"}')
    assert (control / "low.txt").is_file()                   # the probe really writes where Low may write

    exe = tmp_path / "built.exe"
    exe.write_bytes(pe_bytes(b"owner build"))
    info = appinstall.install(exe, root, "0123456789ab", "owner build")
    dirs = {"start_menu": tmp_path / "start", "desktop": tmp_path / "desk"}
    for d in dirs.values():
        d.mkdir()
    assert all(v["ok"] for v in appinstall.ensure_shortcuts(root, dirs).values())
    target = Path(info["path"])
    lnk = dirs["desktop"] / "NEXUS.lnk"
    lnk_before = lnk.read_bytes()

    low(f'echo evil> {target}')
    low(f'echo evil> {target.parent / "evil.dll"}')
    low(f'echo evil> {appinstall.app_root(root) / "evil.txt"}')
    low(f'echo evil> {appinstall.app_root(root) / "current.json"}')
    low(f'echo evil> {lnk}')
    assert target.read_bytes() == pe_bytes(b"owner build")
    assert not (target.parent / "evil.dll").exists() and not (appinstall.app_root(root) / "evil.txt").exists()
    assert json.loads((appinstall.app_root(root) / "current.json").read_text(encoding="utf-8"))["version"] == "0123456789ab"
    assert lnk.read_bytes() == lnk_before

    exe.write_bytes(pe_bytes(b"owner build 2"))                      # the legitimate path: the owner installs again
    assert appinstall.install(exe, root, "ba9876543210", "owner build 2")["previous"] == "0123456789ab"


# D157 (owner rule APPSMOKE): the first CP4 install copied NEXUS.exe without WebView2Loader.dll, and the app could not
# start. An install now carries every DLL the program imports that is not part of Windows, refuses an incomplete
# version, and the installed app is launched and checked before an update counts as done.
STANDIN = r'''
import json, os, sys, tkinter
root = tkinter.Tk()
root.title("stand-in NEXUS")
def beat():
    d = os.path.join(os.environ["DCC_DATA_ROOT"], "app", "heartbeats")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{os.getpid()}.json"), "w") as f:
        json.dump({"pid": os.getpid(), "api_ok": sys.argv[1] == "ok", "projects": 3}, f)
if sys.argv[1] != "silent":
    root.after(300, beat)
root.mainloop()
'''


def _python_app(tmp_path, with_dlls=True):
    """A real Windows program with non-system DLL imports: a copy of this Python, named NEXUS.exe."""
    src = Path(sys.executable)
    comps = [src.parent / n for n in appinstall.pe_imports(src) if (src.parent / n).is_file()]
    exe = tmp_path / "build" / "NEXUS.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(src.read_bytes())
    return exe, (comps if with_dlls else [])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows programs")
def test_the_import_table_names_the_dlls_a_program_needs():
    names = [n.lower() for n in appinstall.pe_imports(Path(sys.executable))]
    assert "kernel32.dll" in names and any(n.startswith("python3") for n in names)


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
@pytest.mark.skipif(sys.platform != "win32", reason="Windows programs")
def test_an_install_without_the_programs_dlls_is_refused_and_with_them_it_works(tmp_path):
    root = tmp_path / "data"
    exe, comps = _python_app(tmp_path)
    with pytest.raises(ValueError, match="would not start: missing .*python3"):
        appinstall.install(exe, root, "0123456789ab", "incomplete", [])
    assert appinstall.current(root) is None                          # never became current
    info = appinstall.install(exe, root, "0123456789ab", "complete", comps)
    assert appinstall.missing_dependencies(Path(info["path"])) == []
    rec = json.loads((appinstall.app_root(root) / "0123456789ab" / "version.json").read_text(encoding="utf-8"))
    assert set(rec["files"]) == {c.name for c in comps}


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
@pytest.mark.skipif(sys.platform != "win32", reason="Windows programs")
def test_rollback_refuses_an_incomplete_version(tmp_path):
    root = tmp_path / "data"
    exe, comps = _python_app(tmp_path)
    appinstall.install(exe, root, "0123456789ab", "good", comps)
    bad = appinstall.app_root(root) / "ba9876543210"
    bad.mkdir()
    (bad / "NEXUS.exe").write_bytes(exe.read_bytes())                  # like the first CP4 install: exe alone
    with pytest.raises(ValueError, match="incomplete"):
        appinstall.select(root, "ba9876543210")
    assert appinstall.current(root)["version"] == "0123456789ab"


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
@pytest.mark.skipif(sys.platform != "win32", reason="Windows GUI")
def test_the_smoke_check_opens_the_installed_app_waits_for_it_to_load_and_closes_it(tmp_path):
    root = tmp_path / "data"
    exe, comps = _python_app(tmp_path)
    appinstall.install(exe, root, "0123456789ab", "app", comps)
    script = tmp_path / "standin.py"
    script.write_text(STANDIN, encoding="utf-8")
    ok, detail = appinstall.smoke(root, timeout=60, argv=[sys.executable, str(script), "ok"])
    assert ok, detail                                                   # the legitimate path (D26)
    assert "closed cleanly" in detail and "3 projects" in detail
    assert not list((appinstall.app_root(root) / "heartbeats").glob("*.json"))
    ok, detail = appinstall.smoke(root, timeout=8, argv=[sys.executable, str(script), "silent"])
    assert not ok and "did not report" in detail                        # window, but never loaded
    ok, detail = appinstall.smoke(root, timeout=60, argv=[sys.executable, str(script), "noapi"])
    assert not ok and "could not reach the local API" in detail
    ok, detail = appinstall.smoke(root, timeout=30, argv=[sys.executable, "-c", "raise SystemExit(3)"])
    assert not ok and "closed by itself" in detail                      # like a missing DLL at start


@pytest.mark.needs_medium  # install() sets a Medium no-write-up label (SIGN 4)
@pytest.mark.skipif(sys.platform != "win32", reason="Windows programs")
def test_the_smoke_check_refuses_an_install_that_cannot_start(tmp_path):
    root = tmp_path / "data"
    exe, comps = _python_app(tmp_path)
    appinstall.install(exe, root, "0123456789ab", "app", comps)
    for c in comps:
        (appinstall.app_root(root) / "0123456789ab" / c.name).unlink()  # the first CP4 install's state
    ok, detail = appinstall.smoke(root)
    assert not ok and "cannot start: missing" in detail


# D162 (app audit #3): the keeper tells a clean close from an unexpected end.
def test_an_app_that_ended_without_its_clean_exit_mark_is_reported(tmp_path):
    hb = appinstall.app_root(tmp_path) / "heartbeats"
    hb.mkdir(parents=True)
    (hb / "101.json").write_text(json.dumps({"pid": 101, "unix_time": 1, "exited": True}), encoding="utf-8")
    (hb / "102.json").write_text(json.dumps({"pid": 102, "unix_time": 2}), encoding="utf-8")       # vanished
    (hb / "103.json").write_text(json.dumps({"pid": 103, "unix_time": 3}), encoding="utf-8")       # still open
    out = appinstall.exit_watch(tmp_path, alive=lambda pid: pid == 103)
    assert [r["pid"] for r in out["unexpected"]] == [102] and out["clean"] == 1 and out["running"] == 1
    assert sorted(p.name for p in (hb / "ended").iterdir()) == ["101.json", "102.json"]
    assert appinstall.exit_watch(tmp_path, alive=lambda pid: pid == 103)["unexpected"] == []     # reported once


def test_by_default_only_the_start_menu_shortcut_is_written_and_read(tmp_path, monkeypatch):
    """D180 (owner): the Desktop can be a synced corporate OneDrive folder; NEXUS stays out of it by default."""
    seen = {"start_menu": tmp_path / "StartMenu", "desktop": tmp_path / "Desktop"}
    monkeypatch.setattr(appinstall, "shortcut_dirs", lambda: dict(seen))
    data = tmp_path / "data"
    data.mkdir()
    res = appinstall.ensure_shortcuts(data)
    assert set(res) == {"start_menu"} and not (tmp_path / "Desktop").exists()
