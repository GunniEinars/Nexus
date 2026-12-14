"""Task preconditions (preconditions.py): read-only filesystem checks before dispatch (P1, lesson of R01/R03).

Every refusal is a plain-English problem in the result, never an exception. Tests cover the normal path and every
refusal or edge case named in the assignment (D26).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from preconditions import check


@pytest.fixture
def roots(tmp_path):
    repo = tmp_path / "repo"
    research = tmp_path / "research"
    repo.mkdir()
    research.mkdir()
    return {"repo": repo, "research": research}


def _reasons(result):
    return [item["reason"] for item in result["missing"]]


# --------------------------------------------------------------------------- normal paths


def test_existing_file_passes(roots):
    (roots["repo"] / "docs").mkdir()
    (roots["repo"] / "docs" / "plan.md").write_text("x", encoding="utf-8")
    result = check(["docs/plan.md"], roots)
    assert result == {"ok": True, "missing": [], "checked": 1}


def test_existing_dir_passes(roots):
    (roots["repo"] / "src").mkdir()
    result = check([{"path": "src", "root": "repo", "kind": "dir"}], roots)
    assert result == {"ok": True, "missing": [], "checked": 1}


def test_dir_meets_min_files_recursively_and_stops_early(roots):
    research = roots["research"]
    (research / "a").mkdir()
    (research / "a" / "one.txt").write_text("1", encoding="utf-8")
    (research / "b").mkdir()
    (research / "b" / "two.txt").write_text("2", encoding="utf-8")
    (research / "three.txt").write_text("3", encoding="utf-8")
    result = check([{"path": ".", "root": "research", "kind": "dir", "min_files": 3}], roots)
    assert result["ok"] is True
    assert result["checked"] == 1


def test_defaults_use_repo_root_and_any_kind(roots):
    (roots["repo"] / "file.txt").write_text("x", encoding="utf-8")
    (roots["repo"] / "folder").mkdir()
    result = check([{"path": "file.txt"}, {"path": "folder"}, {"path": "folder", "min_files": 0}], roots)
    assert result == {"ok": True, "missing": [], "checked": 3}


# --------------------------------------------------------------------------- missing and size


def test_missing_file_reported(roots):
    result = check(["docs/missing.md"], roots)
    assert result["ok"] is False
    assert result["checked"] == 1
    assert result["missing"][0]["requires"] == "docs/missing.md"
    assert "does not exist" in result["missing"][0]["reason"]
    assert "'repo'" in result["missing"][0]["reason"]


def test_dir_below_min_files_reported(roots):
    """R01/R03 lesson: the folder exists but is still being filled."""
    research = roots["research"]
    (research / "staged").mkdir()
    entry = {"path": "staged", "root": "research", "kind": "dir", "min_files": 3}
    result = check([entry], roots)
    assert result["ok"] is False
    assert result["missing"][0]["requires"] == entry
    reason = result["missing"][0]["reason"]
    assert "0 file(s)" in reason
    assert "fewer than the 3 required" in reason


def test_min_files_ignores_git_directory(roots):
    research = roots["research"]
    git = research / ".git"
    (git / "objects").mkdir(parents=True)
    for i in range(5):
        (git / "objects" / f"obj{i}").write_text("x", encoding="utf-8")
    (git / "HEAD").write_text("ref", encoding="utf-8")
    (research / "one.txt").write_text("1", encoding="utf-8")
    entry = {"path": ".", "root": "research", "kind": "dir", "min_files": 2}
    result = check([entry], roots)
    assert result["ok"] is False
    assert "1 file(s)" in result["missing"][0]["reason"]
    assert result["missing"][0]["requires"] == entry


# --------------------------------------------------------------------------- kind mismatch


def test_kind_mismatch_file_expected_dir_found(roots):
    (roots["repo"] / "folder").mkdir()
    result = check([{"path": "folder", "kind": "file"}], roots)
    assert result["ok"] is False
    assert "is not a file" in result["missing"][0]["reason"]


def test_kind_mismatch_dir_expected_file_found(roots):
    (roots["repo"] / "file.txt").write_text("x", encoding="utf-8")
    result = check([{"path": "file.txt", "kind": "dir", "min_files": 1}], roots)
    assert result["ok"] is False
    assert "is not a folder" in result["missing"][0]["reason"]


# --------------------------------------------------------------------------- hostile paths and roots


def test_unknown_root_reported(roots):
    entry = {"path": "x", "root": "nowhere", "kind": "dir"}
    result = check([entry], roots)
    assert result["ok"] is False
    assert result["missing"][0]["requires"] == entry
    assert "unknown root 'nowhere'" in result["missing"][0]["reason"]
    assert "repo" in result["missing"][0]["reason"]


@pytest.mark.parametrize("path", ["../outside", "a/../b", "a/../../outside", "..", r"a\..\b"])
def test_dotdot_segments_refused(roots, path):
    result = check([path], roots)
    assert result["ok"] is False
    assert "'..'" in result["missing"][0]["reason"]


@pytest.mark.parametrize("path", ["/abs/path", "/", r"\abs\path", "//server/share/x", r"\\server\share\x"])
def test_absolute_paths_refused(roots, path):
    result = check([path], roots)
    assert result["ok"] is False
    assert result["missing"][0]["requires"] == path
    reason = result["missing"][0]["reason"]
    assert "absolute" in reason


@pytest.mark.parametrize("path", ["C:/Windows/x", "C:x", "c:\\temp\\x", "D:relative"])
def test_drive_letter_paths_refused(roots, path):
    result = check([path], roots)
    assert result["ok"] is False
    assert "drive letter" in result["missing"][0]["reason"]


def _make_outside_link(link: Path, target: Path) -> None:
    """Create a directory symlink, or on Windows a junction; skip with a reason when neither is allowed."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True, text=True)
        if proc.returncode == 0 and link.exists():
            return
    pytest.skip("this system does not allow creating a symlink or junction without elevation")


def test_symlink_or_junction_outside_root_refused(tmp_path, roots):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("x", encoding="utf-8")
    link = roots["repo"] / "escape"
    _make_outside_link(link, outside)
    result = check([{"path": "escape/secret.txt", "kind": "file"}], roots)
    assert result["ok"] is False
    assert result["missing"][0]["requires"] == {"path": "escape/secret.txt", "kind": "file"}
    assert "resolves outside its root 'repo'" in result["missing"][0]["reason"]
    # The same link checked as a folder is refused as well.
    result_dir = check([{"path": "escape", "kind": "dir"}], roots)
    assert result_dir["ok"] is False
    assert "resolves outside its root" in result_dir["missing"][0]["reason"]


# --------------------------------------------------------------------------- aggregate result


def test_ok_true_only_with_nothing_missing(roots):
    (roots["repo"] / "present.txt").write_text("x", encoding="utf-8")
    (roots["research"] / "staged").mkdir()
    (roots["research"] / "staged" / "one.txt").write_text("1", encoding="utf-8")
    requires = [
        "present.txt",
        {"path": "staged", "root": "research", "kind": "dir", "min_files": 2},
        "absent.txt",
        {"path": "present.txt", "kind": "file"},
    ]
    result = check(requires, roots)
    assert result["ok"] is False
    assert result["checked"] == 4
    assert [m["requires"] for m in result["missing"]] == [requires[1], requires[2]]
    # Fixing every problem makes ok true with an empty missing list.
    (roots["research"] / "staged" / "two.txt").write_text("2", encoding="utf-8")
    (roots["repo"] / "absent.txt").write_text("a", encoding="utf-8")
    fixed = check(requires, roots)
    assert fixed == {"ok": True, "missing": [], "checked": 4}


def test_empty_requirements_pass(roots):
    assert check([], roots) == {"ok": True, "missing": [], "checked": 0}


@pytest.mark.parametrize("entry", [
    123,
    None,
    ["nested"],
    {"root": "repo"},
    {"path": 42},
    {"path": "x", "root": 7},
    {"path": "x", "kind": "symlink"},
    {"path": "x", "min_files": -1},
    {"path": "x", "min_files": "2"},
    {"path": "x", "min_files": True},
    {"path": ""},
    {"path": "   "},
    {"path": "a\x00b"},
])
def test_malformed_entries_are_problems_never_raises(roots, entry):
    result = check([entry], roots)
    assert result["ok"] is False
    assert result["checked"] == 1
    assert result["missing"][0]["requires"] == entry
    assert isinstance(result["missing"][0]["reason"], str) and result["missing"][0]["reason"]


def test_non_list_requirements_reported(roots):
    result = check("not-a-list", roots)
    assert result["ok"] is False
    assert result["checked"] == 0
    assert len(result["missing"]) == 1
