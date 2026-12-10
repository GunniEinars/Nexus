"""R1CA: create a brand-new local Git project (folder, git init, starter .gitignore/README, first commit as the
owner). Every refusal is paired with the legitimate path (D26). Scratch repositories under ``tmp_path`` only; no
network, no GitHub, no global/system git configuration is changed."""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import newproject  # noqa: E402

AUTHOR = "Ada Lovelace"
EMAIL = "ada@example.invalid"

TEMPLATE_MARKERS = {
    "python": "__pycache__/",
    "node": "node_modules/",
    "android": ".gradle/",
    "rust": "/target/",
    "dotnet": "bin/",
    "generic": "build/",
}


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=newproject._git_env())


def git(cwd, *args):
    result = _git(cwd, *args)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def create(parent, name, **kw):
    kw.setdefault("author_name", AUTHOR)
    kw.setdefault("author_email", EMAIL)
    return newproject.create(parent, name, **kw)


@pytest.mark.parametrize("template", sorted(newproject.TEMPLATES))
def test_create_each_template(tmp_path, template):
    parent = tmp_path / "projects"
    parent.mkdir()
    result = create(parent, f"demo-{template}", template=template, description=f"A {template} starter.")

    target = parent / f"demo-{template}"
    assert result["path"] == str(target)
    assert target.is_dir()
    assert result["files"] == [".gitignore", "README.md"]

    ignore = (target / ".gitignore").read_text(encoding="utf-8")
    assert TEMPLATE_MARKERS[template] in ignore
    for shared in (".DS_Store", "Thumbs.db", ".vscode/", ".idea/"):
        assert shared in ignore

    readme = (target / "README.md").read_text(encoding="utf-8")
    assert readme == f"# demo-{template}\n\nA {template} starter.\n"

    assert result["branch"] == "main"
    assert git(target, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(target, "rev-list", "--count", "HEAD") == "1"
    assert result["commit"] == git(target, "rev-parse", "HEAD")
    assert git(target, "status", "--porcelain") == ""
    assert git(target, "log", "-1", "--format=%an%n%ae%n%cn%n%ce") == "\n".join([AUTHOR, EMAIL, AUTHOR, EMAIL])


def test_readme_has_no_description_when_none_is_given(tmp_path):
    create(tmp_path, "plain")
    assert (tmp_path / "plain" / "README.md").read_text(encoding="utf-8") == "# plain\n"


def test_custom_default_branch_and_description(tmp_path):
    result = create(tmp_path, "custom", default_branch="trunk", description="Hello world.")
    target = tmp_path / "custom"
    assert result["branch"] == "trunk"
    assert git(target, "rev-parse", "--abbrev-ref", "HEAD") == "trunk"
    assert (target / "README.md").read_text(encoding="utf-8") == "# custom\n\nHello world.\n"


def test_identity_comes_from_the_environment_not_git_config(tmp_path):
    create(tmp_path, "identity")
    target = tmp_path / "identity"
    assert git(target, "log", "-1", "--format=%an <%ae> | %cn <%ce>") == \
        f"{AUTHOR} <{EMAIL}> | {AUTHOR} <{EMAIL}>"
    assert _git(target, "config", "--local", "--get", "user.name").returncode != 0
    assert _git(target, "config", "--local", "--get", "user.email").returncode != 0


def test_a_global_identity_is_not_used_and_not_changed(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    global_config = home / ".gitconfig"
    global_config.write_text("[user]\n\tname = Wrong Person\n\temail = wrong@example.invalid\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))

    create(tmp_path, "global-ignored")

    target = tmp_path / "global-ignored"
    assert git(target, "config", "--global", "--get", "user.name") == "Wrong Person"   # the global config is read
    assert git(target, "log", "-1", "--format=%an <%ae>") == f"{AUTHOR} <{EMAIL}>"     # but not used
    assert global_config.read_text(encoding="utf-8").count("Wrong Person") == 1         # and not rewritten


def test_user_init_template_hooks_are_not_copied_or_run(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home).mkdir()
    template = tmp_path / "template"
    hooks = template / "hooks"
    hooks.mkdir(parents=True)
    marker = tmp_path / "hook-ran.txt"
    (hooks / "post-commit").write_text(f"#!/bin/sh\necho ran > '{marker.as_posix()}'\n", encoding="utf-8")
    (home / ".gitconfig").write_text(f"[init]\n\ttemplateDir = {template.as_posix()}\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))

    create(tmp_path, "no-hooks")

    target = tmp_path / "no-hooks"
    assert git(target, "rev-list", "--count", "HEAD") == "1"
    assert not (target / ".git" / "hooks" / "post-commit").exists()
    assert not marker.exists()


@pytest.mark.parametrize("name", ["", " leading", "-dash", "bad/name", "bad\\name", "bad!", "a" * 65, "na\nme"])
def test_invalid_names_are_refused(tmp_path, name):
    problems = newproject.validate(tmp_path, name)
    assert any("must be 1 to 64 characters" in problem for problem in problems)


@pytest.mark.parametrize("name", ["trailing ", "trailing."])
def test_a_name_may_not_end_with_a_space_or_dot(tmp_path, name):
    problems = newproject.validate(tmp_path, name)
    assert any("must not end with a space or a dot" in problem for problem in problems)


@pytest.mark.parametrize("name", ["CON", "con", "PRN", "aux", "NUL", "COM1", "com9", "LPT1", "lpt9", "CON.txt"])
def test_reserved_windows_names_are_refused(tmp_path, name):
    problems = newproject.validate(tmp_path, name)
    assert any("reserved Windows name" in problem for problem in problems)


def test_a_missing_parent_is_refused(tmp_path):
    problems = newproject.validate(tmp_path / "missing", "project")
    assert any("does not exist" in problem for problem in problems)


def test_a_parent_that_is_a_file_is_refused(tmp_path):
    parent_file = tmp_path / "parent.txt"
    parent_file.write_text("not a folder", encoding="utf-8")
    problems = newproject.validate(parent_file, "project")
    assert any("is not a folder" in problem for problem in problems)


def test_an_existing_non_empty_target_is_refused(tmp_path):
    target = tmp_path / "taken"
    target.mkdir()
    keep = target / "keep.txt"
    keep.write_text("keep me", encoding="utf-8")
    problems = newproject.validate(tmp_path, "taken")
    assert any("already exists and is not empty" in problem for problem in problems)
    assert [p.name for p in target.iterdir()] == ["keep.txt"]


def test_an_existing_file_as_target_is_refused(tmp_path):
    target = tmp_path / "afile"
    target.write_text("file", encoding="utf-8")
    problems = newproject.validate(tmp_path, "afile")
    assert any("already exists and is not a folder" in problem for problem in problems)


def test_a_parent_inside_an_existing_repository_is_refused(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    problems = newproject.validate(repo, "child")
    assert any("inside an existing Git work tree" in problem for problem in problems)
    with pytest.raises(newproject.ProjectRefused) as refused:
        create(repo, "child")
    assert refused.value.problems
    assert not (repo / "child").exists()


@pytest.mark.parametrize("name", ["my-project", "my_project", "My Project 1", "a.b-c", "COM10", "x" * 64])
def test_legitimate_names_are_accepted(tmp_path, name):
    assert newproject.validate(tmp_path, name) == []


def test_an_existing_empty_folder_is_accepted_and_used(tmp_path):
    target = tmp_path / "empty"
    target.mkdir()
    assert newproject.validate(tmp_path, "empty") == []
    result = create(tmp_path, "empty")
    assert result["path"] == str(target)
    assert (target / ".git").is_dir() and (target / "README.md").is_file()
    assert git(target, "rev-list", "--count", "HEAD") == "1"


@pytest.mark.parametrize("name", ["bad/name", "CON", "x."])
def test_create_refuses_without_creating_anything(tmp_path, name):
    with pytest.raises(newproject.ProjectRefused) as refused:
        create(tmp_path, name)
    assert refused.value.problems
    assert not (tmp_path / name).exists()


def test_an_unknown_template_is_refused_without_creating_anything(tmp_path):
    with pytest.raises(newproject.ProjectRefused) as refused:
        create(tmp_path, "no-template", template="unknown")
    assert any("Unknown template" in problem for problem in refused.value.problems)
    assert not (tmp_path / "no-template").exists()


def test_an_existing_non_empty_folder_is_left_untouched(tmp_path):
    target = tmp_path / "occupied"
    target.mkdir()
    keep = target / "keep.txt"
    keep.write_text("keep me", encoding="utf-8")
    with pytest.raises(newproject.ProjectRefused):
        create(tmp_path, "occupied")
    assert [p.name for p in target.iterdir()] == ["keep.txt"]
    assert keep.read_text(encoding="utf-8") == "keep me"


def test_failure_after_the_folder_is_created_removes_only_that_folder(tmp_path, monkeypatch):
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    keep = sibling / "keep.txt"
    keep.write_text("keep me", encoding="utf-8")
    calls = []

    def failing_commit(target, message, env):
        calls.append((target, message))
        raise RuntimeError("commit step failed")

    monkeypatch.setattr(newproject, "_commit", failing_commit)
    with pytest.raises(newproject.ProjectCreationFailed) as failed:
        create(tmp_path, "new-project")

    assert "commit step failed" in str(failed.value)
    assert calls and calls[0][1] == "Start new-project"
    assert not (tmp_path / "new-project").exists()
    assert sibling.is_dir()
    assert keep.read_text(encoding="utf-8") == "keep me"


def test_failure_in_a_pre_existing_empty_folder_leaves_it_empty(tmp_path, monkeypatch):
    target = tmp_path / "empty-existing"
    target.mkdir()

    def failing_commit(target_path, message, env):
        raise RuntimeError("commit step failed")

    monkeypatch.setattr(newproject, "_commit", failing_commit)
    with pytest.raises(newproject.ProjectCreationFailed):
        create(tmp_path, "empty-existing")

    assert target.is_dir()
    assert list(target.iterdir()) == []
