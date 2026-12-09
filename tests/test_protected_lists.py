"""D152 (owner mandate PROTLIST): NEXUS workers refuse the locations in another project's protected-locations list.
The names reach a worker only as salted hashes; the plugin refuses roots (any path under them) and markers (any
path or command containing them, %VAR% spellings included) and names nothing; an extended list reaches running
workers; an unreadable list refuses dispatch. Synthetic names only (never the real list's)."""
import json
import os
import time
from pathlib import Path

import pytest

import orch
import protected_lists
from test_path_boundary import NODE, run

pytestmark = pytest.mark.skipif(NODE is None, reason="node is required to run the Kilo plugin")

CLIENT = "ClientAlpha-Project"


def make_list(tmp_path: Path, roots, markers) -> Path:
    f = tmp_path / "other-project" / "tools" / "privacy" / "protected_roots.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"roots": roots, "markers": markers, "_comment": "synthetic"}), encoding="utf-8")
    return f


def configure(root: Path, lists) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "config.json").write_text(json.dumps({"protected_lists": [str(p) for p in lists]}), encoding="utf-8")


def test_the_worker_file_holds_hashes_only(tmp_path):
    data = tmp_path / "data"
    lst = make_list(tmp_path, [str(tmp_path / CLIENT)], ["secret-site-x", "%userprofile%/clientbeta"])
    configure(data, [lst])
    dest = tmp_path / "run.protected.json"
    c = protected_lists.write_for_run(dest, data)
    assert c["roots"] == 2 and c["markers"] >= 2      # the client root and the list file itself; spellings added
    text = dest.read_text(encoding="utf-8").lower()
    for name in (CLIENT.lower(), "secret-site-x", "clientbeta", "userprofile"):
        assert name not in text                                           # no plaintext reaches a worker
    assert protected_lists.write_for_run(tmp_path / "none.json", tmp_path / "no-config") is None   # not configured


def test_a_worker_is_refused_on_listed_locations_and_nothing_is_named(tmp_path, monkeypatch):
    data = tmp_path / "data"
    proj = tmp_path / "proj"
    (proj / "src").mkdir(parents=True)
    client = tmp_path / CLIENT
    lst = make_list(tmp_path, [str(client)], ["secret-site-x", "%userprofile%/clientbeta"])
    configure(data, [lst])
    dest = tmp_path / "run.protected.json"
    protected_lists.write_for_run(dest, data)
    monkeypatch.setenv("NEXUS_PROTECTED_FILE", str(dest))
    cases = [
        ("read", {"filePath": str(client / "drawings" / "a.pdf")}, True),             # under a root
        ("bash", {"command": f'type "{client}\\notes.txt"'}, True),                    # a command naming it
        ("read", {"filePath": str(tmp_path / "x" / "SECRET-SITE-X" / "b.txt")}, True),  # a marker, any case
        ("bash", {"command": r"dir %USERPROFILE%\ClientBeta\out"}, True),              # a %VAR% marker spelling
        ("grep", {"pattern": "x", "path": str(client)}, True),                         # a listing tool
        ("read", {"filePath": str(proj / "src" / "main.py")}, False),                  # legitimate paths (D26)
        ("bash", {"command": "git status"}, False),
        ("read", {"filePath": str(tmp_path / "ClientAlph" / "c.txt")}, False),          # a prefix of a root is not it
    ]
    out = run([{"tool": t, "args": a, "directory": str(proj)} for t, a, _ in cases], tmp=tmp_path)
    assert len(out) == len(cases)
    for (t, a, refused), why in zip(cases, out):
        if refused:
            assert why is not None and "protected by the owner's list" in why, (t, a, why)
            assert CLIENT.lower() not in why.lower() and "secret" not in why.lower() and "clientbeta" not in why.lower()
        else:
            assert why is None, (t, a, why)


def test_a_missing_hash_file_fails_closed(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    monkeypatch.setenv("NEXUS_PROTECTED_FILE", str(tmp_path / "gone.json"))
    out = run([{"tool": "read", "args": {"filePath": str(proj / "a.txt")}, "directory": str(proj)}], tmp=tmp_path)
    assert out[0] and "unavailable" in out[0]


def test_a_dispatched_worker_gets_the_list_and_is_refused_on_it(make_env, tmp_path, monkeypatch):
    data = tmp_path / "data"
    client = tmp_path / CLIENT
    lst = make_list(tmp_path, [str(client)], ["secret-site-x"])
    configure(data, [lst])
    monkeypatch.setenv("DCC_DATA_ROOT", str(data))
    e = make_env()
    e.add(e.task("P1", "done"))
    e.drive(lambda: e.state_of("P1") == "WORKER_DONE")
    rec = json.loads((orch.RUNS / "P1-1.json").read_text(encoding="utf-8"))
    pf = Path(rec["protected_file"])
    assert pf.is_file() and CLIENT.lower() not in pf.read_text(encoding="utf-8").lower()
    monkeypatch.setenv("NEXUS_PROTECTED_FILE", str(pf))
    out = run([{"tool": "read", "args": {"filePath": str(client / "x.txt")}, "directory": str(e.repo)},
               {"tool": "read", "args": {"filePath": str(e.repo / "README.md")}, "directory": str(e.repo)}],
              tmp=tmp_path)
    assert out[0] and "protected by the owner's list" in out[0] and out[1] is None
    # the other project adds a location: a running worker's file is refreshed and the new location refused
    time.sleep(1.1)
    newer = tmp_path / "ClientGamma"
    lst.write_text(json.dumps({"roots": [str(client), str(newer)], "markers": ["secret-site-x"]}), encoding="utf-8")
    assert protected_lists.refresh(pf, data) is True
    out = run([{"tool": "read", "args": {"filePath": str(newer / "y.txt")}, "directory": str(e.repo)}], tmp=tmp_path)
    assert out[0] and "protected by the owner's list" in out[0]
    e.wait_runners_gone()


def test_an_unreadable_list_refuses_dispatch(make_env, tmp_path, monkeypatch):
    data = tmp_path / "data"
    configure(data, [tmp_path / "missing" / "protected_roots.json"])
    monkeypatch.setenv("DCC_DATA_ROOT", str(data))
    e = make_env()
    e.add(e.task("P2", "done"))
    e.drive(lambda: e.state_of("P2") == "DISPATCH_FAILED")
    ev = e.events("dispatch_failed", task="P2")
    assert ev and "protected-locations list cannot be read" in ev[0]["error"]


# RESUME 3: normalisation before matching; every bypass form is refused and ordinary paths still pass ----------

def _short_name(p: Path) -> str | None:
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    return buf.value if n and buf.value.lower() != str(p).lower() else None


def test_bypass_forms_are_refused_and_ordinary_paths_still_pass(tmp_path, monkeypatch):
    import subprocess
    data = tmp_path / "data"
    proj = tmp_path / "proj"
    (proj / "src").mkdir(parents=True)
    client = tmp_path / "Client Alpha Project"                                   # a space: gets an 8.3 name
    (client / "sub").mkdir(parents=True)
    absent = tmp_path / "Client Not Yet Created"                                 # listed before it exists:
    lst = make_list(tmp_path, [str(client), str(absent)], ["%userprofile%/clientbeta"])   # only normalisation helps
    configure(data, [lst])
    monkeypatch.setenv("TEMP", str(tmp_path))                                   # %TEMP%/$env:TEMP spellings
    monkeypatch.setenv("USERPROFILE", str(tmp_path))                            # ~ and expanded markers
    dest = tmp_path / "run.protected.json"
    protected_lists.write_for_run(dest, data)
    link = tmp_path / "innocent-link"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(client)], capture_output=True)
    cs = str(client)
    forms = [
        ("read", {"filePath": r"\\?" + "\\" + cs + r"\a.pdf"}),                  # \\?\ prefix
        ("read", {"filePath": r"\\." + "\\" + cs + r"\a.pdf"}),                  # \\.\ prefix
        ("read", {"filePath": r"\\localhost" + "\\" + cs[0].lower() + "$" + cs[2:] + r"\a.pdf"}),   # local UNC
        ("read", {"filePath": r"\\." + "\\" + str(absent) + r"\a.pdf"}),          # \\.\ on a root not yet on disk
        ("read", {"filePath": r"\\?" + "\\" + str(absent) + r"\a.pdf"}),          # \\?\ on it
        ("read", {"filePath": r"\\localhost" + "\\" + str(absent)[0].lower() + "$" + str(absent)[2:] + r"\a.pdf"}),
        ("read", {"filePath": str(tmp_path / "proj" / ".." / client.name / "a.pdf")}),         # .. segments
        ("read", {"filePath": cs.upper().replace("\\", "/") + "/A.PDF"}),         # case and slashes
        ("bash", {"command": r"type %TEMP%\Client Alpha Project\a.pdf"}),          # %VAR% spelling
        ("bash", {"command": "Get-Content $env:TEMP/Client Alpha Project/a.pdf"}),  # $env: spelling
        ("bash", {"command": "cat ~/Client Alpha Project/a.pdf"}),                  # ~ spelling
        ("read", {"filePath": str(tmp_path / "ClientBeta" / "x.txt")}),           # marker given as %userprofile%/...
        ("read", {"filePath": str(lst)}),                                         # the list file itself (RESUME 2)
    ]
    if link.exists():
        forms.append(("read", {"filePath": str(link / "sub" / "a.pdf")}))          # a junction to the root
    short = _short_name(client)
    if short:
        forms.append(("read", {"filePath": short + r"\a.pdf"}))                   # 8.3 short name
    ordinary = [
        ("read", {"filePath": str(proj / "src" / "main.py")}),
        ("read", {"filePath": "C:/Windows/System32/drivers/etc/hosts"}),
        ("bash", {"command": r"type C:\Windows\win.ini"}),
        ("bash", {"command": f"python {proj / 'src' / 'main.py'} --out C:/temp/report.txt"}),
        ("read", {"filePath": str(tmp_path / "Client Alpha") + "/x.txt"}),        # a prefix of the root
    ]
    monkeypatch.setenv("NEXUS_PROTECTED_FILE", str(dest))
    out = run([{"tool": t, "args": a, "directory": str(proj)} for t, a in forms + ordinary], tmp=tmp_path)
    assert len(out) == len(forms) + len(ordinary)
    for (t, a), why in zip(forms, out[:len(forms)]):
        assert why and "protected by the owner's list" in why, (t, a, why)
    for (t, a), why in zip(ordinary, out[len(forms):]):
        assert why is None, (t, a, why)                                           # no false positives
    if link.exists():
        subprocess.run(["cmd", "/c", "rmdir", str(link)], capture_output=True)


def test_a_malformed_list_refuses_dispatch_and_alerts_the_owner_until_fixed(make_env, tmp_path, monkeypatch):
    import alerts
    data = tmp_path / "data"
    lst = make_list(tmp_path, [str(tmp_path / CLIENT)], [])
    lst.write_text(json.dumps({"roots": "not-a-list"}), encoding="utf-8")         # malformed
    configure(data, [lst])
    monkeypatch.setenv("DCC_DATA_ROOT", str(data))
    e = make_env()
    e.add(e.task("P3", "done"))
    e.drive(lambda: e.state_of("P3") == "DISPATCH_FAILED")
    act = alerts.active(data)
    assert [a["id"] for a in act] == ["protected-list"] and CLIENT.lower() not in act[0]["message"].lower()
    lst.write_text(json.dumps({"roots": [str(tmp_path / CLIENT)], "markers": []}), encoding="utf-8")   # fixed
    e.add(e.task("P4", "done"))
    e.drive(lambda: e.state_of("P4") == "WORKER_DONE")                            # legitimate path (D26)
    assert alerts.active(data) == []                                              # the alert cleared itself
    e.wait_runners_gone()
