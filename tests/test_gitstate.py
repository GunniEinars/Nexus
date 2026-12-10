"""CP2 / READY R1: the read-only Git state shown on a project card.

Every repository here is a disposable local one; no network is used (the ``origin`` remote is a bare directory and
the "other side" is a second local clone). Standard library plus the shared ``git`` helper from conftest.
"""
from __future__ import annotations

import sys
from pathlib import Path

from conftest import git

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "command_center"))
import gitstate  # noqa: E402


def make_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    git("init", "-q", "-b", "main", str(repo))
    (repo / "README.md").write_text("synthetic repository\n", encoding="utf-8")
    git("add", "README.md", cwd=repo)
    git("commit", "-q", "-m", "initial", cwd=repo)
    return repo


def commit_file(repo: Path, name: str, text: str, message: str) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    git("add", name, cwd=repo)
    git("commit", "-q", "-m", message, cwd=repo)


# ---------------------------------------------------------------- clean / dirty / detached


def test_clean_repository(tmp_path):
    repo = make_repo(tmp_path)
    s = gitstate.state(repo)
    assert s["branch"] == "main"
    assert s["head"] == git("rev-parse", "--short", "HEAD", cwd=repo).strip()
    assert s["dirty_files"] == 0
    assert s["remote"] == {"name": None, "url": None}
    assert s["upstream"] is None
    assert s["ahead"] is None and s["behind"] is None
    assert s["main"]["exists"] is True
    assert s["integration"]["exists"] is False
    assert s["integration"]["ahead"] is None and s["integration"]["behind"] is None
    assert s["last_fetch_utc"] is None
    assert s["errors"] == []


def test_dirty_counts_tracked_and_untracked_files(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "README.md").write_text("changed\n", encoding="utf-8")
    (repo / "new.txt").write_text("untracked\n", encoding="utf-8")
    sub = repo / "sub"
    sub.mkdir()
    (sub / "a.txt").write_text("a\n", encoding="utf-8")
    (sub / "b.txt").write_text("b\n", encoding="utf-8")

    s = gitstate.state(repo)
    assert s["dirty_files"] == 4  # README.md + new.txt + sub/a.txt + sub/b.txt
    assert s["errors"] == []


def test_detached_head_reports_detached_and_short_commit(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "second.txt", "second\n", "second")
    git("checkout", "-q", "--detach", "HEAD~1", cwd=repo)
    short = git("rev-parse", "--short", "HEAD", cwd=repo).strip()

    s = gitstate.state(repo)
    assert s["branch"] == "detached"
    assert s["head"] == short


# ---------------------------------------------------------------- remote and upstream


def test_origin_with_local_ahead_and_behind(tmp_path):
    repo = make_repo(tmp_path)
    origin = tmp_path / "origin.git"
    git("init", "-q", "--bare", "-b", "main", str(origin))
    git("remote", "add", "origin", str(origin), cwd=repo)
    git("push", "-q", "-u", "origin", "main", cwd=repo)

    # One commit only on the local side.
    commit_file(repo, "local.txt", "local\n", "local work")

    # One commit only on the remote side, via a second local clone.
    other = tmp_path / "other"
    git("clone", "-q", str(origin), str(other))
    commit_file(other, "remote.txt", "remote\n", "remote work")
    git("push", "-q", "origin", "main", cwd=other)
    git("fetch", "-q", "origin", cwd=repo)

    s = gitstate.state(repo)
    assert s["remote"] == {"name": "origin", "url": str(origin)}
    assert s["upstream"] == "origin/main"
    assert s["ahead"] == 1
    assert s["behind"] == 1
    assert s["last_fetch_utc"] is not None
    assert s["last_fetch_utc"].endswith("Z")
    assert s["errors"] == []


def test_missing_remote_is_reported_without_raising(tmp_path):
    repo = make_repo(tmp_path)
    s = gitstate.state(repo)
    assert s["remote"] == {"name": None, "url": None}
    assert s["upstream"] is None
    assert s["errors"] == []


# ---------------------------------------------------------------- integration branch


def test_missing_integration_branch(tmp_path):
    repo = make_repo(tmp_path)
    s = gitstate.state(repo)
    assert s["main"]["exists"] is True
    assert s["integration"] == {"exists": False, "ahead": None, "behind": None}
    assert s["main"]["ahead_of_integration"] is None
    assert s["main"]["behind_integration"] is None


def test_integration_ahead_of_main(tmp_path):
    repo = make_repo(tmp_path)
    git("checkout", "-q", "-b", "nexus/integration", cwd=repo)
    commit_file(repo, "integration.txt", "integration\n", "integration work")
    git("checkout", "-q", "main", cwd=repo)

    s = gitstate.state(repo)
    assert s["integration"]["exists"] is True
    assert s["integration"]["ahead"] == 1
    assert s["integration"]["behind"] == 0
    assert s["main"]["ahead_of_integration"] == 0
    assert s["main"]["behind_integration"] == 1
    assert s["errors"] == []


def test_custom_integration_branch_name(tmp_path):
    repo = make_repo(tmp_path)
    git("checkout", "-q", "-b", "feature/integration", cwd=repo)
    commit_file(repo, "feat.txt", "feat\n", "feature work")
    git("checkout", "-q", "main", cwd=repo)

    s = gitstate.state(repo, integration_branch="feature/integration")
    assert s["integration"]["exists"] is True
    assert s["integration"]["ahead"] == 1
    assert s["integration"]["behind"] == 0


# ---------------------------------------------------------------- degenerate repositories


def test_empty_repository_without_commits(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    git("init", "-q", "-b", "main", str(empty))

    s = gitstate.state(empty)
    assert s["branch"] == "main"
    assert s["head"] is None
    assert s["dirty_files"] == 0
    assert s["upstream"] is None
    assert s["ahead"] is None and s["behind"] is None
    assert s["main"]["exists"] is False
    assert s["integration"]["exists"] is False
    assert any("no commits" in message for message in s["errors"])


def test_not_a_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    s = gitstate.state(plain)
    assert s["branch"] is None
    assert s["dirty_files"] is None
    assert s["remote"] == {"name": None, "url": None}
    assert s["main"]["exists"] is False
    assert s["integration"]["exists"] is False
    assert any("not a Git repository" in message for message in s["errors"])


def test_missing_directory_is_reported_not_raised(tmp_path):
    s = gitstate.state(tmp_path / "does-not-exist")
    assert s["branch"] is None
    assert any("not a Git repository" in message for message in s["errors"])


# ---------------------------------------------------------------- display_url


def test_display_url_strips_https_credentials():
    assert gitstate.display_url("https://user:secret@example.com/owner/repo.git") == \
        "https://example.com/owner/repo.git"
    assert gitstate.display_url("https://token@example.com/owner/repo.git") == \
        "https://example.com/owner/repo.git"
    assert gitstate.display_url("http://user:pass@example.com/owner/repo") == \
        "http://example.com/owner/repo"


def test_display_url_leaves_ssh_forms_intact():
    for url in ("git@github.com:owner/repo.git", "ssh://git@github.com/owner/repo.git",
                "git://github.com/owner/repo.git"):
        assert gitstate.display_url(url) == url


def test_state_remote_url_is_free_of_credentials(tmp_path):
    repo = make_repo(tmp_path)
    secret_url = "https://user:supersecret@example.com/owner/repo.git"
    git("remote", "add", "origin", secret_url, cwd=repo)

    s = gitstate.state(repo)
    assert s["remote"]["name"] == "origin"
    assert s["remote"]["url"] == "https://example.com/owner/repo.git"
    assert "supersecret" not in s["remote"]["url"]


# ---------------------------------------------------------------- read-only guarantee


def test_repository_is_unchanged_after_state(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "README.md").write_text("changed\n", encoding="utf-8")
    (repo / "untracked.txt").write_text("untracked\n", encoding="utf-8")
    git_dir = repo / ".git"

    before_status = git("status", "--porcelain", "--untracked-files=all", cwd=repo)
    before_refs = git("for-each-ref", "--format=%(refname) %(objectname)", cwd=repo)
    before_head = git("rev-parse", "HEAD", cwd=repo)
    before_index_mtime = (git_dir / "index").stat().st_mtime_ns

    gitstate.state(repo)

    after_index_mtime = (git_dir / "index").stat().st_mtime_ns
    after_status = git("status", "--porcelain", "--untracked-files=all", cwd=repo)
    after_refs = git("for-each-ref", "--format=%(refname) %(objectname)", cwd=repo)
    after_head = git("rev-parse", "HEAD", cwd=repo)

    assert after_status == before_status
    assert after_refs == before_refs
    assert after_head == before_head
    assert after_index_mtime == before_index_mtime  # --no-optional-locks: no index refresh write
