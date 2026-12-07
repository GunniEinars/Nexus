"""D107 (MORN §22): conversation checkpoints wired end to end — store v5, the owner command executed by the supervisor,
the transcript locator from `transcripts.locate` (never read), and the API list. Synthetic homes only."""
import json
import subprocess

import pytest

import orch
import store as st
from conftest import git
from test_authority_commands import SQLITE, cmd

GIT_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def settle(e, ids):
    e.drive(lambda: all((orch.event_store().get_command(i) or {}).get("state") in ("succeeded", "rejected", "failed")
                        for i in ids))
    return {i: orch.event_store().get_command(i) for i in ids}


@pytest.fixture
def kilo_task(make_env, tmp_path, monkeypatch):
    e = make_env(extra=SQLITE)
    home = tmp_path / "home"
    (home / ".local" / "share" / "kilo").mkdir(parents=True)
    (home / ".local" / "share" / "kilo" / "kilo.db").write_bytes(b"synthetic-not-a-database")
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    wt = tmp_path / "wt"
    wt.mkdir()
    git("init", "-q", "-b", "main", str(wt))
    (wt / "a.txt").write_text("a\n")
    git("add", "a.txt", cwd=wt)
    git(*GIT_ID, "commit", "-q", "-m", "a", cwd=wt)
    e.add(e.task("K1", "done", state="HOLD"))
    with orch.StateLock():
        tasks = orch.load_tasks()
        tasks["K1"].update(state="WORKER_DONE", session_id="ses_synthetic123", worktree=str(wt), attempts=1)
        orch.save_tasks(tasks)
    monkeypatch.setattr(orch, "worker_provider", lambda t=None: "kilo")
    return e, wt


def test_store_migrates_to_v5_with_the_checkpoint_tables(make_env):
    e = make_env(extra=SQLITE)
    s = orch.event_store()
    assert s.version() == st.SCHEMA_VERSION == 6  # D121: v6 widens checkpoint operation kinds
    names = {r[0] for r in s.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"checkpoints", "checkpoint_criteria", "checkpoint_operations", "checkpoint_commands"} <= names


def test_owner_creates_a_checkpoint_of_a_kilo_task_and_the_api_lists_it(kilo_task):
    e, wt = kilo_task
    _, out = cmd(e, "checkpoint_create", {"task": "K1", "label": "before refactor"}, cid="ck-1")
    res = settle(e, ["ck-1"])["ck-1"]
    assert res["state"] == "succeeded", res.get("result")
    cid = res["result"]["checkpoint_id"]
    row = orch.event_store().db.execute("SELECT task_id, harness, session_id, label, state FROM checkpoints").fetchone()
    assert tuple(row) == ("K1", "kilo", "ses_synthetic123", "before refactor", "valid")
    assert cid.startswith("CKPT-") and e.events("checkpoint_created", "K1")
    assert (wt / "a.txt").read_text() == "a\n"                              # nothing in the worktree changed


@pytest.mark.parametrize("setup,code", [
    ("dirty", "dirty_worktree"),
    ("nosession", "transcript_unavailable"),
    ("running", "run_active"),
    ("stub", "harness_unsupported"),
])
def test_refusals_carry_their_codes_and_create_nothing(kilo_task, monkeypatch, setup, code):
    e, wt = kilo_task
    with orch.StateLock():
        tasks = orch.load_tasks()
        if setup == "nosession":
            tasks["K1"].pop("session_id")
        if setup == "running":
            tasks["K1"].update(state="RUNNING", runner_pid=0, run_record=str(wt.parent / "none.json"))
        orch.save_tasks(tasks)
    if setup == "dirty":
        (wt / "a.txt").write_text("changed\n")
    if setup == "stub":
        monkeypatch.setattr(orch, "worker_provider", lambda t=None: "stub")
    _, _ = cmd(e, "checkpoint_create", {"task": "K1"}, cid=f"ck-{setup}")
    res = settle(e, [f"ck-{setup}"])[f"ck-{setup}"]
    assert res["state"] == "rejected" and res["result"]["code"] == code, res
    assert orch.event_store().db.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0] == 0


def test_api_lists_checkpoints_with_support_and_queues_creation_without_a_supervisor(tmp_path, monkeypatch):
    from test_api import get, served  # noqa: F401 - reuse the API fixture's helpers
    import api
    import http.client
    import threading
    import dcc
    from test_dcc import make_repo
    root = tmp_path / "data"
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    monkeypatch.delenv("ADCC_TASK_ID", raising=False)
    monkeypatch.delenv("ADCC_ROLE", raising=False)
    repo = make_repo(tmp_path / "repo")
    dcc.main(["project", "init", "--id", "proj", "--repo", str(repo), "--worker-model", "m/x",
              "--architect-model", "a", "--worker-command", "w.exe", "--architect-command", "a.exe"])
    st.Store(root / "projects" / "proj" / "state" / "dcc.sqlite3", "proj").close()
    srv = api.ApiServer(root, 0, token="tok-ck")
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    th.start()
    try:
        code, body, _ = get(srv, "/v1/projects/proj/checkpoints", token="tok-ck")
        assert code == 200 and body["checkpoints"] == [] and body["support"]["kilo"] == "partial"
        assert body["support"]["codex"] == "unsupported"
        conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
        conn.request("POST", "/v1/projects/proj/checkpoints", body=json.dumps({"task": "T1", "label": "x"}),
                     headers={"Host": f"127.0.0.1:{srv.server_address[1]}", "Authorization": "Bearer tok-ck",
                              "Content-Type": "application/json"})
        r = conn.getresponse()
        out = json.loads(r.read())
        assert r.status == 202 and out["state"] == "queued" and out["command_id"].startswith("ckpt-")
    finally:
        srv.stopping.set()
        srv.shutdown()
        srv.server_close()


# ------------------------------------------------------------------------------- D121: resume and worktree restore
def _checkpoint(e, cid="ck-r"):
    _, _ = cmd(e, "checkpoint_create", {"task": "K1", "label": "anchor"}, cid=cid)
    res = settle(e, [cid])[cid]
    assert res["state"] == "succeeded", res.get("result")
    return res["result"]["checkpoint_id"]


def test_owner_resumes_a_checkpoint_as_a_new_attempt_with_the_instruction(kilo_task):
    e, wt = kilo_task
    ck = _checkpoint(e)
    _, _ = cmd(e, "checkpoint_resume", {"checkpoint": ck, "prompt": "Continue: add the edge-case test."}, cid="rs-1")
    res = settle(e, ["rs-1"])["rs-1"]
    assert res["state"] == "succeeded", res.get("result")
    t = orch.load_tasks()["K1"]
    assert t["state"] in ("CONTINUE", "RUNNING", "WORKER_DONE") and t["session_id"] == "ses_synthetic123"
    ops = orch.event_store().db.execute("SELECT kind, result FROM checkpoint_operations").fetchall()
    assert [tuple(r) for r in ops] == [("resume", "succeeded")]
    assert e.events("checkpoint_resumed", "K1")


def test_resume_is_refused_without_an_instruction_or_after_the_worktree_moved(kilo_task):
    e, wt = kilo_task
    ck = _checkpoint(e)
    _, _ = cmd(e, "checkpoint_resume", {"checkpoint": ck, "prompt": "   "}, cid="rs-empty")
    res = settle(e, ["rs-empty"])["rs-empty"]
    assert res["state"] == "rejected" and res["result"]["code"] == "prompt_required"
    (wt / "b.txt").write_text("b\n")
    git("add", "b.txt", cwd=wt)
    git(*GIT_ID, "commit", "-q", "-m", "b", cwd=wt)
    _, _ = cmd(e, "checkpoint_resume", {"checkpoint": ck, "prompt": "go on"}, cid="rs-moved")
    res = settle(e, ["rs-moved"])["rs-moved"]
    assert res["state"] == "rejected" and res["result"]["code"] == "worktree_moved"
    assert orch.load_tasks()["K1"]["state"] == "WORKER_DONE"


def test_worktree_restore_needs_the_discard_acknowledgement_and_keeps_a_rescue_ref(kilo_task):
    e, wt = kilo_task
    ck = _checkpoint(e)
    anchor = git("rev-parse", "HEAD", cwd=wt).strip()
    (wt / "c.txt").write_text("c\n")
    git("add", "c.txt", cwd=wt)
    git(*GIT_ID, "commit", "-q", "-m", "c", cwd=wt)
    moved = git("rev-parse", "HEAD", cwd=wt).strip()
    (wt / "a.txt").write_text("dirty\n")                                   # uncommitted work to rescue
    _, _ = cmd(e, "checkpoint_worktree_restore", {"checkpoint": ck, "confirm": True,
                                                  "discard_worktree_changes": False}, cid="wr-no")
    res = settle(e, ["wr-no"])["wr-no"]
    assert res["state"] == "rejected" and res["result"]["code"] == "discard_unconfirmed"
    assert git("rev-parse", "HEAD", cwd=wt).strip() == moved                # nothing changed
    _, _ = cmd(e, "checkpoint_worktree_restore", {"checkpoint": ck, "confirm": True,
                                                  "discard_worktree_changes": True, "reason": "bad direction"},
               cid="wr-yes")
    res = settle(e, ["wr-yes"])["wr-yes"]
    assert res["state"] == "succeeded", res.get("result")
    assert git("rev-parse", "HEAD", cwd=wt).strip() == anchor
    ref = res["result"]["rescue_ref"]
    rescued = git("rev-parse", ref, cwd=wt).strip()
    assert git("show", f"{rescued}:a.txt", cwd=wt) == "dirty\n"            # the dirty state is recoverable
    assert e.events("checkpoint_worktree_restored", "K1")
