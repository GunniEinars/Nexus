"""Evidence-validity ledger, slice 1 (R13B; docs/research/100x/VERIFICATION.md §6).

Every test uses a temporary, git-free directory: no git process, provider CLI, network or install is involved,
and no state directory is read.  The legitimate path and every refusal are covered (D26):

* fingerprint: a declared requirement, an undeclared one, a missing map and a malformed map;
* status: unchanged, changed, deleted, no recorded digest and an empty coverage set;
* impacted: mapped, unrelated, shared, deleted, absolute, backslash, escaping and outside-repo paths.
"""
from __future__ import annotations

import json
import os

import pytest

import evidence_ledger as el

# ----------------------------------------------------------------------------------------------- fixtures
DEPS = {
    "SD35": ["src/command_center/keeper.py", "src/command_center/dcc.py"],
    "SD31": ["src/command_center/credlabels.py", "src/command_center/host.py"],
    "A08": ["src/command_center/orch.py"],
    "G21": ["src/command_center/credlabels.py"],
    "DOCS": ["docs/**/*.md"],
    "EMPTY": ["src/absent/*.py"],
}

MAPPED_FILES = (
    "src/command_center/keeper.py",
    "src/command_center/dcc.py",
    "src/command_center/credlabels.py",
    "src/command_center/host.py",
    "src/command_center/orch.py",
    "docs/root.md",
    "docs/guide/deep/note.md",
)


def write(repo, relative: str, content: str):
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def make_repo(tmp_path, mapping=None, files=MAPPED_FILES):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    write(repo, "config/evidence_dependencies.json", json.dumps(mapping or DEPS))
    for relative in files:
        write(repo, relative, f"synthetic content of {relative}\n")
    write(repo, "unrelated.txt", "not part of any requirement\n")
    return repo


# ----------------------------------------------------------------------------------------------- fingerprint
def test_fingerprint_hashes_mapped_files_only_and_is_sorted(tmp_path):
    repo = make_repo(tmp_path)
    assert not (repo / ".git").exists()          # the fixture is deliberately git-free
    result = el.fingerprint(repo, "SD35")

    assert list(result["files"]) == ["src/command_center/dcc.py", "src/command_center/keeper.py"]
    assert all(len(value) == 64 and set(value) <= set("0123456789abcdef") for value in result["files"].values())
    assert len(result["digest"]) == 64
    assert "unrelated.txt" not in result["files"]
    assert "config/evidence_dependencies.json" not in result["files"]


def test_fingerprint_digest_is_stable_and_content_addressed(tmp_path):
    first = make_repo(tmp_path / "one")
    second = make_repo(tmp_path / "two")

    same = el.fingerprint(first, "A08")
    assert el.fingerprint(first, "A08") == same
    assert el.fingerprint(second, "A08")["digest"] == same["digest"]

    write(first, "src/command_center/orch.py", "changed bytes\n")
    assert el.fingerprint(first, "A08")["digest"] != same["digest"]


def test_fingerprint_includes_globstar_matches_and_excludes_directories(tmp_path):
    repo = make_repo(tmp_path)
    result = el.fingerprint(repo, "DOCS")

    assert list(result["files"]) == ["docs/guide/deep/note.md", "docs/root.md"]
    assert "docs" not in result["files"]


def test_fingerprint_unknown_requirement_raises(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(el.UnknownRequirement):
        el.fingerprint(repo, "NOT-DECLARED")


def test_fingerprint_rejects_a_missing_or_unreadable_repo(tmp_path):
    with pytest.raises(el.EvidenceLedgerError):
        el.fingerprint(tmp_path / "absent", "A08")


def test_fingerprint_missing_config_is_refused(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    write(repo, "src/command_center/orch.py", "x\n")
    with pytest.raises(el.EvidenceConfigError):
        el.fingerprint(repo, "A08")


@pytest.mark.parametrize(
    "mapping",
    [
        [],                                             # not an object
        {"A08": "src/command_center/orch.py"},          # a string, not a list of globs
        {"A08": [42]},                                  # non-string glob
        {"A08": ["/etc/passwd"]},                       # absolute
        {"A08": ["../outside.py"]},                     # escapes the repository
        {"A08": [".git/config"]},                       # git metadata
    ],
)
def test_fingerprint_malformed_config_is_refused(tmp_path, mapping):
    repo = tmp_path / "repo"
    repo.mkdir()
    write(repo, "src/command_center/orch.py", "x\n")
    write(repo, "config/evidence_dependencies.json", json.dumps(mapping))
    with pytest.raises(el.EvidenceConfigError):
        el.fingerprint(repo, "A08")


def test_load_dependencies_accepts_an_injected_mapping(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    write(repo, "a.py", "a\n")
    assert el.load_dependencies(repo, dependencies={"R": ["a.py"]}) == {"R": ("a.py",)}


# ----------------------------------------------------------------------------------------------- status
def test_status_qualified_when_the_identity_is_unchanged(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.fingerprint(repo, "SD35")["digest"]
    assert el.status(repo, "SD35", recorded) == el.STATUS_QUALIFIED


def test_status_stale_when_a_mapped_file_changes(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.fingerprint(repo, "SD35")["digest"]
    write(repo, "src/command_center/keeper.py", "a different implementation\n")
    assert el.status(repo, "SD35", recorded) == el.STATUS_STALE


def test_status_qualified_when_an_unrelated_file_changes(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.fingerprint(repo, "SD35")["digest"]
    write(repo, "unrelated.txt", "changed, but not declared\n")
    write(repo, "docs/guide/deep/note.md", "a docs change is unrelated to SD35\n")
    assert el.status(repo, "SD35", recorded) == el.STATUS_QUALIFIED


def test_status_stale_when_a_mapped_file_is_deleted(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.fingerprint(repo, "G21")["digest"]
    (repo / "src/command_center/credlabels.py").unlink()
    assert el.status(repo, "G21", recorded) == el.STATUS_STALE


@pytest.mark.parametrize("recorded", [None, "", "not-a-digest"])
def test_status_without_a_valid_recorded_digest_is_stale(tmp_path, recorded):
    repo = make_repo(tmp_path)
    assert el.status(repo, "A08", recorded) == el.STATUS_STALE


def test_status_of_an_undeclared_requirement_is_unknown(tmp_path):
    repo = make_repo(tmp_path)
    assert el.status(repo, "NOT-DECLARED", "0" * 64) == el.STATUS_UNKNOWN


def test_status_of_a_requirement_matching_no_file_is_stale(tmp_path):
    repo = make_repo(tmp_path)
    empty = el.fingerprint(repo, "EMPTY")
    assert empty["files"] == {}
    assert el.status(repo, "EMPTY", empty["digest"]) == el.STATUS_STALE


# ----------------------------------------------------------------------------------------------- impacted
def test_impacted_returns_sorted_requirements_for_mapped_changes(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, ["src/command_center/dcc.py"]) == ["SD35"]
    # credlabels.py is shared by SD31 and G21; the result is sorted.
    assert el.impacted(repo, ["src/command_center/credlabels.py"]) == ["G21", "SD31"]


def test_impacted_returns_nothing_for_unrelated_paths(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, ["unrelated.txt", "README.md"]) == []


def test_impacted_supports_globstar_and_multiple_changes(tmp_path):
    repo = make_repo(tmp_path)
    changed = ["docs/guide/deep/note.md", "src/command_center/host.py", "unrelated.txt"]
    assert el.impacted(repo, changed) == ["DOCS", "SD31"]


def test_impacted_reports_a_deleted_mapped_path(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "src/command_center/dcc.py").unlink()
    assert el.impacted(repo, ["src/command_center/dcc.py"]) == ["SD35"]


def test_impacted_accepts_absolute_paths(tmp_path):
    repo = make_repo(tmp_path)
    absolute = str((repo / "src" / "command_center" / "keeper.py").resolve())
    assert el.impacted(repo, [absolute]) == ["SD35"]


@pytest.mark.skipif(os.name != "nt", reason="backslash is a path separator only on Windows")
def test_impacted_accepts_windows_separators(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, "src\\command_center\\orch.py") == ["A08"]


def test_impacted_ignores_outside_and_escaping_paths(tmp_path):
    repo = make_repo(tmp_path)
    outside = str((tmp_path / "outside.py").resolve())
    assert el.impacted(repo, [outside, "../outside.py", "..\\outside.py", ""]) == []


def test_impacted_accepts_a_single_path(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, "src/command_center/host.py") == ["SD31"]
