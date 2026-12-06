"""R7C / A13: hostile-path tests across the surfaces that accept names and paths.

Every surface is exercised with the hostile inputs named in the assignment (traversal, absolute, UNC,
device names, alternate data streams, trailing dots/spaces, over-long paths, mixed separators, empty and
NUL-containing values) next to at least one legitimate value that must pass (D26).  Tests are hermetic: an
in-process supervisor environment from ``make_env``, the existing stub launchers, injected callables and
loopback test servers only.  No provider, no network, no installs.

A test that finds a real defect is kept and marked ``xfail(strict=True)`` with the surface, the exact input
and the observed behaviour.  The defects are listed in ``reports/R7C.md``.

Deliberately out of scope:
- the UNC locator ``\\\\server\\share\\x`` for the checkpoint surface: ``checkpoints.py`` would ``os.stat`` it,
  and the assignment forbids network access; the device-path form ``\\\\?\\C:\\x`` covers the UNC syntax
  without any server lookup.
- ``C:\\x`` for the *creation* path of ``orch new``: an absolute id makes ``Path.write_text`` target the drive
  root.  Absolute ids are covered where the validator runs before any write (regex and broker).
"""
from __future__ import annotations

import json
import subprocess
import urllib.parse
from pathlib import Path

import pytest

import api
import checkpoints as cp
import commands
import orch
import previews as pv
import scope

# Existing helpers, reused rather than duplicated.
from test_api import get, served  # noqa: F401 - `served` is a fixture
from test_checkpoints import conn, make, repo, transcript  # noqa: F401 - fixtures + helper
from test_previews import _Handle, _manager, _ok_get, _spec, _raw

# --------------------------------------------------------------------------------------------------- inputs
#: Relative/absolute names that must be refused before they can be written to or opened.
UNSAFE_NAMES = [
    "..",
    "../x",
    r"..\x",
    r"C:\x",
    "C:/x",
    "/x",
    r"\\server\share\x",
    r"\\?\C:\x",
    "file:ads",
    "file::$DATA",
    "x.",
    "x ",
    r"a/b\c",
    "",
    "a\x00b",
]
DEVICE_NAMES = ["CON", "NUL", "COM1", "con.txt"]
LONG_PATH = "a" * 300           # > 260 but under checkpoints' 4096-character field limit
VERY_LONG_PATH = "a" * 33000    # > 32k

#: Every hostile value the task-id validator must refuse.  The reserved device names are handled
#: separately because they are syntactically valid under the current regex (see the xfail below).
TASK_ID_REFUSED = [n for n in UNSAFE_NAMES if n not in DEVICE_NAMES] + [LONG_PATH, VERY_LONG_PATH]
TRUE_TASK_IDS = ["R7C", "TASK-1", "A", "R7C-2"]

#: ``commands.TASK_RE`` is looser than ``orch.TASK_ID_RE``: it accepts a bare ``..`` and a trailing dot.
#: Neither is a path (the command validator only gates a registry lookup), so they are not claimed as defects.
COMMAND_ID_REFUSED = [n for n in TASK_ID_REFUSED if n not in ("..", "x.")]


def _params(values):
    """Parametrize values with short ids for over-long inputs (pytest stores the id in ``PYTEST_CURRENT_TEST``)."""
    out = []
    for value in values:
        ident = "very-long-32k" if len(value) > 1000 else ("long-260plus" if len(value) > 100 else None)
        out.append(pytest.param(value, id=ident))
    return out

#: Branch names the broker must refuse: a lowercase-leading ref that git itself would reject or that
#: normalises into an escape.  ``x.`` is deliberately absent (git rejects it but the broker accepts it:
#: see the xfail below) and so is ``con.txt`` (git accepts it as a ref name).
BRANCH_REFUSED = [
    "..",
    "../x",
    r"..\x",
    r"C:\x",
    "C:/x",
    "/x",
    r"\\server\share\x",
    r"\\?\C:\x",
    "a..b",
    "file:ads",
    "file::$DATA",
    "x ",
    r"a/b\c",
    "",
    "a\x00b",
    LONG_PATH,
    VERY_LONG_PATH,
]
TRUE_BRANCHES = ["r7c-ok", "feature/ok", "fix/bug-1"]

#: Write-scope patterns that ``scope.normalize_pattern`` must refuse (same rule the scheduler applies).
SCOPE_REFUSED = ["..", "../x", r"..\x", r"C:\x", "C:/x", "/x", r"\\server\share\x", r"\\?\C:\x", "", "   "]
TRUE_SCOPES = ["src/a.py", "tests/*.py", "docs/**", "reports/R7C.md"]

#: Paths the file API must resolve to nothing (an error, never a file outside the repository).
API_UNSAFE = [n for n in UNSAFE_NAMES if n not in ("/x", r"\\server\share\x", "x.", "x ", r"a/b\c", "")]


# ------------------------------------------------------------------------------------------- task id surface
@pytest.mark.parametrize("tid", _params(TASK_ID_REFUSED))
def test_task_id_regex_refuses_hostile_ids(tid):
    assert orch.TASK_ID_RE.match(tid) is None, f"task id {tid!r} was accepted"


@pytest.mark.parametrize("tid", TRUE_TASK_IDS)
def test_task_id_regex_accepts_legitimate_ids(tid):
    assert orch.TASK_ID_RE.match(tid) is not None


@pytest.mark.xfail(strict=True, reason="defect: TASK_ID_RE, 'CON'/'NUL'/'COM1', reserved Windows device names "
                                       "are accepted as task ids although the id becomes the prompt file name")
@pytest.mark.parametrize("tid", ["CON", "NUL", "COM1"])
def test_task_id_regex_refuses_windows_reserved_device_names(tid):
    assert orch.TASK_ID_RE.match(tid) is None


@pytest.mark.parametrize("bad", _params(COMMAND_ID_REFUSED))
def test_command_validation_refuses_hostile_task_ids(bad):
    errs = commands.validate("set_priority", {"task": bad, "priority": 5})
    assert "invalid task id" in errs, (bad, errs)


def test_command_validation_accepts_a_legitimate_task_id():
    assert commands.validate("set_priority", {"task": "TASK-1", "priority": 5}) == []


# ------------------------------------------------------------------------------- orch new entry point (D26)
def _spec_file(env) -> str:
    p = env.tmp / "specific.md"
    p.write_text("synthetic package section\n", encoding="utf-8")
    return str(p)


def test_new_task_accepts_a_legitimate_id_and_branch(make_env):
    e = make_env()
    r = e.cli("new", "--id", "R7C-OK", "--branch", "r7c-ok", "--specific", _spec_file(e))
    assert r.returncode == 0, r.stdout + r.stderr
    t = e.tasks()["R7C-OK"]
    assert Path(t["prompt_file"]).resolve().parent == (e.state / "prompts").resolve()
    assert Path(t["worktree"]).resolve().parent == e.ws.resolve()


@pytest.mark.xfail(strict=True, reason="defect: orch new --id, '../escape', accepted (exit 0) and the prompt was "
                                       "written to <state>/escape.md, outside <state>/prompts")
def test_new_task_id_cannot_escape_the_prompt_directory(make_env):
    e = make_env()
    r = e.cli("new", "--id", "../escape", "--branch", "ok-branch", "--specific", _spec_file(e))
    assert r.returncode != 0, "a hostile task id was accepted by orch new"


@pytest.mark.xfail(strict=True, reason="defect: orch new --branch, '../../../../escape', the derived worktree "
                                       "path resolves outside worktree_parent (the config root)")
def test_new_task_branch_cannot_escape_the_worktree_root(make_env):
    e = make_env()
    r = e.cli("new", "--id", "BAD-BR", "--branch", "../../../../escape", "--specific", _spec_file(e))
    assert r.returncode == 0, r.stdout + r.stderr
    wt = Path(e.tasks()["BAD-BR"]["worktree"]).resolve()
    assert wt.parent == e.ws.resolve(), f"worktree escapes the project root: {wt}"


# ------------------------------------------------------------------- broker / scheduler scopes and branches
def test_broker_register_task_refuses_hostile_ids_branches_and_scopes(make_env):
    e = make_env()
    handler = orch.principal_broker_handler()
    for bad in BRANCH_REFUSED:
        with pytest.raises(ValueError):
            handler("principal", "register_task", {"id": "T-BR", "branch": bad, "prompt": "x"})
    for bad in TASK_ID_REFUSED:
        with pytest.raises(ValueError):
            handler("principal", "register_task", {"id": bad, "branch": "ok-branch", "prompt": "x"})
    for bad in SCOPE_REFUSED:
        with pytest.raises(ValueError):
            handler("principal", "register_task",
                    {"id": "T-SC", "branch": "ok-branch", "prompt": "x", "write_scope": [bad]})
    assert e.tasks() == {}                                                     # nothing was registered

    out = handler("principal", "register_task",
                  {"id": "R7C-1", "branch": "feature/ok", "prompt": "x", "write_scope": ["src/a.py"]})
    assert out == {"registered": "R7C-1", "state": "READY"}
    t = e.tasks()["R7C-1"]
    assert t["write_scope"] == ["src/a.py"]
    assert Path(t["worktree"]).resolve().parent == e.ws.resolve()              # legitimate path (D26)


@pytest.mark.xfail(strict=True, reason="defect: principal broker register_task, branch 'x.', accepted although "
                                       "`git check-ref-format --branch x.` rejects a trailing dot")
def test_broker_refuses_a_branch_name_git_itself_rejects(make_env):
    make_env()
    handler = orch.principal_broker_handler()
    with pytest.raises(ValueError):
        handler("principal", "register_task", {"id": "T-DOT", "branch": "x.", "prompt": "x"})


@pytest.mark.parametrize("pattern", SCOPE_REFUSED)
def test_scope_normalization_refuses_hostile_patterns(pattern):
    with pytest.raises(ValueError):
        scope.normalize_pattern(pattern)


@pytest.mark.parametrize("pattern", TRUE_SCOPES)
def test_scope_normalization_accepts_legitimate_patterns(pattern):
    assert scope.normalize_pattern(pattern, case_insensitive=False) == pattern


def test_scheduler_scope_check_refuses_hostile_changed_paths():
    with pytest.raises(ValueError):
        scope.in_scope("../outside.py", ["src/a.py"])
    assert scope.in_scope("src/a.py", ["src/*.py"]) is True                    # legitimate (D26)
    assert scope.in_scope("tests/x.py", ["src/a.py"]) is False
    assert scope.in_scope("reports/R7C.md", ["src/a.py"]) is True             # completion reports always allowed


# ----------------------------------------------------------------------------------------- file-API surface
@pytest.mark.parametrize("bad", API_UNSAFE)
def test_api_safe_path_refuses_the_unambiguously_escaping_forms(bad):
    backend = object.__new__(api.Backend)
    assert api.Backend._safe_path(backend, bad) is None, f"{bad!r} was accepted as a repository path"


@pytest.mark.parametrize("name", UNSAFE_NAMES + DEVICE_NAMES + [LONG_PATH])
def test_api_safe_path_never_returns_an_escaping_path(name):
    backend = object.__new__(api.Backend)
    rel = api.Backend._safe_path(backend, name)
    if rel is not None:
        assert not rel.startswith("/"), name
        assert ":" not in rel, name
        assert ".." not in rel.split("/"), name


def test_api_safe_path_accepts_legitimate_repository_paths():
    backend = object.__new__(api.Backend)
    for good in ("README.md", "src/app.py", "a/b/c.txt"):
        assert api.Backend._safe_path(backend, good) == good


def test_file_route_refuses_escapes_and_serves_the_legitimate_file(served):
    srv, _store, state = served
    proj = json.loads((state.parent / "project.json").read_text(encoding="utf-8"))
    repo_path = proj["repo"]
    g = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", repo_path]
    subprocess.run(g + ["checkout", "-q", "-b", "t1"], check=True)
    (Path(repo_path) / "src").mkdir(exist_ok=True)
    (Path(repo_path) / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    subprocess.run(g + ["add", "src"], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "T1: app"], check=True)
    subprocess.run(g + ["checkout", "-q", "main"], check=True)

    code, body, _ = get(srv, "/v1/projects/proj/tasks/T1/file?path=src/app.py")
    assert code == 200 and body["text"].startswith("print('ok')") and body["trust"] == "untrusted"

    def ask(bad: str) -> int:
        return get(srv, "/v1/projects/proj/tasks/T1/file?path=" + urllib.parse.quote(bad, safe=""))[0]

    for bad in API_UNSAFE:
        assert ask(bad) == 400, bad                                        # refused before any git call
    for confined in ("/x", r"\\server\share\x", "CON", "NUL", "COM1", "con.txt", "x.", "x ", r"a/b\c"):
        assert ask(confined) == 404, confined                              # no such path inside the branch


# ------------------------------------------------------------------------------------------ preview surface
@pytest.mark.parametrize("name", _params(UNSAFE_NAMES + DEVICE_NAMES + [LONG_PATH]))
def test_preview_names_refuse_hostile_values(name):
    with pytest.raises(ValueError):
        pv.parse_previews({name: _raw()})


def test_preview_names_accept_legitimate_values():
    for name in ("web", "api-1", "a"):
        assert list(pv.parse_previews({name: _raw()})) == [name]


def test_preview_start_refuses_a_hostile_name_before_launching(tmp_path):
    calls = []

    def launcher(argv, cwd, env):
        calls.append((argv, cwd))
        return _Handle()

    manager = _manager(launcher)
    for bad in UNSAFE_NAMES + DEVICE_NAMES + [LONG_PATH]:
        with pytest.raises(ValueError):
            manager.start("T-1", bad, _spec(), tmp_path)
    assert calls == []                                                     # nothing was ever launched


def test_preview_start_accepts_a_legitimate_name(tmp_path):
    manager = _manager(lambda argv, cwd, env: _Handle())
    record = manager.start("T-1", "web", _spec(), tmp_path)
    assert record["state"] == "ready" and record["task_id"] == "T-1" and record["name"] == "web"


# ---------------------------------------------------------------------------------------- checkpoint surface
#: ``checkpoints.py`` only ``os.stat``s the locator.  These are relative to an empty working directory, so an
#: absent relative path is refused; the empty and over-long values fail the field validation first.
CHECKPOINT_REFUSED = [
    "../x",
    r"..\x",
    "/__dcc_absent_transcript__",
    r"\\?\C:\__dcc_absent_transcript__",
    "COM1",
    "con.txt",
    "file:ads",
    "file::$DATA",
    "x.",
    "x ",
    r"a/b\c",
    "",
    LONG_PATH,
    VERY_LONG_PATH,
]


@pytest.mark.parametrize("locator", _params(CHECKPOINT_REFUSED))
def test_checkpoint_locator_refuses_absent_hostile_paths(conn, repo, transcript, tmp_path, monkeypatch, locator):
    monkeypatch.chdir(tmp_path)                                            # relative paths hit an empty directory
    with pytest.raises(cp.CheckpointRefused):
        make(conn, repo, transcript, transcript_path=locator)


def test_checkpoint_locator_accepts_the_legitimate_transcript(conn, repo, transcript):
    record = make(conn, repo, transcript)
    locator = record["transcript"]["locator"]
    assert locator["exists_at_capture"] is True and locator["path"] == str(transcript)


@pytest.mark.xfail(strict=True, reason="defect: checkpoints.create_anchor, transcript_path='a\\x00b', an embedded "
                                       "NUL reaches os.stat and raises ValueError instead of CheckpointRefused")
def test_checkpoint_locator_nul_byte_is_a_stable_refusal(conn, repo, transcript):
    with pytest.raises(cp.CheckpointRefused):
        make(conn, repo, transcript, transcript_path="a\x00b")


@pytest.mark.xfail(strict=True, reason="defect: checkpoints.create_anchor, '..' / 'NUL' / 'CON', accepted as a "
                                       "transcript locator because only os.stat success is checked, not a regular file")
@pytest.mark.parametrize("locator", ["..", "NUL", "CON"])
def test_checkpoint_locator_refuses_directories_and_devices(conn, repo, transcript, tmp_path, monkeypatch, locator):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(cp.CheckpointRefused):
        make(conn, repo, transcript, transcript_path=locator)
