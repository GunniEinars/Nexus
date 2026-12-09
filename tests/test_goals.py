"""D53 (G1): persistent goals — owner commands, evidence-gated completion over real git ancestry, staleness,
lifecycle transitions. Stub workers only; no provider calls."""
from __future__ import annotations

import json

import pytest

import orch
import store as st
from conftest import git
from test_authority_commands import cmd

SQLITE = {"event_store": True, "project_id": "p-goal", "scheduler_authority": "sqlite"}


def store_of(e):
    return st.Store(e.state / "dcc.sqlite3", "p-goal")


def settle(e, ids):
    e.drive(lambda: all((store_of(e).get_command(i) or {}).get("state") in ("succeeded", "rejected", "failed") for i in ids))
    s = store_of(e)
    try:
        return {i: s.get_command(i) for i in ids}
    finally:
        s.close()


def goal(e, gid):
    s = store_of(e)
    try:
        return s.goal(gid)
    finally:
        s.close()


def test_goal_creation_is_validated_and_needs_evidence_criteria(make_env):
    e = make_env(extra=SQLITE)
    base = {"goal_id": "G-x", "title": "t", "outcome": "o", "level": "mission"}
    r = e.cli("command", "goal_create", "--args", '{"goal_id": "G-y", "title": "t", "outcome": "o", "level": "mission", '
              '"criteria": [{"kind": "agent_says_done", "spec": {}}]}', "--id", "c-goal-badkind")
    assert r.returncode != 0 and "unknown kind" in r.stdout + r.stderr                 # refused before the inbox
    r = e.cli("command", "goal_create", "--args", '{"goal_id": "G-z", "title": "t", "outcome": "o", "level": "mission", '
              '"criteria": [{"kind": "artifact", "spec": {"path": "../outside"}}]}')
    assert r.returncode != 0 and "relative spec.path" in r.stdout + r.stderr
    r = e.cli("command", "goal_create", "--args", '{"goal_id": "G-w", "title": "t", "outcome": "o", "level": "mission", '
              '"criteria": [{"kind": "owner_review", "spec": {"question": "ok?"}}], "limits": {"max_spend_usd": 5}}')
    assert r.returncode != 0 and "unknown limits" in r.stdout + r.stderr
    assert e.cli("command", "goal_complete", "--args", '{"goal": "G-x"}').returncode != 0  # no such command exists
    r, _ = cmd(e, "goal_create", {**base, "criteria": []}, cid="c-goal-nocrit2")
    assert r.returncode != 0 and "at least one criterion" in r.stdout + r.stderr


def test_completion_requires_verified_merge_and_owner_review_and_reopens_when_stale(make_env):
    e = make_env(extra=SQLITE)
    e.add(e.task("T1", "done"))
    e.drive(lambda: e.state_of("T1") == "WORKER_DONE")
    cmd(e, "goal_create", {"goal_id": "G-1", "title": "Area conversions", "outcome": "units.area exists and is tested",
                           "level": "mission", "criteria": [{"kind": "task_merged", "spec": {"task": "T1"}},
                                                            {"kind": "owner_review", "spec": {"question": "Accept?"}}],
                           "limits": {"max_continuations": 5}}, cid="c-g1-create")
    assert settle(e, ["c-g1-create"])["c-g1-create"]["state"] == "succeeded"
    g = goal(e, "G-1")
    assert g["state"] == "active" and [c["state"] for c in g["criteria"]] == ["pending", "pending"]
    # a worker's handback is a claim: WORKER_DONE satisfies nothing
    orch.tick(orch.config())
    assert goal(e, "G-1")["criteria"][0]["state"] == "pending"
    # the registry saying MERGED is not enough either: git ancestry must confirm it
    assert e.cli("set", "T1", "MERGED").returncode == 0
    orch.tick(orch.config())
    assert goal(e, "G-1")["criteria"][0]["state"] == "pending"
    branch = orch.load_tasks()["T1"]["branch"]
    git("merge", "-q", "--no-ff", "-m", "merge T1", branch, cwd=e.repo)
    orch.tick(orch.config())
    g = goal(e, "G-1")
    assert g["criteria"][0]["state"] == "satisfied" and "exit 0" in g["criteria"][0]["evidence"]["check"]
    assert g["state"] == "active"                                                       # owner review still open
    cmd(e, "goal_review", {"goal": "G-1", "criterion": "G-1.c2", "decision": "accept", "note": "looks right"}, cid="c-g1-rev")
    settle(e, ["c-g1-rev"])
    orch.tick(orch.config())
    g = goal(e, "G-1")
    assert g["state"] == "complete" and g["completed_utc"]
    s = store_of(e)
    try:
        done = [x for x in s.read_since(0, limit=2000) if x["kind"] == "goal.state" and x["payload"]["state"] == "complete"]
        assert len(done) == 1 and {d["kind"] for d in done[0]["payload"]["evidence"]} == {"task_merged", "owner_review"}
    finally:
        s.close()
    # the base moves back: the evidence no longer holds, so the goal is reopened (never silently stays complete)
    git("reset", "-q", "--hard", "HEAD~1", cwd=e.repo)
    orch.tick(orch.config())
    g = goal(e, "G-1")
    assert g["criteria"][0]["state"] == "stale" and g["state"] == "active"


def test_lifecycle_commands_and_hierarchy(make_env):
    e = make_env(extra=SQLITE)
    rv = {"kind": "owner_review", "spec": {"question": "ok?"}}
    cmd(e, "goal_create", {"goal_id": "P-1", "title": "Project", "outcome": "o", "level": "project", "criteria": [rv]}, cid="c-p1")
    cmd(e, "goal_create", {"goal_id": "M-1", "title": "Mission", "outcome": "o", "level": "mission", "parent": "P-1",
                           "criteria": [rv]}, cid="c-m1")
    cmd(e, "goal_create", {"goal_id": "X-1", "title": "Bad", "outcome": "o", "level": "project", "parent": "M-1",
                           "criteria": [rv]}, cid="c-x1")
    out = settle(e, ["c-p1", "c-m1", "c-x1"])
    assert out["c-p1"]["state"] == out["c-m1"]["state"] == "succeeded"
    assert out["c-x1"]["state"] == "rejected" and "cannot sit under" in out["c-x1"]["result"]["error"]
    cmd(e, "goal_review", {"goal": "P-1", "criterion": "P-1.c1", "decision": "accept"}, cid="c-p1-rev")
    settle(e, ["c-p1-rev"])
    orch.tick(orch.config())
    assert goal(e, "P-1")["state"] == "active"                    # its child mission is not complete yet
    cmd(e, "goal_pause", {"goal": "M-1", "reason": "later"}, cid="c-m1-pause")
    cmd(e, "goal_cancel", {"goal": "M-1"}, cid="c-m1-cancel")
    cmd(e, "goal_resume", {"goal": "M-1"}, cid="c-m1-resume")
    out = settle(e, ["c-m1-pause", "c-m1-cancel", "c-m1-resume"])
    assert out["c-m1-pause"]["state"] == "succeeded" and out["c-m1-cancel"]["state"] == "succeeded"
    assert out["c-m1-resume"]["state"] == "rejected"               # cancelled is final
    orch.tick(orch.config())
    assert goal(e, "P-1")["state"] == "complete"                  # child cancelled + own criterion satisfied
    cmd(e, "goal_edit", {"goal": "P-1", "version": 1, "title": "stale edit"}, cid="c-p1-edit")
    assert settle(e, ["c-p1-edit"])["c-p1-edit"]["state"] == "rejected"   # optimistic version check


def test_goals_read_endpoint_and_gateway_tiers(make_env, tmp_path):
    import gateway as gw
    import api
    e = make_env(extra=SQLITE)
    cmd(e, "goal_create", {"goal_id": "G-api", "title": "t", "outcome": "o", "level": "mission",
                           "criteria": [{"kind": "owner_review", "spec": {"question": "ok?"}}]}, cid="c-gapi")
    settle(e, ["c-gapi"])
    # the read model the API and gateway use (state dir layout of a registered project is not needed for the store read)
    s = store_of(e)
    try:
        assert s.goal("G-api")["criteria"][0]["kind"] == "owner_review"
    finally:
        s.close()
    assert gw.tier_of("goal_pause") == "standard" and gw.tier_of("goal_review") == "standard"
    assert gw.tier_of("goal_create") == "restricted" and gw.tier_of("goal_cancel") == "restricted"
    b = api.Backend(tmp_path / "nodata")
    import pytest
    with pytest.raises(KeyError):
        b.goals("nope")


def test_artifact_criterion_requires_the_committed_file_and_hash(make_env):
    import hashlib
    e = make_env(extra=SQLITE)
    content = b"area table\n"
    cmd(e, "goal_create", {"goal_id": "G-art", "title": "Docs", "outcome": "docs/area.md committed", "level": "mission",
                           "criteria": [{"kind": "artifact", "spec": {"path": "docs/area.md",
                                                                      "sha256": hashlib.sha256(content).hexdigest()}}]},
        cid="c-gart")
    settle(e, ["c-gart"])
    (e.repo / "docs").mkdir()
    (e.repo / "docs" / "area.md").write_bytes(content)          # on disk only: not evidence
    orch.tick(orch.config())
    assert goal(e, "G-art")["criteria"][0]["state"] == "pending"
    git("add", "docs/area.md", cwd=e.repo)
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "docs", cwd=e.repo)
    orch.tick(orch.config())
    g = goal(e, "G-art")
    assert g["criteria"][0]["state"] == "satisfied" and g["state"] == "complete"
    (e.repo / "docs" / "area.md").write_bytes(b"changed\n")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qam", "edit", cwd=e.repo)
    orch.tick(orch.config())
    g = goal(e, "G-art")
    assert g["criteria"][0]["state"] == "stale" and g["state"] == "active"     # hash no longer matches: reopened


def _continue_env(make_env, enabled):
    rt = {"auto_architect": True, "architect_stream_input": True, "goal_continuation": enabled,
          "goal_continue_cooldown_s": 0, "goal_no_progress_limit": 2}
    e = make_env(extra=SQLITE, runtime=rt)
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    cmd(e, "goal_create", {"goal_id": "G-c", "title": "Keep going", "outcome": "units.area exists", "level": "mission",
                           "criteria": [{"kind": "owner_review", "spec": {"question": "done?"}}]}, cid="c-gc")
    settle(e, ["c-gc"])
    return e


def _idle(e):
    import time
    end = time.time() + 30
    while time.time() < end and (e.state / "architect.lease").exists():
        time.sleep(0.2)
    for _ in range(3):
        orch.tick(orch.config())


def test_goal_continuation_is_off_by_default(make_env):
    e = _continue_env(make_env, False)
    _idle(e)
    assert not e.events("goal_continue")


def test_goal_continuation_wakes_the_principal_then_blocks_without_progress(make_env):
    import time
    e = _continue_env(make_env, True)
    end = time.time() + 60
    while time.time() < end and goal(e, "G-c")["state"] != "blocked":
        _idle(e)
    g = goal(e, "G-c")
    assert g["state"] == "blocked" and "no measurable progress" in g["blocked_reason"]
    conts = e.events("goal_continue")
    assert len(conts) == 2                                                        # exactly the no-progress limit
    acts = __import__("json").loads((e.state / "architect-activations.json").read_text(encoding="utf-8"))
    assert len(acts) == 2                       # exactly one activation per continuation (never a per-tick loop)
    _idle(e)
    assert len(e.events("goal_continue")) == 2                                    # blocked: no further prompting
    s = store_of(e)
    try:
        assert len(s.continuations("G-c")) == 2
    finally:
        s.close()


def test_goal_continuation_never_competes_with_work_in_flight(make_env):
    e = _continue_env(make_env, True)
    e.add(e.task("T9", "hang 5"))                                                 # bounded: exits by itself
    e.drive(lambda: e.state_of("T9") == "RUNNING")
    before = len(e.events("goal_continue"))
    for _ in range(3):
        orch.tick(orch.config())
    assert len(e.events("goal_continue")) == before                               # a worker is running
    e.wait_runners_gone()


def _verify_env(make_env, verifications):
    e = make_env(extra=SQLITE, runtime={"goal_verifications": verifications})
    return e


def _wait_criterion(e, gid, pred, timeout=40):
    import time
    end = time.time() + timeout
    while time.time() < end:
        orch.tick(orch.config())
        c = goal(e, gid)["criteria"][0]
        if pred(c):
            return c
        time.sleep(0.3)
    raise AssertionError(f"criterion never reached the expected state: {goal(e, gid)['criteria'][0]}")


def _vgoal(e, gid, name, extra_spec=None):
    cmd(e, "goal_create", {"goal_id": gid, "title": "verified", "outcome": "tests pass", "level": "mission",
                           "criteria": [{"kind": "verify_command", "spec": {"name": name, **(extra_spec or {})}}]},
        cid=f"c-{gid}")
    settle(e, [f"c-{gid}"])


def test_verification_runs_only_allow_listed_commands_and_passes_or_fails(make_env):
    import sys
    e = _verify_env(make_env, {"ok": {"argv": [sys.executable, "-c", "print('suite ok')"], "timeout_s": 30},
                               "bad": {"argv": [sys.executable, "-c", "import sys; sys.exit(3)"], "timeout_s": 30}})
    _vgoal(e, "V-ok", "ok")
    c = _wait_criterion(e, "V-ok", lambda c: c["state"] == "satisfied")
    assert c["evidence"]["exit_code"] == 0 and "suite ok" in c["evidence"]["output_tail"] and c["evidence"]["head_before"]
    assert goal(e, "V-ok")["state"] == "complete"
    _vgoal(e, "V-bad", "bad")
    c = _wait_criterion(e, "V-bad", lambda c: c["state"] == "failed")
    assert c["evidence"]["exit_code"] == 3
    # a goal can only NAME an owner-approved verification; a smuggled argv is ignored
    _vgoal(e, "V-evil", "not-listed", {"argv": [sys.executable, "-c", "open('pwned','w')"]})
    c = _wait_criterion(e, "V-evil", lambda c: c["state"] == "failed")
    assert "allow-list" in c["evidence"]["check"] and not (e.repo / "pwned").exists()
    e.wait_runners_gone()


def test_verification_is_bounded_cancellable_and_reruns_when_the_base_moves(make_env):
    import json
    import sys
    import time
    e = _verify_env(make_env, {"slow": {"argv": [sys.executable, "-c", "import time; time.sleep(60)"], "timeout_s": 2},
                               "long": {"argv": [sys.executable, "-c", "import time; time.sleep(60)"], "timeout_s": 120},
                               "ok": {"argv": [sys.executable, "-c", "print(1)"], "timeout_s": 30}})
    t0 = time.time()
    _vgoal(e, "V-slow", "slow")
    c = _wait_criterion(e, "V-slow", lambda c: c["state"] == "failed")
    assert "timed out" in c["evidence"]["ended_by"] and time.time() - t0 < 30        # resource-bounded
    _vgoal(e, "V-long", "long")
    rec = e.state / "verify" / "V-long.c1.json"
    end = time.time() + 20
    while time.time() < end and not (rec.exists() and json.loads(rec.read_text(encoding="utf-8")).get("state") == "running"):
        orch.tick(orch.config())
        time.sleep(0.2)
    cmd(e, "goal_pause", {"goal": "V-long", "reason": "owner"}, cid="c-vlong-pause")
    out = settle(e, ["c-vlong-pause"])
    assert out["c-vlong-pause"]["result"]["verifications_cancelled"] == 1
    end = time.time() + 60  # D109: honest margin; a loaded gate (30 min suite) took over 20 s to finish the cancel
    while time.time() < end and json.loads(rec.read_text(encoding="utf-8")).get("state") != "done":
        time.sleep(0.2)
    assert "cancelled" in json.loads(rec.read_text(encoding="utf-8"))["ended_by"]     # cancellable through the owned job
    _vgoal(e, "V-ok2", "ok")
    c = _wait_criterion(e, "V-ok2", lambda c: c["state"] == "satisfied")
    first_head = c["evidence"]["head_before"]
    (e.repo / "new.txt").write_text("x", encoding="utf-8")
    git("add", "new.txt", cwd=e.repo)
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "move base", cwd=e.repo)
    c = _wait_criterion(e, "V-ok2", lambda c: c["state"] == "satisfied" and c["evidence"]["head_before"] != first_head)
    assert c["evidence"]["head_before"] != first_head                                   # re-verified on the new base
    e.wait_runners_gone()



@pytest.mark.needs_medium
def test_verification_runs_at_low_under_restricted_workers(make_env, tmp_path):
    """D81: under restricted-workers a verification command (which runs agent-written code) executes at Low integrity
    in a fresh clone of the base head; its write into the trusted checkout is denied; pass and fail still decide the
    criterion (D26)."""
    import sys
    probe = ("import os, subprocess, sys\n"
             "w = os.path.join(os.environ.get('SystemRoot', 'C:' + chr(92) + 'Windows'), 'System32', 'whoami.exe')\n"
             "g = subprocess.run([w, '/groups'], capture_output=True, text=True).stdout\n"
             "print('INTEGRITY', 'LOW' if 'Low Mandatory Level' in g else 'NOT-LOW', "
             "'README' if os.path.exists('README.md') else 'NO-README')\n"
             "try:\n"
             "    open(sys.argv[1], 'w').write('x'); print('TRUSTED-WRITE-OK')\n"
             "except OSError: print('TRUSTED-WRITE-DENIED')\n")
    e = make_env(extra=SQLITE, runtime={
        "security_profile": "restricted-workers", "agents_root": str(tmp_path / "agents"),
        "msys_dlls": [str(tmp_path / "fake-git" / "usr" / "bin" / "msys-2.0.dll")],
        "goal_verifications": {
            "probe": {"argv": [sys.executable, "-c", probe, str(e_repo_target := tmp_path / "placeholder")],
                      "timeout_s": 60},
            "bad": {"argv": [sys.executable, "-c", "import sys; sys.exit(3)"], "timeout_s": 60}}})
    # point the write probe at the trusted checkout (the env's repo) now that it exists
    cfgp = e.config_file
    import json as _j
    data = _j.loads(cfgp.read_text(encoding="utf-8"))
    data["runtime"]["goal_verifications"]["probe"]["argv"][-1] = str(e.repo / "pwned-by-verify.txt")
    cfgp.write_text(_j.dumps(data), encoding="utf-8")
    orch.configure(cfgp)
    _vgoal(e, "V-low", "probe")
    c = _wait_criterion(e, "V-low", lambda c: c["state"] in ("satisfied", "failed"), timeout=90)
    out = c["evidence"]["output_tail"]
    assert c["state"] == "satisfied", c.get("evidence", {}).get("output_tail")
    assert "INTEGRITY LOW" in out and "README" in out and "TRUSTED-WRITE-DENIED" in out, out
    assert not (e.repo / "pwned-by-verify.txt").exists()
    _vgoal(e, "V-low-bad", "bad")
    c = _wait_criterion(e, "V-low-bad", lambda c: c["state"] == "failed", timeout=90)
    assert c["evidence"]["exit_code"] == 3
    e.wait_runners_gone()



def test_gl7_goals_survive_restart_and_reach_every_activation_brief(make_env, tmp_path):
    """GL7 / D87: a goal (with its mandate link) persists across a supervisor reconfigure (recovery) and appears in
    the principal prompt of any activation, also one without owner messages (session renewal/compaction)."""
    e = make_env(extra=SQLITE)
    cmd(e, "goal_create", {"goal_id": "G-durable", "title": "durable goal", "outcome": "survives", "level": "mission",
                           "mandate": "PERSIST", "criteria": [{"kind": "task_merged", "spec": {"task": "Z9"}}]},
        cid="c-gl7")
    settle(e, ["c-gl7"])
    orch.configure(e.config_file)                                       # a fresh supervisor process configuration
    brief = orch.goal_brief()
    assert "G-durable" in brief and "mandate PERSIST" in brief and "0/1 criteria met" in brief and "Z9" in brief
    base = tmp_path / "base.md"
    base.write_text("BASE PROMPT", encoding="utf-8")
    composed, ids = orch.compose_principal_prompt(base, [], tmp_path / "a.jsonl")
    text = composed.read_text(encoding="utf-8")
    assert text.startswith("BASE PROMPT") and "G-durable" in text and ids == []
    r, _ = cmd(e, "goal_create", {"goal_id": "G-bad", "title": "x", "outcome": "y", "level": "mission",
                                  "mandate": "not a mandate", "criteria": [{"kind": "task_merged", "spec": {"task": "Z8"}}]},
               cid="c-gl7-bad")
    if r.returncode == 0:                                                # accepted into the inbox: must be rejected
        settle(e, ["c-gl7-bad"])
        assert store_of(e).get_command("c-gl7-bad")["state"] == "rejected"
    else:
        assert "mandate" in (r.stdout + r.stderr)                       # refused at submission



def test_goal_refuses_task_merged_criteria_on_already_merged_tasks(make_env):
    """D88: a task_merged criterion naming a task merged BEFORE the goal existed would be satisfied by old evidence
    (live finding: id collision). It is refused; a task that is merely in progress remains allowed (D26)."""
    e = make_env(extra=SQLITE)
    e.add(e.task("OLD1", "done"), e.task("NEW1", "done"))
    e.drive(lambda: e.state_of("OLD1") == "WORKER_DONE" and e.state_of("NEW1") == "WORKER_DONE")
    assert e.cli("set", "OLD1", "MERGED").returncode == 0
    cmd(e, "goal_create", {"goal_id": "G-old", "title": "t", "outcome": "o", "level": "mission",
                           "criteria": [{"kind": "task_merged", "spec": {"task": "OLD1"}}]}, cid="c-old")
    cmd(e, "goal_create", {"goal_id": "G-new", "title": "t", "outcome": "o", "level": "mission",
                           "criteria": [{"kind": "task_merged", "spec": {"task": "NEW1"}}]}, cid="c-new")
    settle(e, ["c-old", "c-new"])
    s = store_of(e)
    try:
        old, new = s.get_command("c-old"), s.get_command("c-new")
    finally:
        s.close()
    assert old["state"] == "rejected" and "merged before this goal" in json.dumps(old["result"])
    assert new["state"] == "succeeded"
    e.wait_runners_gone()
