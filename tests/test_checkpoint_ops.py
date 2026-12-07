"""Checkpoint operations (R19A; docs/research/checkpoint-restore.md §5).

Separate resume, fork and destructive worktree restore: schema v6 as data, the new refusal codes, validators/plans
and the ``checkpoint_operations`` recorder.  Disposable git repositories and a stub argv builder only; the injected
``git(argv, cwd)`` callable is a real git on a temporary repository.  No provider, network, install or supervisor
state is used.  Every legitimate path has its refusals (D26).
"""
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess

import pytest

import checkpoints as cp

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "checkpoints" / "session.jsonl"
GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
NOW = "2026-12-06T10:00:00Z"
LATER = "2026-12-06T11:00:00Z"


# ----------------------------------------------------------------------------------------------- fixtures
def real_git(argv, cwd):
    """The injected runner: a small real-git wrapper on a disposable repository."""
    proc = subprocess.run(["git", *GIT_ID, *argv], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git {' '.join(argv)} failed")
    return proc.stdout


def git_head(repo):
    return real_git(["rev-parse", "HEAD"], str(repo)).strip()


def git_tree(repo):
    return real_git(["rev-parse", "HEAD^{tree}"], str(repo)).strip()


def ref_tree(repo, ref):
    return real_git(["rev-parse", f"{ref}^{{tree}}"], str(repo)).strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    real_git(["init", "-q", "-b", "main", str(root)], str(tmp_path))
    (root / "README.md").write_text("synthetic repository\n", encoding="utf-8")
    real_git(["add", "README.md"], str(root))
    real_git(["commit", "-q", "-m", "initial"], str(root))
    return root


@pytest.fixture
def transcript(tmp_path):
    path = tmp_path / "session.jsonl"
    shutil.copyfile(FIXTURE, path)
    return path


@pytest.fixture
def conn():
    db = sqlite3.connect(":memory:")
    db.executescript(cp.SCHEMA_V5_DDL)
    db.executescript(cp.SCHEMA_V6_DDL)
    yield db
    db.close()


def make(conn, repo, transcript, **over):
    options = dict(
        command_id="cmd-1", project="p1", task="TASK-1", harness="claude-code",
        provider_session_id="sess-1", repo_path=str(repo), last_event_seq=10,
        transcript_path=str(transcript), label="before refactor", git=real_git,
        harness_version="2.1.336", now=NOW,
    )
    options.update(over)
    return cp.create_anchor(conn, **options)


def principal(conn, repo, transcript, **over):
    return make(conn, repo, transcript, command_id="cmd-p", task=None, scope="principal",
                provider_session_id="arch-1", **over)


def kilo(conn, repo, transcript, **over):
    return make(conn, repo, transcript, command_id="cmd-k", harness="kilo", harness_version="7.8.40",
                provider_session_id="ses_kilo", **over)


def live_state(record, **over):
    locator = record["transcript"]["locator"]
    state = dict(
        project=record["project_id"], git=real_git, current_event_seq=record["last_event_seq"],
        transcript={"exists": True, "size": locator["size"], "mtime_ns": locator["mtime_ns"]},
        harness_version=record["harness_version"], run_active=False, task_state="ACCEPTED",
        provider_session_id=record["session_id"],
    )
    state.update(over)
    return cp.LiveState(**state)


def fork_live(record, **over):
    values = dict(target_worktree=str(pathlib.Path(record["git"]["worktree"]).parent / "new-worktree"))
    values.update(over)
    return live_state(record, **values)


def refuse(code, fn, *args, **kwargs):
    with pytest.raises(cp.CheckpointRefused) as caught:
        fn(*args, **kwargs)
    assert caught.value.code == code, caught.value.detail
    return caught.value


def harness_argv(*, harness, session_id, cwd=None, prompt=None, fork=False, snapshot_path=None):
    """A stub ArgvBuilder that mirrors the documented shapes (``kilo run -s`` / ``claude -p --resume``)."""
    if harness == "kilo":
        argv = ["kilo", "run", "-s", session_id]
        if fork:
            argv.append("--fork")
        if cwd:
            argv += ["--dir", cwd]
        if prompt is not None:
            argv.append(prompt)
        return argv
    argv = ["claude", "-p", "--resume", snapshot_path or session_id]
    if fork:
        argv.append("--fork-session")
    if prompt is not None:
        argv.append(prompt)
    return argv


class BuilderSpy:
    def __init__(self):
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(dict(kwargs))
        return harness_argv(**kwargs)


def operation_count(conn):
    return conn.execute("SELECT COUNT(*) FROM checkpoint_operations").fetchone()[0]


# ----------------------------------------------------------------------------------------------- schema v6
CHECKPOINT_ROW = (
    "INSERT INTO checkpoints (checkpoint_id, project_id, scope, harness, harness_version, version_source, surface, "
    "session_id, transcript_json, git_json, state, reason, created_by, created_utc, last_event_seq, dedupe_key, "
    "version) VALUES ('CKPT-legacy', 'p1', 'worker', 'kilo', '7.8.40', 'unknown', 'headless-cli', 'sess', '{}', "
    "'{}', 'valid', 'legacy', 'cli', '2026-12-06T10:00:00Z', 0, 'legacy', 1)"
)

OPERATION_ROW = (
    "INSERT INTO checkpoint_operations (operation_id, command_id, checkpoint_id, kind, result, detail_json, "
    "created_by, created_utc) VALUES (?, ?, 'CKPT-legacy', ?, 'succeeded', NULL, 'cli', ?)"
)


def test_schema_v6_rebuilds_operations_and_keeps_legacy_rows(tmp_path):
    db = sqlite3.connect(str(tmp_path / "checkpoints.db"))
    try:
        db.executescript(cp.SCHEMA_V5_DDL)
        db.execute(CHECKPOINT_ROW)
        db.execute(OPERATION_ROW, ("OP-legacy", "cmd-legacy", "restore", "2026-12-06T09:00:00Z"))

        db.executescript(cp.SCHEMA_V6_DDL)

        legacy = db.execute("SELECT operation_id, command_id, kind FROM checkpoint_operations").fetchall()
        assert legacy == [("OP-legacy", "cmd-legacy", "restore")]
        for i, kind in enumerate(("resume", "fork", "worktree_restore")):
            db.execute(OPERATION_ROW, (f"OP-{i}", f"cmd-{i}", kind, "2026-12-06T09:00:00Z"))
        kinds = {row[0] for row in db.execute("SELECT kind FROM checkpoint_operations")}
        assert kinds == {"restore", "resume", "fork", "worktree_restore"}
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(OPERATION_ROW, ("OP-bad", "cmd-bad", "bogus", "2026-12-06T09:00:00Z"))
        indexes = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "checkpoint_operations_checkpoint" in indexes
        assert db.execute("SELECT 1 FROM sqlite_master WHERE name='checkpoint_operations_v6'").fetchone() is None
    finally:
        db.close()


def test_new_refusal_codes_are_declared_once():
    assert cp.DISCARD_UNCONFIRMED == "discard_unconfirmed"
    assert cp.RESCUE_REF_FAILED == "rescue_ref_failed"
    assert cp.DISCARD_UNCONFIRMED in cp.REFUSAL_CODES and cp.RESCUE_REF_FAILED in cp.REFUSAL_CODES
    codes = [value for name, value in vars(cp).items()
             if name.isupper() and isinstance(value, str) and value in cp.REFUSAL_CODES]
    assert set(codes) == cp.REFUSAL_CODES
    assert len(codes) == len(set(codes))


# ----------------------------------------------------------------------------------------------- resume
def test_resume_legitimate_path_and_no_fork(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record), prompt="continue") is None
    spy = BuilderSpy()
    argv = cp.plan_resume(conn, record["checkpoint_id"], builder=spy, prompt="continue")
    assert argv == ["claude", "-p", "--resume", "sess-1", "continue"]
    assert spy.calls[0]["fork"] is False and spy.calls[0]["snapshot_path"] is None
    assert spy.calls[0]["cwd"] == str(repo)


def test_resume_kilo_argvs_resume_the_recorded_session(conn, repo, transcript):
    record = kilo(conn, repo, transcript)
    argv = cp.plan_resume(conn, record["checkpoint_id"], builder=harness_argv, prompt="go")
    assert argv == ["kilo", "run", "-s", "ses_kilo", "--dir", str(repo), "go"]
    assert "--fork" not in argv


def test_plan_resume_never_forks_even_with_a_snapshot(conn, repo, transcript):
    record = make(conn, repo, transcript)
    conn.execute("UPDATE checkpoints SET snapshot_json=? WHERE checkpoint_id=?",
                 (json.dumps({"path": str(transcript)}), record["checkpoint_id"]))
    spy = BuilderSpy()
    cp.plan_resume(conn, record["checkpoint_id"], builder=spy, prompt="continue")
    assert spy.calls[0]["fork"] is False and spy.calls[0]["snapshot_path"] is None
    # The deprecated planner keeps the pre-R19A snapshot-fork shape for existing callers.
    legacy = BuilderSpy()
    cp.plan_restore(conn, record["checkpoint_id"], builder=legacy, prompt="continue")
    assert legacy.calls[0]["fork"] is True and legacy.calls[0]["snapshot_path"] == str(transcript)


def test_plan_resume_unknown_checkpoint_is_refused(conn):
    refuse(cp.CHECKPOINT_NOT_FOUND, cp.plan_resume, conn, "CKPT-missing", builder=BuilderSpy())


def test_resume_unknown_checkpoint(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_resume(conn, "CKPT-missing", live=live_state(record), prompt="go") == cp.CHECKPOINT_NOT_FOUND
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record, project="other"),
                              prompt="go") == cp.CHECKPOINT_NOT_FOUND


def test_resume_requires_confirmation_and_prompt(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record), confirm=False,
                              prompt="go") == cp.CONFIRM_REQUIRED
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt=None) == cp.PROMPT_REQUIRED
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt="x" * (cp.MAX_PROMPT + 1)) == cp.INVALID_INPUT


def test_resume_non_valid_checkpoint_states(conn, repo, transcript):
    record = make(conn, repo, transcript)
    conn.execute("UPDATE checkpoints SET state='archived' WHERE checkpoint_id=?", (record["checkpoint_id"],))
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt="go") == cp.CHECKPOINT_NOT_VALID
    conn.execute("UPDATE checkpoints SET state='degraded' WHERE checkpoint_id=?", (record["checkpoint_id"],))
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt="go") == cp.TRANSCRIPT_UNAVAILABLE


def test_resume_conversation_ahead(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, current_event_seq=record["last_event_seq"] + 1)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live, prompt="go") == cp.CONVERSATION_AHEAD


def test_resume_worktree_moved(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "README.md").write_text("moved\n", encoding="utf-8")
    real_git(["add", "README.md"], str(repo))
    real_git(["commit", "-q", "-m", "moved"], str(repo))
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt="go") == cp.WORKTREE_MOVED


def test_resume_worktree_dirty(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt="go") == cp.WORKTREE_DIRTY


def test_resume_task_merged_and_run_active(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record, task_state="MERGED"),
                              prompt="go") == cp.TASK_MERGED
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record, run_active=True),
                              prompt="go") == cp.RUN_ACTIVE


def test_resume_harness_version_and_session_mismatch(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record, harness_version="9.9.9"),
                              prompt="go") == cp.HARNESS_VERSION_CHANGED
    assert cp.validate_resume(conn, record["checkpoint_id"],
                              live=live_state(record, provider_session_id="sess-other"),
                              prompt="go") == cp.SESSION_MISMATCH


def test_resume_snapshot_gate(conn, repo, transcript):
    record = make(conn, repo, transcript)
    conn.execute("UPDATE checkpoints SET snapshot_json=? WHERE checkpoint_id=?",
                 (json.dumps({"path": str(transcript)}), record["checkpoint_id"]))
    assert cp.validate_resume(conn, record["checkpoint_id"], live=live_state(record),
                              prompt="go") == cp.SNAPSHOTS_DISABLED
    enabled = live_state(record, snapshot_enabled=True, snapshot_ok=False)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=enabled, prompt="go") == cp.SNAPSHOT_CORRUPT
    verified = live_state(record, snapshot_enabled=True, snapshot_ok=True, current_event_seq=999)
    assert cp.validate_resume(conn, record["checkpoint_id"], live=verified, prompt="go") is None


# ----------------------------------------------------------------------------------------------- fork
def test_fork_legitimate_path_derives_and_plans_worktree(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="alternative",
                            new_task="TASK-2", new_branch="task-2") is None
    spy = BuilderSpy()
    plan = cp.plan_fork_operation(conn, record["checkpoint_id"], builder=spy, command_id="fork-cmd",
                                  prompt="alternative")
    assert plan["task_id"].startswith("fork-TASK-1-")
    assert plan["branch"].startswith("fork/TASK-1-")
    assert plan["worktree"] == str(pathlib.Path(repo).parent / f"repo-fork-{plan['task_id'].rsplit('-', 1)[1]}")
    assert plan["git_argv"] == ["worktree", "add", "-b", plan["branch"], plan["worktree"], git_head(repo)]
    assert plan["harness_argv"] == ["claude", "-p", "--resume", "sess-1", "--fork-session", "alternative"]
    assert spy.calls[0]["fork"] is True and spy.calls[0]["cwd"] == plan["worktree"]
    assert not os.path.exists(plan["worktree"])


def test_fork_derivation_is_deterministic_and_command_scoped(conn, repo, transcript):
    record = make(conn, repo, transcript)
    first = cp.plan_fork_worktree(conn, record["checkpoint_id"], command_id="cmd-a")
    again = cp.plan_fork_worktree(conn, record["checkpoint_id"], command_id="cmd-a")
    other = cp.plan_fork_worktree(conn, record["checkpoint_id"], command_id="cmd-b")
    assert first == again
    assert first["task_id"] != other["task_id"] and first["branch"] != other["branch"]
    assert first["worktree"] != other["worktree"]


def test_fork_worktree_step_really_creates_the_branch(conn, repo, transcript):
    record = make(conn, repo, transcript)
    plan = cp.plan_fork_worktree(conn, record["checkpoint_id"], command_id="fork-real", new_task="TASK-FORK",
                                 new_branch="fork/task-fork")
    real_git(plan["git_argv"], str(repo))
    assert os.path.isdir(plan["worktree"])
    assert real_git(["rev-parse", "HEAD"], plan["worktree"]).strip() == record["git"]["head"]
    assert real_git(["rev-parse", "--abbrev-ref", "HEAD"], plan["worktree"]).strip() == "fork/task-fork"


def test_fork_artifact_conflicts(conn, repo, transcript, tmp_path):
    record = make(conn, repo, transcript)
    for flag in ("task_exists", "branch_exists", "worktree_exists"):
        refuse(cp.FORK_ARTIFACT_CONFLICT, cp.plan_fork_worktree, conn, record["checkpoint_id"],
               command_id="fork-cmd", **{flag: True})
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    refuse(cp.FORK_ARTIFACT_CONFLICT, cp.plan_fork_worktree, conn, record["checkpoint_id"],
           command_id="fork-cmd", target_worktree=str(occupied))
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2", worktree_exists=True) == cp.FORK_ARTIFACT_CONFLICT


def test_principal_fork_is_unsupported(conn, repo, transcript):
    record = principal(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.PRINCIPAL_FORK_UNSUPPORTED


def test_kilo_cross_worktree_fork_is_unqualified(conn, repo, transcript):
    record = kilo(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.CROSS_WORKTREE_FORK_UNQUALIFIED
    same = fork_live(record, target_worktree=record["git"]["worktree"])
    assert cp.validate_fork(conn, record["checkpoint_id"], live=same, prompt="fork",
                            new_task="TASK-2", new_branch="task-2") is None


def test_fork_confirm_prompt_and_invalid_artifacts(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), confirm=False,
                            prompt="fork", new_task="TASK-2", new_branch="task-2") == cp.CONFIRM_REQUIRED
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt=None,
                            new_task="TASK-2", new_branch="task-2") == cp.PROMPT_REQUIRED
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="bad id!", new_branch="task-2") == cp.INVALID_INPUT
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="bad..branch") == cp.INVALID_INPUT
    refuse(cp.INVALID_INPUT, cp.plan_fork_worktree, conn, record["checkpoint_id"],
           command_id="fork-cmd", new_task="bad id!", new_branch="task-2")


def test_fork_session_and_worktree_gates(conn, repo, transcript):
    record = make(conn, repo, transcript)
    moved = fork_live(record, current_event_seq=record["last_event_seq"] + 1)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=moved, prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.CONVERSATION_AHEAD
    (repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.WORKTREE_DIRTY
    (repo / "untracked.txt").unlink()
    (repo / "README.md").write_text("moved\n", encoding="utf-8")
    real_git(["add", "README.md"], str(repo))
    real_git(["commit", "-q", "-m", "moved"], str(repo))
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.WORKTREE_MOVED


def test_fork_task_run_and_version_gates(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record, task_state="MERGED"),
                            prompt="fork", new_task="TASK-2", new_branch="task-2") == cp.TASK_MERGED
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record, run_active=True),
                            prompt="fork", new_task="TASK-2", new_branch="task-2") == cp.RUN_ACTIVE
    assert cp.validate_fork(conn, record["checkpoint_id"],
                            live=fork_live(record, harness_version="9.9.9"), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.HARNESS_VERSION_CHANGED


def test_plan_fork_unknown_checkpoint_is_refused(conn):
    refuse(cp.CHECKPOINT_NOT_FOUND, cp.plan_fork, conn, "CKPT-missing", builder=BuilderSpy(), prompt="x")
    refuse(cp.CHECKPOINT_NOT_FOUND, cp.plan_fork_worktree, conn, "CKPT-missing", command_id="fork-cmd")


# ----------------------------------------------------------------------------------------------- worktree restore
def dirty_after_commit(repo):
    """Add a second commit and a dirty tracked change; return (recorded-ish) the later HEAD and expected tree."""
    (repo / "README.md").write_text("later commit\n", encoding="utf-8")
    real_git(["add", "README.md"], str(repo))
    real_git(["commit", "-q", "-m", "later"], str(repo))
    later = git_head(repo)
    (repo / "README.md").write_text("uncommitted work\n", encoding="utf-8")
    expected = real_git(["stash", "create"], str(repo)).strip()
    assert expected
    return later, ref_tree(repo, expected)


def test_worktree_restore_legitimate_path_keeps_a_rescue_ref(conn, repo, transcript):
    record = make(conn, repo, transcript)
    target = record["git"]["head"]
    later, expected_tree = dirty_after_commit(repo)
    live = cp.LiveState(project=record["project_id"], git=real_git, task_state="WORKER_DONE")
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live, confirm=True,
                                        discard_worktree_changes=True) is None
    plan = cp.plan_worktree_restore(conn, record["checkpoint_id"], live=live, git=real_git, confirm=True,
                                    discard_worktree_changes=True, now=NOW)
    assert plan["target_head"] == target and plan["current_head"] == later
    assert plan["dirty"] is True
    assert plan["rescue_ref"].startswith("refs/nexus/rescue/")
    assert plan["reset_argv"] == ["reset", "--hard", target]
    assert real_git(["rev-parse", "--verify", plan["rescue_ref"]], str(repo)).strip() == plan["rescue_commit"]

    real_git(plan["reset_argv"], str(repo))
    assert git_head(repo) == target
    assert ref_tree(repo, plan["rescue_ref"]) == expected_tree           # the discarded state is recoverable
    assert real_git(["rev-parse", f"{plan['rescue_commit']}^"], str(repo)).strip() == later


def test_worktree_restore_clean_worktree_rescues_head(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "README.md").write_text("later commit\n", encoding="utf-8")
    real_git(["add", "README.md"], str(repo))
    real_git(["commit", "-q", "-m", "later"], str(repo))
    later = git_head(repo)
    live = cp.LiveState(project=record["project_id"], git=real_git, task_state="WORKER_DONE")
    plan = cp.plan_worktree_restore(conn, record["checkpoint_id"], live=live, git=real_git, confirm=True,
                                    discard_worktree_changes=True, now=NOW)
    assert plan["dirty"] is False and plan["rescue_commit"] == later
    real_git(plan["reset_argv"], str(repo))
    assert git_head(repo) == record["git"]["head"]
    assert ref_tree(repo, plan["rescue_ref"]) == ref_tree(repo, later)


def test_worktree_restore_requires_both_acknowledgements(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = cp.LiveState(project=record["project_id"], git=real_git, task_state="WORKER_DONE")
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live,
                                        confirm=False, discard_worktree_changes=False) == cp.DISCARD_UNCONFIRMED
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live,
                                        confirm=True, discard_worktree_changes=False) == cp.DISCARD_UNCONFIRMED
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live,
                                        confirm=False, discard_worktree_changes=True) == cp.CONFIRM_REQUIRED
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live,
                                        confirm=True, discard_worktree_changes=True) is None


def test_worktree_restore_task_merged_and_run_active(conn, repo, transcript):
    record = make(conn, repo, transcript)
    merged = cp.LiveState(project=record["project_id"], git=real_git, task_state="MERGED")
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=merged, confirm=True,
                                        discard_worktree_changes=True) == cp.TASK_MERGED
    active = cp.LiveState(project=record["project_id"], git=real_git, run_active=True)
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=active, confirm=True,
                                        discard_worktree_changes=True) == cp.RUN_ACTIVE


def test_worktree_restore_unknown_and_non_valid_checkpoints(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = cp.LiveState(project=record["project_id"], git=real_git)
    assert cp.validate_worktree_restore(conn, "CKPT-missing", live=live, confirm=True,
                                        discard_worktree_changes=True) == cp.CHECKPOINT_NOT_FOUND
    conn.execute("UPDATE checkpoints SET state='archived' WHERE checkpoint_id=?", (record["checkpoint_id"],))
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live, confirm=True,
                                        discard_worktree_changes=True) == cp.CHECKPOINT_NOT_VALID
    conn.execute("UPDATE checkpoints SET state='degraded' WHERE checkpoint_id=?", (record["checkpoint_id"],))
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live, confirm=True,
                                        discard_worktree_changes=True) == cp.CHECKPOINT_NOT_VALID


def test_worktree_restore_malformed_head(conn, repo, transcript):
    record = make(conn, repo, transcript)
    git = dict(record["git"], head="not-a-sha")
    conn.execute("UPDATE checkpoints SET git_json=? WHERE checkpoint_id=?",
                 (json.dumps(git), record["checkpoint_id"]))
    live = cp.LiveState(project=record["project_id"], git=real_git)
    assert cp.validate_worktree_restore(conn, record["checkpoint_id"], live=live, confirm=True,
                                        discard_worktree_changes=True) == cp.INVALID_INPUT
    refuse(cp.INVALID_INPUT, cp.plan_worktree_restore, conn, record["checkpoint_id"], live=live, git=real_git,
           confirm=True, discard_worktree_changes=True)


def test_worktree_restore_rescue_ref_failure_refuses_before_reset(conn, repo, transcript):
    record = make(conn, repo, transcript)
    dirty_after_commit(repo)
    live = cp.LiveState(project=record["project_id"], git=real_git)

    def failing(argv, cwd):
        if list(argv)[:1] == ["update-ref"]:
            raise RuntimeError("update-ref is unavailable")
        if list(argv)[:1] == ["reset"]:
            raise AssertionError("a reset ran before the rescue ref was created")
        return real_git(argv, cwd)

    refuse(cp.RESCUE_REF_FAILED, cp.plan_worktree_restore, conn, record["checkpoint_id"], live=live, git=failing,
           confirm=True, discard_worktree_changes=True, now=NOW)
    assert git_head(repo) != record["git"]["head"]          # nothing was reset


def test_worktree_restore_dirty_without_a_stash_commit_refuses(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "README.md").write_text("uncommitted work\n", encoding="utf-8")
    live = cp.LiveState(project=record["project_id"], git=real_git)

    def failing(argv, cwd):
        if list(argv)[:2] == ["stash", "create"]:
            return ""                                        # no commit: the dirty state cannot be rescued
        return real_git(argv, cwd)

    refuse(cp.RESCUE_REF_FAILED, cp.plan_worktree_restore, conn, record["checkpoint_id"], live=live, git=failing,
           confirm=True, discard_worktree_changes=True, now=NOW)
    assert git_head(repo) == record["git"]["head"]
    assert (repo / "README.md").read_text(encoding="utf-8") == "uncommitted work\n"


# ----------------------------------------------------------------------------------------------- operations
def test_record_operation_is_idempotent_for_the_same_payload(conn, repo, transcript):
    record = make(conn, repo, transcript)
    first = cp.record_operation(conn, command_id="op-1", checkpoint_id=record["checkpoint_id"],
                                kind="resume", result="succeeded", detail={"attempt": 2}, now=NOW)
    second = cp.record_operation(conn, command_id="op-1", checkpoint_id=record["checkpoint_id"],
                                 kind="resume", result="succeeded", detail={"attempt": 2}, now=LATER)
    assert second == first
    assert operation_count(conn) == 1
    assert first["kind"] == "resume" and first["detail"] == {"attempt": 2}


def test_record_operation_command_id_conflict(conn, repo, transcript):
    record = make(conn, repo, transcript)
    cp.record_operation(conn, command_id="op-1", checkpoint_id=record["checkpoint_id"],
                        kind="resume", result="succeeded", now=NOW)
    refuse(cp.COMMAND_ID_CONFLICT, cp.record_operation, conn, command_id="op-1",
           checkpoint_id=record["checkpoint_id"], kind="fork", result="failed")
    refuse(cp.COMMAND_ID_CONFLICT, cp.record_operation, conn, command_id="op-1",
           checkpoint_id=record["checkpoint_id"], kind="resume", result="succeeded", detail={"different": True})
    assert operation_count(conn) == 1


def test_record_operation_records_all_three_kinds(conn, repo, transcript):
    record = make(conn, repo, transcript)
    head = record["git"]["head"]
    rows = [
        cp.record_operation(conn, command_id="op-resume", checkpoint_id=record["checkpoint_id"],
                            kind="resume", result="succeeded", now=NOW),
        cp.record_operation(conn, command_id="op-fork", checkpoint_id=record["checkpoint_id"],
                            kind="fork", result="succeeded", new_task_id="TASK-2",
                            new_branch="task-2", new_commit=head, now=NOW),
        cp.record_operation(conn, command_id="op-restore", checkpoint_id=record["checkpoint_id"],
                            kind="worktree_restore", result="rejected",
                            detail={"code": cp.DISCARD_UNCONFIRMED}, now=NOW),
    ]
    assert [row["kind"] for row in rows] == ["resume", "fork", "worktree_restore"]
    assert rows[1]["new_task_id"] == "TASK-2" and rows[1]["new_commit"] == head
    assert rows[2]["result"] == "rejected" and rows[2]["detail"] == {"code": cp.DISCARD_UNCONFIRMED}
    assert operation_count(conn) == 3


def test_record_operation_validates_kind_result_and_artifacts(conn, repo, transcript):
    record = make(conn, repo, transcript)
    base = dict(command_id="op-x", checkpoint_id=record["checkpoint_id"], result="succeeded")
    refuse(cp.INVALID_INPUT, cp.record_operation, conn, kind="bogus", **base)
    refuse(cp.INVALID_INPUT, cp.record_operation, conn, kind="resume", **{**base, "result": "maybe"})
    refuse(cp.INVALID_INPUT, cp.record_operation, conn, kind="fork", result="succeeded",
           command_id="op-x", checkpoint_id=record["checkpoint_id"], new_task_id="bad id!")
    refuse(cp.INVALID_INPUT, cp.record_operation, conn, kind="fork", result="succeeded",
           command_id="op-x", checkpoint_id=record["checkpoint_id"], new_branch="bad..branch")
    refuse(cp.INVALID_INPUT, cp.record_operation, conn, kind="fork", result="succeeded",
           command_id="op-x", checkpoint_id=record["checkpoint_id"], new_commit="not-a-sha")
    assert operation_count(conn) == 0


def test_record_operation_requires_the_checkpoint(conn):
    refuse(cp.CHECKPOINT_NOT_FOUND, cp.record_operation, conn, command_id="op-x",
           checkpoint_id="CKPT-missing", kind="resume", result="succeeded")
    assert operation_count(conn) == 0
