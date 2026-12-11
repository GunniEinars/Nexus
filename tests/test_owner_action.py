"""FINISH_PLAN G3/G5: owner actions from the app (merge to main, push main, switch the principal's Claude account),
validated, audited and never overwriting the owner's work."""
import json
import subprocess
from pathlib import Path

import pytest

import owner_action as oa

GID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(repo, *a, check=True):
    return subprocess.run(["git", "-C", str(repo), *GID, *a], check=check, capture_output=True, text=True)


def project(tmp_path, *, conflict=False, base="nexus/integration"):
    root, repo = tmp_path / "data", tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("base\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "nexus/integration")
    (repo / "a.txt").write_text("nexus\n", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "nexus")
    git(repo, "checkout", "-q", "main")
    if conflict:
        (repo / "a.txt").write_text("owner\n", encoding="utf-8")
        git(repo, "commit", "-q", "-am", "owner")
    d = root / "projects" / "p1"
    d.mkdir(parents=True)
    (d / "command_center.json").write_text(json.dumps({"repo": str(repo), "base_branch": base}), encoding="utf-8")
    return root, repo


def audit(root):
    return [json.loads(line) for line in (root / "owner-actions.jsonl").read_text(encoding="utf-8").splitlines()]


def test_merge_integration_merges_a_clean_branch_and_audits(tmp_path):
    root, repo = project(tmp_path)
    r = oa.run(root, {"action": "merge_integration", "project_id": "p1", "args": "{}"})
    assert r["ok"] is True and "Merged" in r["message"]
    assert (repo / "a.txt").read_text(encoding="utf-8") == "nexus\n"
    assert audit(root)[-1]["action"] == "merge_integration" and audit(root)[-1]["ok"] is True


def test_merge_integration_refuses_conflicts_and_keeps_the_owners_main(tmp_path):
    root, repo = project(tmp_path, conflict=True)
    head = git(repo, "rev-parse", "main").stdout.strip()
    r = oa.run(root, {"action": "merge_integration", "project_id": "p1", "args": {}})
    assert r["ok"] is False and "changed both on main and by NEXUS" in r["message"]
    assert git(repo, "rev-parse", "main").stdout.strip() == head
    assert (repo / "a.txt").read_text(encoding="utf-8") == "owner\n"


def test_merge_integration_refuses_when_main_moved_since_the_owner_looked(tmp_path):
    root, repo = project(tmp_path)
    old = git(repo, "rev-parse", "main").stdout.strip()
    (repo / "b.txt").write_text("later\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "owner later")
    r = oa.run(root, {"action": "merge_integration", "project_id": "p1", "args": {"expected_main": old}})
    assert r["ok"] is False and "moved" in r["message"]


def remote_pair(tmp_path, root, repo):
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "-q", "-u", "origin", "main")
    return bare


def test_push_main_pushes_only_new_main_commits_to_its_upstream(tmp_path):
    root, repo = project(tmp_path)
    bare = remote_pair(tmp_path, root, repo)
    assert oa.run(root, {"action": "push_main", "project_id": "p1", "args": {}})["message"].startswith("Nothing to push")
    (repo / "c.txt").write_text("c\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "c")
    r = oa.run(root, {"action": "push_main", "project_id": "p1", "args": {}})
    assert r["ok"] is True and r["details"]["commits"] == 1
    assert subprocess.run(["git", "-C", str(bare), "rev-parse", "main"], capture_output=True, text=True).stdout.strip() \
        == git(repo, "rev-parse", "main").stdout.strip()
    branches = subprocess.run(["git", "-C", str(bare), "branch"], capture_output=True, text=True).stdout
    assert "integration" not in branches                                # never another branch


def test_push_main_refuses_when_behind_and_without_upstream(tmp_path):
    root, repo = project(tmp_path)
    assert "no upstream" in oa.run(root, {"action": "push_main", "project_id": "p1", "args": {}})["message"]
    bare = remote_pair(tmp_path, root, repo)
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(bare), str(other)], check=True, capture_output=True)
    (other / "d.txt").write_text("d\n", encoding="utf-8")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "d")
    git(other, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    r = oa.run(root, {"action": "push_main", "project_id": "p1", "args": {}})
    assert r["ok"] is False and "behind" in r["message"]               # never forced


def test_switch_account_needs_a_signed_in_folder_and_never_reads_the_credentials(tmp_path, monkeypatch):
    root = tmp_path / "data"
    (root / "claude" / "team").mkdir(parents=True)
    (root / "claude" / "personal").mkdir(parents=True)
    cred = root / "claude" / "team" / ".credentials.json"
    cred.write_text("SECRET-DO-NOT-READ", encoding="utf-8")
    real_open = open

    def guarded_open(f, *a, **k):
        assert ".credentials" not in str(f), "the credentials file must never be opened"
        return real_open(f, *a, **k)
    monkeypatch.setattr("builtins.open", guarded_open)
    r = oa.run(root, {"action": "switch_claude_account", "args": {"name": "personal"}})
    assert r["ok"] is False and "not signed in" in r["message"]
    r = oa.run(root, {"action": "switch_claude_account", "args": {"name": "team"}})
    assert r["ok"] is True
    assert json.loads((root / "config.json").read_text(encoding="utf-8"))["principal_claude_config_dir"] == \
        str(root / "claude" / "team")
    assert "SECRET" not in (root / "owner-actions.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("req, why", [
    ({"action": "rm_rf", "project_id": "p1", "args": {}}, "unknown owner action"),
    ({"action": "merge_integration", "project_id": "../x", "args": {}}, "invalid project id"),
    ({"action": "merge_integration", "project_id": "p1", "args": "not json"}, "invalid arguments"),
    ({"action": "switch_claude_account", "args": {"name": "..\\team"}}, "invalid account name"),
    ({"action": "create_project", "args": {"mode": "new", "id": "x1", "github_private_repo": True}},
     "not available yet"),
    ({"action": "create_project", "args": {"mode": "clone", "id": "x2", "parent": "C:\\", "name": "x",
                                            "url": "file:///C:/secret"}}, "https:// or git@"),
    ({"action": "create_project", "args": {"mode": "existing", "id": "Bad Id", "path": "C:\\"}}, "project id"),
])
def test_invalid_requests_are_refused_and_audited(tmp_path, req, why):
    root, _ = project(tmp_path)
    r = oa.run(root, req)
    assert r["ok"] is False and why in r["message"]
    assert audit(root)[-1]["ok"] is False


def test_the_launcher_refuses_owner_actions_from_agents(tmp_path, monkeypatch):
    import dcc
    monkeypatch.setenv("ADCC_ROLE", "principal")
    with pytest.raises(SystemExit, match="owner controls it"):
        dcc.main(["owner-action"])


@pytest.fixture
def clis(monkeypatch):
    import dcc
    monkeypatch.setattr(dcc, "find_cli", lambda name: [f"C:/tools/{name}.exe"])


def test_create_project_registers_an_existing_repository_with_its_integration_branch(tmp_path, clis):
    root, repo = project(tmp_path)
    git(repo, "branch", "-D", "nexus/integration")
    r = oa.run(root, {"action": "create_project", "args": {"mode": "existing", "id": "mine", "path": str(repo),
                      "test_command": "python -m pytest", "auto_principal": True}})
    assert r["ok"] is True, r
    assert git(repo, "rev-parse", "--verify", "refs/heads/nexus/integration").returncode == 0
    cfg = json.loads((root / "projects" / "mine" / "command_center.json").read_text(encoding="utf-8"))
    assert cfg["base_branch"] == "nexus/integration" and cfg["test_command"] == "python -m pytest"
    assert cfg["runtime"]["auto_architect"] is True and cfg["runtime"]["security_profile"] == "restricted-workers"
    again = oa.run(root, {"action": "create_project", "args": {"mode": "existing", "id": "other", "path": str(repo)}})
    assert again["ok"] is False and "already registered" in again["message"]


def test_create_project_starts_a_brand_new_project(tmp_path, clis):
    root = tmp_path / "data"
    parent = tmp_path / "build"
    parent.mkdir()
    r = oa.run(root, {"action": "create_project", "args": {"mode": "new", "id": "fresh", "parent": str(parent),
                                                            "name": "fresh-app"}})
    assert r["ok"] is True, r
    assert (parent / "fresh-app" / ".git").is_dir()
    assert (root / "projects" / "fresh" / "project.json").is_file()


def test_create_project_refuses_a_folder_that_is_not_a_repository(tmp_path, clis):
    root = tmp_path / "data"
    plain = tmp_path / "plain"
    plain.mkdir()
    r = oa.run(root, {"action": "create_project", "args": {"mode": "existing", "id": "plain", "path": str(plain)}})
    assert r["ok"] is False and "not a Git repository" in r["message"]
    assert not (root / "projects" / "plain").exists()
