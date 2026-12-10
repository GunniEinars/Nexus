"""CP3 / R13: the integration -> main merge engine.

Each refusal is tested together with the legitimate path (D26): the clean merge creates the two-parent commit with
trailers and identities and updates the checkout; conflicts, a stale expectation, a mid-merge move, a dirty checkout
and an invalid ref name are all refused without changing refs, index or files.
"""
import subprocess

import pytest

import integrate_flow as fl
from conftest import git

TRAILERS = {"Nexus-Task": "R13", "Reviewed-by": "Ada <ada@example.invalid>"}
IDENT = {"author_name": "Ada Lovelace", "author_email": "ada@example.invalid",
         "committer_name": "Bob Committer", "committer_email": "bob@example.invalid"}


def _init(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git("init", "-q", "-b", "main", str(repo))
    (repo / "base.txt").write_text("base\n", encoding="utf-8")
    git("add", "base.txt", cwd=repo)
    git("commit", "-q", "-m", "base", cwd=repo)
    return repo


def _commit(repo, files: dict, message: str, branch: str | None = None) -> str:
    if branch:
        git("checkout", "-q", "-b", branch, cwd=repo)
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    git("add", "-A", cwd=repo)
    git("commit", "-q", "-m", message, cwd=repo)
    return git("rev-parse", "HEAD", cwd=repo).strip()


def _clean_divergence(repo) -> tuple[str, str]:
    """main and nexus/integration each gain one file; returns (main head, integration head)."""
    integration = _commit(repo, {"feature.txt": "feature\n"}, "feature", branch="nexus/integration")
    git("checkout", "-q", "main", cwd=repo)
    main = _commit(repo, {"other.txt": "other\n"}, "other")
    return main, integration


def _conflicted(repo) -> tuple[str, str]:
    """Both branches rewrite the same file; returns (main head, integration head)."""
    (repo / "conflict.txt").write_text("base\n", encoding="utf-8")
    git("add", "-A", cwd=repo)
    git("commit", "-q", "-m", "seed conflict file", cwd=repo)
    integration = _commit(repo, {"conflict.txt": "integration\n"}, "integration edit",
                          branch="nexus/integration")
    git("checkout", "-q", "main", cwd=repo)
    main = _commit(repo, {"conflict.txt": "main\n"}, "main edit")
    return main, integration


def _merge(repo, integration="nexus/integration", **kw):
    kw.setdefault("message", "Merge nexus/integration into main")
    kw.setdefault("trailers", TRAILERS)
    kw.update(IDENT)
    return fl.merge(repo, integration, "main", **kw)


def test_clean_merge_makes_a_two_parent_commit_with_trailers_and_updates_the_checkout(tmp_path):
    repo = _init(tmp_path)
    main_before, integration = _clean_divergence(repo)

    out = _merge(repo)

    assert out["merged"] is True
    new = git("rev-parse", "main", cwd=repo).strip()
    assert out["commit"] == new
    assert set(out["files_changed"]) == {"feature.txt"}
    parents = git("rev-list", "--parents", "-n", "1", new, cwd=repo).split()
    assert parents == [new, main_before, integration]
    identity = git("log", "-1", "--format=%an%n%ae%n%cn%n%ce", new, cwd=repo).splitlines()
    assert identity == [IDENT["author_name"], IDENT["author_email"],
                        IDENT["committer_name"], IDENT["committer_email"]]
    body = git("log", "-1", "--format=%B", new, cwd=repo)
    assert "Merge nexus/integration into main" in body
    assert "Nexus-Task: R13" in body
    assert "Reviewed-by: Ada <ada@example.invalid>" in body
    assert (repo / "feature.txt").read_text(encoding="utf-8") == "feature\n"
    assert (repo / "other.txt").read_text(encoding="utf-8") == "other\n"
    assert git("status", "--porcelain", cwd=repo).strip() == ""


def test_status_reports_ahead_behind_conflicts_and_dirty_without_changing_anything(tmp_path):
    repo = _init(tmp_path)
    _conflicted(repo)

    st = fl.status(repo, "nexus/integration")
    assert st["ahead"] == 1 and st["behind"] == 1
    assert st["main_checked_out"] is True
    assert st["dirty"] is False
    assert st["conflicts"] == ["conflict.txt"]
    (repo / "scratch.txt").write_text("untracked\n", encoding="utf-8")
    assert fl.status(repo, "nexus/integration")["dirty"] is True


def test_conflicts_are_reported_and_refs_index_and_files_are_untouched(tmp_path):
    repo = _init(tmp_path)
    main_before, integration_before = _conflicted(repo)
    status_before = git("status", "--porcelain", cwd=repo)
    tree_before = git("rev-parse", "main^{tree}", cwd=repo).strip()

    out = _merge(repo)

    assert out["merged"] is False
    assert out["conflicts"] == ["conflict.txt"]
    assert git("rev-parse", "main", cwd=repo).strip() == main_before
    assert git("rev-parse", "nexus/integration", cwd=repo).strip() == integration_before
    assert git("rev-parse", "HEAD", cwd=repo).strip() == main_before
    assert git("rev-parse", "main^{tree}", cwd=repo).strip() == tree_before
    assert git("status", "--porcelain", cwd=repo) == status_before
    assert (repo / "conflict.txt").read_text(encoding="utf-8") == "main\n"


def test_a_stale_expectation_after_the_owner_moved_main_is_refused_and_nothing_is_lost(tmp_path):
    repo = _init(tmp_path)
    main_before, _integration = _clean_divergence(repo)
    owner = _commit(repo, {"owner.txt": "owner work\n"}, "owner commit")

    out = _merge(repo, expected_main=main_before)

    assert out["merged"] is False
    assert "moved" in out["reason"]
    assert git("rev-parse", "main", cwd=repo).strip() == owner
    assert (repo / "owner.txt").read_text(encoding="utf-8") == "owner work\n"
    assert not (repo / "feature.txt").exists()


def test_a_move_during_the_merge_fails_the_compare_and_swap(tmp_path, monkeypatch):
    repo = _init(tmp_path)
    main_before, _integration = _clean_divergence(repo)
    real = fl._merge_tree

    def racing_merge_tree(path, main_oid, integration_oid):
        conflicts, tree = real(path, main_oid, integration_oid)
        _commit(repo, {"owner.txt": "owner work\n"}, "owner commit during merge")
        return conflicts, tree

    monkeypatch.setattr(fl, "_merge_tree", racing_merge_tree)
    out = _merge(repo)

    assert out["merged"] is False
    assert "moved" in out["reason"]
    owner = git("rev-parse", "main", cwd=repo).strip()
    assert owner != main_before
    assert (repo / "owner.txt").read_text(encoding="utf-8") == "owner work\n"
    assert not (repo / "feature.txt").exists()


@pytest.mark.parametrize("change", ["untracked", "modified"])
def test_a_dirty_checkout_of_main_is_refused(tmp_path, change):
    repo = _init(tmp_path)
    main_before, integration_before = _clean_divergence(repo)
    if change == "untracked":
        (repo / "scratch.txt").write_text("scratch\n", encoding="utf-8")
    else:
        (repo / "base.txt").write_text("owner edit\n", encoding="utf-8")

    out = _merge(repo)

    assert out["merged"] is False
    assert "uncommitted changes" in out["reason"]
    assert git("rev-parse", "main", cwd=repo).strip() == main_before
    assert git("rev-parse", "nexus/integration", cwd=repo).strip() == integration_before
    assert not (repo / "feature.txt").exists()


def test_an_owner_edit_after_the_dirty_check_is_never_reset(tmp_path, monkeypatch):
    """The dirty check runs before the commit is built; an owner edit made in that gap must survive byte-for-byte
    when read-tree then refuses, and only the ref may be moved back."""
    repo = _init(tmp_path)
    _integration = _commit(repo, {"base.txt": "integration\n"}, "integration edits base",
                           branch="nexus/integration")
    git("checkout", "-q", "main", cwd=repo)
    main_before = _commit(repo, {"other.txt": "other\n"}, "main adds other")

    def clean_but_edited(_repo):
        (repo / "base.txt").write_bytes(b"owner edit\n")
        return ""                                              # the dirty check says the checkout is clean

    monkeypatch.setattr(fl, "_porcelain", clean_but_edited)
    out = _merge(repo)

    assert out["merged"] is False
    assert "overwritten" in out["reason"]
    assert (repo / "base.txt").read_bytes() == b"owner edit\n"
    assert git("rev-parse", "main", cwd=repo).strip() == main_before
    assert "base.txt" in git("status", "--porcelain", cwd=repo)


def test_merge_with_main_not_checked_out_advances_the_ref_only(tmp_path):
    repo = _init(tmp_path)
    main_before, integration = _clean_divergence(repo)
    _commit(repo, {"side.txt": "side\n"}, "side branch", branch="side")

    out = _merge(repo)

    assert out["merged"] is True
    assert git("symbolic-ref", "--short", "HEAD", cwd=repo).strip() == "side"
    assert git("rev-parse", "main", cwd=repo).strip() == out["commit"]
    assert git("rev-parse", "side", cwd=repo).strip() != integration
    assert not (repo / "feature.txt").exists()                       # the side checkout was left alone
    assert git("show", "main:feature.txt", cwd=repo) == "feature\n"
    assert fl.status(repo, "nexus/integration")["main_checked_out"] is False


@pytest.mark.parametrize("bad", ["-x", "bad..name", "foo~1", "", "a b", "HEAD"])
def test_check_ref_refuses_invalid_branch_names(bad):
    with pytest.raises(fl.Refused):
        fl.check_ref(bad)


def test_merge_and_status_refuse_invalid_ref_names_without_changing_anything(tmp_path):
    repo = _init(tmp_path)
    before = git("rev-parse", "main", cwd=repo).strip()

    out = _merge(repo, integration="bad..name")

    assert out["merged"] is False and out["conflicts"] == []
    assert git("rev-parse", "main", cwd=repo).strip() == before
    with pytest.raises(fl.Refused):
        fl.status(repo, "bad..name")


def test_the_merge_runs_git_without_a_shell(tmp_path, monkeypatch):
    repo = _init(tmp_path)
    _clean_divergence(repo)
    seen = []
    real = subprocess.run

    def recording_run(cmd, *args, **kwargs):
        seen.append(cmd)
        assert kwargs.get("shell") is not True
        return real(cmd, *args, **kwargs)

    monkeypatch.setattr(fl.subprocess, "run", recording_run)
    assert _merge(repo)["merged"] is True
    assert seen and all(isinstance(cmd, list) for cmd in seen)
