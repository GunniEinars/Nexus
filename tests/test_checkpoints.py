"""Conversation checkpoints, anchor mode (R4C; docs/research/conversation-checkpoints.md §3–§6.4).

Disposable git repositories (real git reached only through the injected ``git(argv, cwd)`` callable) and stub
transcript files.  Every refusal has its legitimate counterpart (D26).  No provider CLI, network, install or
``<state>/logs/`` content is used.  The module is asserted never to open or read the transcript: ``os.stat`` is the
only filesystem access on the locator.
"""
import builtins
import io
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


def count(conn):
    return conn.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]


def refuse(code, fn, *args, **kwargs):
    with pytest.raises(cp.CheckpointRefused) as caught:
        fn(*args, **kwargs)
    assert caught.value.code == code, caught.value.detail
    return caught.value


# ----------------------------------------------------------------------------------------------- schema / create
def test_schema_v5_has_note_tables_and_indexes(conn):
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"checkpoints", "checkpoint_criteria", "checkpoint_operations"} <= names
    indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert {"checkpoints_task", "checkpoints_session", "checkpoints_state",
            "checkpoint_operations_checkpoint"} <= indexes


def test_create_records_metadata_without_content(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert record["checkpoint_id"].startswith("CKPT-20261206T100000Z-")
    assert record["project_id"] == "p1" and record["task_id"] == "TASK-1"
    assert record["scope"] == "worker" and record["harness"] == "claude-code"
    assert record["session_id"] == "sess-1" and record["last_event_seq"] == 10
    assert record["state"] == "valid" and record["label"] == "before refactor"
    assert record["created_utc"] == "2026-12-06T10:00:00.000Z"
    assert record["git"]["head"] == git_head(repo)
    assert record["git"]["tree"] == git_tree(repo)
    assert record["git"]["branch"] == "main" and record["git"]["dirty_count"] == 0
    locator = record["transcript"]["locator"]
    st = os.stat(transcript)
    assert locator["size"] == st.st_size and locator["mtime_ns"] == st.st_mtime_ns
    assert locator["exists_at_capture"] is True
    assert record["transcript"]["kind"] == "claude-jsonl"
    assert record["transcript"]["position"]["last_event_seq"] == 10
    assert "FIXTURE-ONLY-NOT-A-REAL-TRANSCRIPT" not in json.dumps(record)
    assert count(conn) == 1


def test_list_get_and_project_isolation(conn, repo, transcript, tmp_path):
    first = make(conn, repo, transcript)
    other = tmp_path / "other.jsonl"
    other.write_text('{"type":"result"}\n', encoding="utf-8")
    second = make(conn, repo, other, command_id="cmd-2", task="TASK-2", provider_session_id="sess-2")
    assert [r["checkpoint_id"] for r in cp.list_checkpoints(conn, "p1")] == [second["checkpoint_id"],
                                                                            first["checkpoint_id"]]
    assert [r["checkpoint_id"] for r in cp.list_checkpoints(conn, "p1", "TASK-1")] == [first["checkpoint_id"]]
    assert cp.list_checkpoints(conn, "other-project") == []
    assert cp.get_checkpoint(conn, first["checkpoint_id"])["checkpoint_id"] == first["checkpoint_id"]
    assert cp.get_checkpoint(conn, "CKPT-missing") is None


def test_create_never_opens_or_reads_the_transcript(conn, repo, transcript, monkeypatch):
    marker = transcript.read_text(encoding="utf-8")
    assert "FIXTURE-ONLY-NOT-A-REAL-TRANSCRIPT" in marker
    wanted = str(transcript)
    real_builtin_open, real_io_open = builtins.open, io.open
    real_path_open = pathlib.Path.open
    real_read_bytes, real_read_text = pathlib.Path.read_bytes, pathlib.Path.read_text

    def hits(value):
        try:
            return os.fspath(value) == wanted
        except TypeError:              # subprocess passes pipe file descriptors to io.open
            return False

    def boom(*args, **kwargs):
        raise AssertionError("transcript content was read")

    def guarded_builtin_open(file, *args, **kwargs):
        if hits(file):
            boom()
        return real_builtin_open(file, *args, **kwargs)

    def guarded_io_open(file, *args, **kwargs):
        if hits(file):
            boom()
        return real_io_open(file, *args, **kwargs)

    def guarded_path_open(self, *args, **kwargs):
        if hits(self):
            boom()
        return real_path_open(self, *args, **kwargs)

    def guarded_read_bytes(self, *args, **kwargs):
        if hits(self):
            boom()
        return real_read_bytes(self, *args, **kwargs)

    def guarded_read_text(self, *args, **kwargs):
        if hits(self):
            boom()
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_builtin_open)
    monkeypatch.setattr(io, "open", guarded_io_open)
    monkeypatch.setattr(pathlib.Path, "open", guarded_path_open)
    monkeypatch.setattr(pathlib.Path, "read_bytes", guarded_read_bytes)
    monkeypatch.setattr(pathlib.Path, "read_text", guarded_read_text)
    assert os.stat(transcript).st_size > 0
    record = make(conn, repo, transcript)
    monkeypatch.undo()
    assert record["transcript"]["locator"]["size"] == os.stat(transcript).st_size
    assert not hasattr(cp, "subprocess")


def test_dirty_worktree_is_refused_at_create(conn, repo, transcript):
    (repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    refuse(cp.DIRTY_WORKTREE, make, conn, repo, transcript)
    assert count(conn) == 0


def test_head_moving_during_capture_is_worktree_changed(conn, repo, transcript):
    calls = {"head": 0}

    def moving(argv, cwd):
        if list(argv) == ["rev-parse", "HEAD"]:
            calls["head"] += 1
            if calls["head"] == 3:          # HEAD before, inside git_state, HEAD after
                return "1" * 40 + "\n"
        return real_git(argv, cwd)

    refuse(cp.WORKTREE_CHANGED, make, conn, repo, transcript, git=moving)
    assert count(conn) == 0


def test_missing_transcript_is_refused_at_create(conn, repo, tmp_path):
    refuse(cp.TRANSCRIPT_UNAVAILABLE, make, conn, repo, tmp_path / "absent.jsonl")
    refuse(cp.TRANSCRIPT_UNAVAILABLE, make, conn, repo, None)
    assert count(conn) == 0


@pytest.mark.parametrize("locator", ["a\x00b", "a\x01b", "a\x7fb", "a\x85b"])
def test_control_characters_are_refused_before_any_locator_stat(conn, repo, transcript, monkeypatch, locator):
    def boom(path):
        raise AssertionError(f"_transcript_metadata was called for {path!r}")

    monkeypatch.setattr(cp, "_transcript_metadata", boom)
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, transcript_path=locator)
    assert count(conn) == 0


@pytest.mark.parametrize("locator", [
    "NUL", "CON", "con.txt", "nul.jsonl", "PRN", "AUX", "COM1", "COM9", "LPT1", "LPT9",
    "dir/NUL", r"dir\CON", "CON.", "NUL ",
])
def test_reserved_device_names_are_refused_before_any_locator_stat(conn, repo, transcript, monkeypatch, locator):
    def boom(path):
        raise AssertionError(f"_transcript_metadata was called for {path!r}")

    monkeypatch.setattr(cp, "_transcript_metadata", boom)
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, transcript_path=locator)
    assert count(conn) == 0


@pytest.mark.parametrize("locator", [".", ".."])
def test_directory_locator_is_refused_as_not_a_regular_file(conn, repo, transcript, tmp_path, monkeypatch, locator):
    monkeypatch.chdir(tmp_path)
    refuse(cp.TRANSCRIPT_UNAVAILABLE, make, conn, repo, transcript, transcript_path=locator)
    assert count(conn) == 0


def test_absolute_directory_locator_is_refused(conn, repo, transcript, tmp_path):
    refuse(cp.TRANSCRIPT_UNAVAILABLE, make, conn, repo, transcript, transcript_path=str(tmp_path))
    assert count(conn) == 0


def test_legitimate_transcript_with_a_device_like_name_is_accepted(conn, repo, transcript, tmp_path):
    legit = tmp_path / "console.jsonl"
    legit.write_text('{"type":"result"}\n', encoding="utf-8")
    record = make(conn, repo, transcript, transcript_path=str(legit))
    assert record["transcript"]["locator"]["path"] == str(legit)
    assert record["transcript"]["locator"]["exists_at_capture"] is True
    assert record["transcript"]["kind"] == "claude-jsonl"


def test_snapshot_mode_is_refused(conn, repo, transcript):
    refuse(cp.SNAPSHOTS_DISABLED, make, conn, repo, transcript, snapshot=True)
    assert count(conn) == 0


def test_command_id_is_idempotent_for_the_same_payload(conn, repo, transcript):
    first = make(conn, repo, transcript)
    second = make(conn, repo, transcript)
    assert second["checkpoint_id"] == first["checkpoint_id"]
    assert count(conn) == 1


def test_command_id_conflict_for_a_different_payload(conn, repo, transcript):
    first = make(conn, repo, transcript)
    refuse(cp.COMMAND_ID_CONFLICT, make, conn, repo, transcript, label="different label")
    assert count(conn) == 1
    assert cp.get_checkpoint(conn, first["checkpoint_id"])["label"] == "before refactor"


def test_same_point_with_a_new_command_id_is_deduped(conn, repo, transcript):
    first = make(conn, repo, transcript)
    second = make(conn, repo, transcript, command_id="cmd-2")
    assert second["checkpoint_id"] == first["checkpoint_id"]
    assert count(conn) == 1


def test_bounded_strings_and_issuer_rules(conn, repo, transcript):
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, label="x" * (cp.MAX_LABEL + 1))
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, reason="x" * (cp.MAX_REASON + 1))
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, created_by="worker")
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, created_by="principal")
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, last_event_seq=-1)
    refuse(cp.INVALID_INPUT, make, conn, repo, transcript, harness="unknown")
    assert count(conn) == 0
    record = make(conn, repo, transcript, label="x" * cp.MAX_LABEL, reason="y" * cp.MAX_REASON,
                  created_by="desktop")
    assert len(record["label"]) == cp.MAX_LABEL and len(record["reason"]) == cp.MAX_REASON


# ----------------------------------------------------------------------------------------------- restore
def test_restore_exact_anchor_is_allowed(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record), prompt="continue") is None


def test_restore_unknown_checkpoint(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_restore(conn, "CKPT-missing", live=live_state(record), prompt="go") == cp.CHECKPOINT_NOT_FOUND
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record, project="other"),
                               prompt="go") == cp.CHECKPOINT_NOT_FOUND


def test_restore_conversation_ahead_by_event(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, current_event_seq=record["last_event_seq"] + 1)
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live, prompt="go") == cp.CONVERSATION_AHEAD


def test_restore_conversation_ahead_by_transcript_metadata(conn, repo, transcript):
    record = make(conn, repo, transcript)
    locator = record["transcript"]["locator"]
    live = live_state(record, transcript={"exists": True, "size": locator["size"] + 1,
                                          "mtime_ns": locator["mtime_ns"]})
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live, prompt="go") == cp.CONVERSATION_AHEAD


def test_restore_transcript_unavailable(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, transcript={"exists": False})
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live, prompt="go") == cp.TRANSCRIPT_UNAVAILABLE


def test_restore_worktree_moved(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "README.md").write_text("moved\n", encoding="utf-8")
    real_git(["add", "README.md"], str(repo))
    real_git(["commit", "-q", "-m", "moved"], str(repo))
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record),
                               prompt="go") == cp.WORKTREE_MOVED


def test_restore_worktree_dirty(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record),
                               prompt="go") == cp.WORKTREE_DIRTY


def test_restore_task_merged(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, task_state="MERGED")
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live, prompt="go") == cp.TASK_MERGED


def test_restore_run_active(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, run_active=True)
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live, prompt="go") == cp.RUN_ACTIVE


def test_restore_harness_version_changed(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, harness_version="9.9.9")
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live,
                               prompt="go") == cp.HARNESS_VERSION_CHANGED


def test_restore_session_mismatch(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = live_state(record, provider_session_id="sess-other")
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live, prompt="go") == cp.SESSION_MISMATCH


def test_restore_confirm_and_prompt_are_required(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record), confirm=False,
                               prompt="go") == cp.CONFIRM_REQUIRED
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record),
                               prompt=None) == cp.PROMPT_REQUIRED
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record), prompt="go") is None


def test_restore_non_valid_checkpoint_states(conn, repo, transcript):
    record = make(conn, repo, transcript)
    conn.execute("UPDATE checkpoints SET state='archived' WHERE checkpoint_id=?", (record["checkpoint_id"],))
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record),
                               prompt="go") == cp.CHECKPOINT_NOT_VALID
    conn.execute("UPDATE checkpoints SET state='degraded' WHERE checkpoint_id=?", (record["checkpoint_id"],))
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record),
                               prompt="go") == cp.TRANSCRIPT_UNAVAILABLE


def test_restore_snapshot_gate(conn, repo, transcript):
    record = make(conn, repo, transcript)
    conn.execute("UPDATE checkpoints SET snapshot_json=? WHERE checkpoint_id=?",
                 (json.dumps({"path": str(transcript)}), record["checkpoint_id"]))
    assert cp.validate_restore(conn, record["checkpoint_id"], live=live_state(record),
                               prompt="go") == cp.SNAPSHOTS_DISABLED
    enabled = live_state(record, snapshot_enabled=True, snapshot_ok=False)
    assert cp.validate_restore(conn, record["checkpoint_id"], live=enabled, prompt="go") == cp.SNAPSHOT_CORRUPT
    verified = live_state(record, snapshot_enabled=True, snapshot_ok=True, current_event_seq=999)
    assert cp.validate_restore(conn, record["checkpoint_id"], live=verified, prompt="go") is None


def test_principal_restore_session_mismatch(conn, repo, transcript):
    record = principal(conn, repo, transcript)
    assert cp.validate_restore(conn, record["checkpoint_id"],
                               live=live_state(record, architect_session="arch-other")) == cp.SESSION_MISMATCH
    assert cp.validate_restore(conn, record["checkpoint_id"],
                               live=live_state(record, architect_session="arch-1")) is None


# ----------------------------------------------------------------------------------------------- fork
def fork_live(record, **over):
    state = live_state(record)
    values = dict(target_worktree=str(pathlib.Path(record["git"]["worktree"]).parent / "new-worktree"))
    values.update(over)
    return cp.LiveState(**{**state.__dict__, **values})


def test_fork_exact_is_allowed(conn, repo, transcript, tmp_path):
    record = make(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="alternative",
                            new_task="TASK-2", new_branch="task-2") is None
    # A Kilo fork in the same worktree is not a cross-worktree fork.
    kilo_record = kilo(conn, repo, transcript)
    same = fork_live(kilo_record, target_worktree=kilo_record["git"]["worktree"])
    assert cp.validate_fork(conn, kilo_record["checkpoint_id"], live=same, prompt="alternative",
                            new_task="TASK-3", new_branch="task-3") is None


def test_principal_fork_is_unsupported(conn, repo, transcript):
    record = principal(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.PRINCIPAL_FORK_UNSUPPORTED


def test_kilo_cross_worktree_fork_is_unqualified(conn, repo, transcript):
    record = kilo(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.CROSS_WORKTREE_FORK_UNQUALIFIED


def test_fork_artifact_conflict(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2",
                            task_exists=True) == cp.FORK_ARTIFACT_CONFLICT
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2",
                            branch_exists=True) == cp.FORK_ARTIFACT_CONFLICT


def test_fork_moved_session_is_refused(conn, repo, transcript):
    record = make(conn, repo, transcript)
    live = fork_live(record, current_event_seq=record["last_event_seq"] + 1)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=live, prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.CONVERSATION_AHEAD


def test_fork_confirm_prompt_and_ids(conn, repo, transcript):
    record = make(conn, repo, transcript)
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), confirm=False,
                            prompt="fork", new_task="TASK-2", new_branch="task-2") == cp.CONFIRM_REQUIRED
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt=None,
                            new_task="TASK-2", new_branch="task-2") == cp.PROMPT_REQUIRED
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="bad id!", new_branch="task-2") == cp.INVALID_INPUT
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="bad..branch") == cp.INVALID_INPUT


def test_fork_worktree_and_run_gates(conn, repo, transcript):
    record = make(conn, repo, transcript)
    (repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record), prompt="fork",
                            new_task="TASK-2", new_branch="task-2") == cp.WORKTREE_DIRTY
    (repo / "untracked.txt").unlink()
    assert cp.validate_fork(conn, record["checkpoint_id"], live=fork_live(record, run_active=True),
                            prompt="fork", new_task="TASK-2", new_branch="task-2") == cp.RUN_ACTIVE


# ----------------------------------------------------------------------------------------------- plans
class BuilderSpy:
    def __init__(self):
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(dict(kwargs))
        return ["stub-harness", kwargs["harness"], kwargs["session_id"]]


def test_plan_restore_calls_the_builder_and_never_executes(conn, repo, transcript, monkeypatch):
    record = make(conn, repo, transcript)
    spy = BuilderSpy()
    argv = cp.plan_restore(conn, record["checkpoint_id"], builder=spy, prompt="continue")
    assert argv[:2] == ["stub-harness", "claude-code"]
    assert spy.calls == [{"harness": "claude-code", "session_id": "sess-1", "cwd": str(repo),
                          "prompt": "continue", "fork": False, "snapshot_path": None}]

    def no_process(*args, **kwargs):
        raise AssertionError("a process was launched")

    monkeypatch.setattr(subprocess, "Popen", no_process)
    cp.plan_restore(conn, record["checkpoint_id"], builder=BuilderSpy(), prompt="again")


def test_plan_fork_calls_the_builder_with_the_target_worktree(conn, repo, transcript, tmp_path):
    record = make(conn, repo, transcript)
    spy = BuilderSpy()
    target = str(tmp_path / "new-worktree")
    argv = cp.plan_fork(conn, record["checkpoint_id"], builder=spy, prompt="alternative",
                        new_task="TASK-2", new_branch="task-2", target_worktree=target)
    assert argv[:2] == ["stub-harness", "claude-code"]
    assert spy.calls == [{"harness": "claude-code", "session_id": "sess-1", "cwd": target,
                          "prompt": "alternative", "fork": True, "snapshot_path": None}]


def test_plan_restore_from_snapshot_uses_fork(conn, repo, transcript):
    record = make(conn, repo, transcript)
    conn.execute("UPDATE checkpoints SET snapshot_json=? WHERE checkpoint_id=?",
                 (json.dumps({"path": str(transcript)}), record["checkpoint_id"]))
    spy = BuilderSpy()
    cp.plan_restore(conn, record["checkpoint_id"], builder=spy, prompt="continue")
    assert spy.calls[0]["fork"] is True and spy.calls[0]["snapshot_path"] == str(transcript)


def test_plan_unknown_checkpoint_is_refused(conn):
    refuse(cp.CHECKPOINT_NOT_FOUND, cp.plan_restore, conn, "CKPT-missing", builder=BuilderSpy())
    refuse(cp.CHECKPOINT_NOT_FOUND, cp.plan_fork, conn, "CKPT-missing", builder=BuilderSpy(), prompt="x")


def test_every_reason_code_is_declared_once():
    codes = [value for name, value in vars(cp).items()
             if name.isupper() and isinstance(value, str) and value in cp.REFUSAL_CODES]
    assert set(codes) == cp.REFUSAL_CODES
    assert len(codes) == len(set(codes))
