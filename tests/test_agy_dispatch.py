"""D92 (AUTH8 §1): Antigravity dispatch through the real supervisor path with a stub `agy` (no network, no quota).

Legitimate path: an authorized project dispatches a task with `harness: agy`; the gate checks quota and the personal
route without inference; the run uses the verified argv (stream-json, useG1Credits:false per session, no forbidden
flag), a child environment without Gemini/ADC variables, a done file collected from the workspace; events are
ingested as provider `agy`. Refusals: project not authorized, a non-agy model, exhausted quota, a Cloud quota project,
a non-personal route, an unverifiable usage output — each fails the dispatch with the reason and starts nothing."""
import json
import sys

import pytest

import orch
from conftest import STUBS
from test_authority_commands import SQLITE

AGY = [sys.executable, str(STUBS / "stub_agy.py")]


def env_for(make_env, tmp_path, allowed=("deepseek", "stub", "antigravity")):
    rec = tmp_path / "agy-record.json"
    e = make_env(runtime={"allowed_worker_providers": list(allowed), "agy_command": AGY,
                          "worker_env_allow": ["STUB_AGY_RECORD"],
                          "agy_task_allowlist": ["AG1", "AG2", "AG3", "AG4", "AG5", "AGR"],
                          "agy_mode0_allowed": True}, extra=SQLITE)   # D122: the owner's explicit opt-in
    return e, rec


def agy_task(e, tid, model="gemini-4-hydrogen-medium"):
    return e.task(tid, "done", harness="agy", model=model)


def test_agy_task_dispatches_with_the_verified_route_and_is_ingested(make_env, tmp_path, monkeypatch):
    e, rec = env_for(make_env, tmp_path)
    monkeypatch.setenv("STUB_AGY_RECORD", str(rec))
    monkeypatch.setenv("GEMINI_API_KEY", "must-not-pass")
    monkeypatch.setenv("AGY_ADC_AUTH", "true")
    e.add(agy_task(e, "AG1"))
    e.drive(lambda: e.state_of("AG1") == "WORKER_DONE", timeout=60)
    r = json.loads(rec.read_text(encoding="utf-8"))
    argv = r["argv"]
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert json.loads(argv[argv.index("--settings") + 1]) == {"useG1Credits": False}
    assert argv[argv.index("--model") + 1] == "gemini-4-hydrogen-medium"
    assert not any(a.startswith(("--dangerously", "--remote")) for a in argv)
    assert "GEMINI_API_KEY" not in r["env"] and "AGY_ADC_AUTH" not in r["env"]
    assert "AGY_CLI_DISABLE_AUTO_UPDATE" in r["env"]
    t = e.tasks()["AG1"]
    assert t["agy_gate"]["usage"].startswith("Gemini Models")
    assert "email" not in json.dumps(t["agy_gate"])                       # the account is never stored
    assert not (__import__("pathlib").Path(t["worktree"]) / orch.AGY_DONE_NAME).exists()   # collected, not left behind
    st = orch.event_store()
    evs = [r for r in st.read_since(0, limit=5000) if r.get("task_id") == "AG1"]
    assert any(r.get("provider") == "agy" and r.get("source") == "agy" for r in evs),         sorted({(r.get("source"), r.get("provider")) for r in evs})


@pytest.mark.parametrize("env_over,expect", [
    ({"STUB_AGY_REMAINING": "0"}, "entitlement_exhausted"),
    ({"STUB_AGY_PROJECT": "my-cloud-project"}, "cloud_project_route"),
    ({"STUB_AGY_AUTH": "business"}, "non_personal_route"),
    ({"STUB_AGY_USAGE_RC": "1"}, "entitlement_unverified"),
])
def test_agy_gate_refuses_and_starts_nothing(make_env, tmp_path, monkeypatch, env_over, expect):
    e, rec = env_for(make_env, tmp_path)
    monkeypatch.setenv("STUB_AGY_RECORD", str(rec))
    for k, v in env_over.items():
        monkeypatch.setenv(k, v)
    e.add(agy_task(e, "AG2"))
    e.drive(lambda: e.state_of("AG2") == "DISPATCH_FAILED", timeout=30)
    assert any(expect in str(h) for h in e.tasks()["AG2"].get("history", []))
    assert not rec.exists()                                                # no agy run started


def test_agy_needs_project_authorization_and_an_agy_model(make_env, tmp_path, monkeypatch):
    e, rec = env_for(make_env, tmp_path, allowed=("deepseek", "stub"))
    monkeypatch.setenv("STUB_AGY_RECORD", str(rec))
    e.add(agy_task(e, "AG3"))
    e.drive(lambda: e.state_of("AG3") == "DISPATCH_FAILED", timeout=30)
    assert any("antigravity" in str(h) for h in e.tasks()["AG3"].get("history", []))
    e2 = make_env(runtime={"allowed_worker_providers": ["deepseek", "stub", "antigravity"], "agy_command": AGY,
                           "agy_task_allowlist": ["AG4"]}, extra=SQLITE, sub="b")
    rec2 = tmp_path / "agy-record-b.json"
    e2.add(agy_task(e2, "AG4", model="deepseek/deepseek-flash"))
    e2.drive(lambda: e2.state_of("AG4") == "DISPATCH_FAILED", timeout=30)
    assert not rec.exists() and not rec2.exists()


def test_unknown_harness_is_refused(make_env, tmp_path):
    e, _ = env_for(make_env, tmp_path)
    e.add(e.task("AG5", "done", harness="pi", model="x"))  # pi is not integrated for dispatch (codex is, D96)
    e.drive(lambda: e.state_of("AG5") == "DISPATCH_FAILED", timeout=30)
    assert any("not integrated" in str(h) for h in e.tasks()["AG5"].get("history", []))


def test_agy_prompt_points_the_done_file_into_the_workspace(make_env, tmp_path):
    e, _ = env_for(make_env, tmp_path)
    done = orch.DONE / "AGX.json"
    text = f"2. Write the completion file `{done.as_posix()}` (JSON)\nor {done}\n"
    out = orch.agy_prompt(text, "AGX", tmp_path / "wt")
    assert done.as_posix() not in out and str(done) not in out
    assert out.count((tmp_path / "wt" / orch.AGY_DONE_NAME).as_posix()) == 2


def test_agy_task_must_be_on_the_owners_allowlist(make_env, tmp_path, monkeypatch):
    """D94: even with the provider allowed for the project, only owner-listed assignments run on agy."""
    e, rec = env_for(make_env, tmp_path)
    monkeypatch.setenv("STUB_AGY_RECORD", str(rec))
    e.add(agy_task(e, "AGX"))                                  # not on agy_task_allowlist
    e.drive(lambda: e.state_of("AGX") == "DISPATCH_FAILED", timeout=30)
    assert any("not_authorized_for_task" in str(h) for h in e.tasks()["AGX"].get("history", []))
    assert not rec.exists()


def test_agy_quota_reserve_refuses_below_the_reserve_and_allows_above(make_env, tmp_path, monkeypatch):
    """D94: default reserve 50% of the included weekly quota."""
    e, rec = env_for(make_env, tmp_path)
    monkeypatch.setenv("STUB_AGY_RECORD", str(rec))
    monkeypatch.setenv("STUB_AGY_REMAINING", "40")
    e.add(agy_task(e, "AGR"))
    e.drive(lambda: e.state_of("AGR") == "DISPATCH_FAILED", timeout=30)
    assert any("quota_reserve" in str(h) for h in e.tasks()["AGR"].get("history", []))
    assert not rec.exists()
    monkeypatch.setenv("STUB_AGY_REMAINING", "76")              # above the reserve: the legitimate path
    assert orch.agy_gate(orch.config(), "AGR")["usage"].startswith("Gemini Models")



def test_agy_is_refused_at_medium_without_the_owners_explicit_opt_in(make_env, tmp_path):
    """D122 (PERMIT, R18A R5): Antigravity has no NEXUS filesystem boundary at Medium; without restricted-workers or
    the owner-authority key `agy_mode0_allowed`, an authorized agy task is refused before anything starts."""
    e = make_env(runtime={"allowed_worker_providers": ["deepseek", "stub", "antigravity"], "agy_command": AGY,
                          "agy_task_allowlist": ["AGM"]}, extra=SQLITE)
    e.add(agy_task(e, "AGM"))
    e.drive(lambda: e.state_of("AGM") not in ("READY",))
    t = e.tasks()["AGM"]
    assert t["state"] != "RUNNING" and "agy_requires_restricted_workers" in json.dumps(t)
    assert "agy_mode0_allowed" in orch.OWNER_AUTHORITY_KEYS            # a principal or worker cannot set it
