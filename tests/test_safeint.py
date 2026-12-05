"""Safe integration from an untrusted agent clone (ISO §5; D73). Adversarial tests on scratch repositories only; each
refusal is paired with the legitimate path (D26)."""
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Low-integrity upload-pack is Windows-only")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import lowil  # noqa: E402
import safeint  # noqa: E402


def git(cwd, *a, check=True):
    r = subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True)
    if check:
        assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture
def repos(tmp_path):
    trusted = tmp_path / "trusted"
    trusted.mkdir()
    git(trusted, "init", "-q", "-b", "main")
    git(trusted, "config", "user.email", "t@example.invalid")
    git(trusted, "config", "user.name", "t")
    (trusted / "src").mkdir()
    (trusted / "src" / "a.py").write_text("a = 1\n")
    git(trusted, "add", ".")
    git(trusted, "commit", "-q", "-m", "init")
    base = git(trusted, "rev-parse", "HEAD")
    agents = tmp_path / "agents"
    agents.mkdir()
    lowil.set_label(agents, "LW", no_write_up=True)
    clone = agents / "clone"
    git(tmp_path, "clone", "-q", "--no-local", str(trusted), str(clone))
    git(clone, "config", "user.email", "agent@example.invalid")
    git(clone, "config", "user.name", "agent")
    git(clone, "checkout", "-q", "-b", "task-x")
    return trusted, clone, base, tmp_path


def commit(clone, path, text="x\n"):
    p = clone / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    git(clone, "add", path)
    git(clone, "commit", "-q", "-m", f"change {path}")


def test_legitimate_change_is_fetched_inspected_and_merged(repos):
    trusted, clone, base, _ = repos
    commit(clone, "src/b.py", "b = 2\n")
    out = safeint.integrate(trusted, clone, "task-x", "X1", base, write_scope=["src/"])
    assert (trusted / "src" / "b.py").read_text() == "b = 2\n"
    assert git(trusted, "rev-parse", "HEAD") == out["merged"]


def test_clone_config_payload_does_not_run_at_medium(repos):
    """A clone's core.fsmonitor/packObjectsHook payload must not run during integration. Positive control: plain git
    at Medium inside the clone DOES run it, which is why the supervisor never does that."""
    trusted, clone, base, tmp = repos
    medium = tmp / "medium-only"
    medium.mkdir()
    marker = medium / "pwned.txt"
    payload = f'cmd /c echo pwned> "{marker}"'
    commit(clone, "src/c.py")                             # agent work first: the test's own git must not trip it
    git(clone, "config", "core.fsmonitor", payload)
    git(clone, "config", "uploadpack.packObjectsHook", payload)
    assert not marker.exists()
    safeint.integrate(trusted, clone, "task-x", "X2", base, write_scope=["src/"])
    assert (trusted / "src" / "c.py").exists()
    assert not marker.exists()
    git(clone, "status", check=False)                     # positive control: the payload is real
    assert marker.exists()


@pytest.mark.parametrize("kind", ["symlink", "gitlink", ".gitattributes", ".gitmodules", "scope"])
def test_dangerous_changes_are_refused_and_nothing_is_merged(repos, kind):
    trusted, clone, base, _ = repos
    if kind == "symlink":
        blob = subprocess.run(["git", "-C", str(clone), "hash-object", "-w", "--stdin"], input="../../outside",
                              capture_output=True, text=True).stdout.strip()
        git(clone, "update-index", "--add", "--cacheinfo", f"120000,{blob},src/link")
        git(clone, "commit", "-q", "-m", "symlink")
    elif kind == "gitlink":
        git(clone, "update-index", "--add", "--cacheinfo", f"160000,{base},src/sub")
        git(clone, "commit", "-q", "-m", "gitlink")
    elif kind == "scope":
        commit(clone, "other/evil.py")
    else:
        commit(clone, f"src/{kind}", "* filter=lfs\n")
    head_before = git(trusted, "rev-parse", "HEAD")
    with pytest.raises(safeint.IntegrationRefused):
        safeint.integrate(trusted, clone, "task-x", "X3", base, write_scope=["src/"])
    assert git(trusted, "rev-parse", "HEAD") == head_before


@pytest.mark.parametrize("branch", ["../main", "-upload-pack=x", "a b", "refs/../../x"])
def test_unsafe_branch_names_are_refused(repos, branch):
    trusted, clone, base, _ = repos
    with pytest.raises(safeint.IntegrationRefused):
        safeint.fetch_untrusted(trusted, clone, branch, "X4")


def test_in_scope_rule():
    import scope
    assert scope.in_scope("src/a.py", ["src/"])
    assert scope.in_scope("reports/T.md", ["src/"])
    assert not scope.in_scope("srcx/a.py", ["src/"])
    assert scope.in_scope("units/p.py", ["units/*.py"])
