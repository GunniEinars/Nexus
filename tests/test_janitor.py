"""Janitor orphan selection (pure function) with a synthetic workspace root. Adapted from the source harness."""
import pytest

import janitor

ROOT = "C:/Workspace"
CFG = {"min_age_s": 3600, "idle_window_s": 600, "idle_cpu_s": 2.0}
NOW = 1_000_000.0
TEST_EXE = f"{ROOT}/cargo-target-ws/x86_64-pc-windows-gnu/debug/deps/app_lib-0123456789abcdef.exe"


@pytest.fixture(autouse=True)
def ownership():
    janitor.configure_ownership(ROOT, ["cargo-target-[^/]+/", "wt-[^/]+/.*?/target/"])
    yield
    janitor._OWNED = None  # re-derived from the installation settings on next use


def proc(path=TEST_EXE, age=7200, cpu=3.0):
    return {"path": path, "created": NOW - age, "cpu": cpu}


def obs(p, since_ago=900, cpu=None):
    return {"created": p["created"], "cpu": p["cpu"] if cpu is None else cpu, "since": NOW - since_ago}


def test_qualifying_orphan_is_selected():
    p = proc()
    assert janitor.select({10: p}, {10: 999}, {"10": obs(p)}, NOW, CFG) == [10]


def test_live_parent_protects():
    p, parent = proc(), proc(path="C:/x/worker.exe", age=9000)
    assert janitor.select({10: p, 20: parent}, {10: 20, 20: 1}, {"10": obs(p)}, NOW, CFG) == []


def test_reused_parent_pid_counts_as_orphan():
    p, younger = proc(age=7200), proc(path="C:/x/other.exe", age=60)
    assert janitor.select({10: p, 20: younger}, {10: 20, 20: 1}, {"10": obs(p)}, NOW, CFG) == [10]


def test_unowned_paths_never_selected():
    for path in ("C:/Program Files/Editor/Editor.exe", "C:/Users/someone/AppData/Local/InstalledApp/app.exe",
                 f"{ROOT}/release-staging/staged/App.exe",
                 f"{ROOT}/integration-checkout/tools/x.exe", "C:/Windows/System32/svchost.exe"):
        p = proc(path=path)
        assert janitor.select({10: p}, {10: 999}, {"10": obs(p)}, NOW, CFG) == [], path


def test_worktree_target_is_owned():
    p = proc(path=f"{ROOT}/wt-feature/desktop/src-tauri/target/debug/app.exe")
    assert janitor.select({10: p}, {10: 999}, {"10": obs(p)}, NOW, CFG) == [10]


def test_young_busy_or_unobserved_are_spared():
    young = proc(age=600)
    assert janitor.select({10: young}, {10: 999}, {"10": obs(young)}, NOW, CFG) == []
    busy = proc(cpu=50.0)
    assert janitor.select({10: busy}, {10: 999}, {"10": obs(busy, cpu=10.0)}, NOW, CFG) == []
    p = proc()
    assert janitor.select({10: p}, {10: 999}, {}, NOW, CFG) == []                       # first sighting
    assert janitor.select({10: p}, {10: 999}, {"10": obs(p, since_ago=120)}, NOW, CFG) == []  # window too short


def test_ownership_follows_configuration():
    janitor.configure_ownership("D:/Other", ["build-[^/]+/"])
    assert janitor.owned("D:/Other/build-1/x.exe")
    assert not janitor.owned(TEST_EXE)


def test_run_reports_once_and_never_terminates(tmp_path, monkeypatch):
    """One full pass over a faked process table: event once, build dir poisoned, no termination API used."""
    p = proc()
    monkeypatch.setattr(janitor, "snapshot", lambda: {10: 999})
    monkeypatch.setattr(janitor, "info", lambda pid: p if pid == 10 else None)
    monkeypatch.setattr(janitor.time, "time", lambda: NOW)
    state = tmp_path / "janitor.json"
    state.write_text('{"10": %s}' % __import__("json").dumps(obs(p)), encoding="utf-8")
    events = []
    janitor.run(state, CFG, lambda kind, task, **kw: events.append((kind, kw)))
    janitor.run(state, CFG, lambda kind, task, **kw: events.append((kind, kw)))
    assert [k for k, _ in events] == ["orphan_detected"]
    assert janitor.poisoned_dirs(state) == {"c:/workspace/cargo-target-ws"}
    assert not hasattr(janitor, "terminate")
