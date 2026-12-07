"""Evidence-validity ledger, slices 1–2 (R13B/R14C; docs/research/100x/VERIFICATION.md §6).

Every test uses a temporary, git-free directory: no git process, provider CLI, network or install is involved,
and no state directory is read.  The legitimate path and every refusal are covered (D26):

* fingerprint: a declared requirement, an undeclared one, a missing map, a malformed map, config globs, the
  Python runtime version and the promoted runtime id;
* status: unchanged, changed source, changed config, unrelated change, deleted input, no record, an empty
  coverage set, a changed Python version, a changed runtime id, and an undeclared requirement;
* record/history: an entry is frozen, a stale entry keeps its historical record, and a restored identity becomes
  current again without deleting history;
* impacted: source and config globs, shared inputs, deleted, absolute, backslash, escaping and outside paths;
* the real ``config/evidence_dependencies.json`` declares the R14C entries.
"""
from __future__ import annotations

import copy
import json
import os
import platform
from pathlib import Path

import pytest

import evidence_ledger as el

ROOT = Path(__file__).resolve().parents[1]

# ----------------------------------------------------------------------------------------------- fixtures
DEPS = {
    "SD35": ["src/command_center/keeper.py", "src/command_center/dcc.py"],
    "SD31": ["src/command_center/credlabels.py", "src/command_center/host.py"],
    "A08": ["src/command_center/orch.py"],
    "G21": ["src/command_center/credlabels.py"],
    "DOCS": ["docs/**/*.md"],
    "EMPTY": ["src/absent/*.py"],
    "CFG": {"files": ["src/command_center/orch.py"], "config": ["config/app.json"]},
    "CFGONLY": {"config": ["config/app.json", "config/settings.json"]},
}

MAPPED_FILES = (
    "src/command_center/keeper.py",
    "src/command_center/dcc.py",
    "src/command_center/credlabels.py",
    "src/command_center/host.py",
    "src/command_center/orch.py",
    "docs/root.md",
    "docs/guide/deep/note.md",
    "config/app.json",
    "config/settings.json",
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
    write(repo, "config/unrelated.json", "not part of any requirement\n")
    return repo


# ----------------------------------------------------------------------------------------------- fingerprint
def test_fingerprint_hashes_mapped_files_only_and_is_sorted(tmp_path):
    repo = make_repo(tmp_path)
    assert not (repo / ".git").exists()          # the fixture is deliberately git-free
    result = el.fingerprint(repo, "SD35")

    assert list(result["files"]) == ["src/command_center/dcc.py", "src/command_center/keeper.py"]
    assert result["config"] == {}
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


def test_fingerprint_separates_and_hashes_config_globs(tmp_path):
    repo = make_repo(tmp_path)
    result = el.fingerprint(repo, "CFG")

    assert list(result["files"]) == ["src/command_center/orch.py"]
    assert list(result["config"]) == ["config/app.json"]
    assert len(result["config"]["config/app.json"]) == 64

    config_only = el.fingerprint(repo, "CFGONLY")
    assert config_only["files"] == {}
    assert list(config_only["config"]) == ["config/app.json", "config/settings.json"]


def test_fingerprint_config_bytes_change_the_digest(tmp_path):
    repo = make_repo(tmp_path)
    before = el.fingerprint(repo, "CFG")["digest"]
    write(repo, "config/app.json", '{"changed": true}\n')
    assert el.fingerprint(repo, "CFG")["digest"] != before


def test_fingerprint_includes_the_python_runtime_version(tmp_path):
    repo = make_repo(tmp_path)
    result = el.fingerprint(repo, "A08")
    assert result["python_version"] == platform.python_version()
    # The version is identity, not just metadata: two different explicit versions are two different identities.
    # Both are supplied, so this assertion cannot depend on the interpreter running the tests.
    older = el.fingerprint(repo, "A08", python_version="3.0.0")
    newer = el.fingerprint(repo, "A08", python_version="3.0.1")
    assert older["digest"] != newer["digest"]
    assert older["python_version"] == "3.0.0"
    assert newer["python_version"] == "3.0.1"


def test_fingerprint_includes_the_promoted_runtime_id_only_when_supplied(tmp_path):
    repo = make_repo(tmp_path)
    absent = el.fingerprint(repo, "A08")
    known = el.fingerprint(repo, "A08", runtime_id="rt-2026-12-07")

    assert absent["runtime_id"] is None
    assert known["runtime_id"] == "rt-2026-12-07"
    assert absent["digest"] != known["digest"]
    assert el.fingerprint(repo, "A08", runtime_id="  rt-2026-12-07  ")["digest"] == known["digest"]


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


def test_fingerprint_rejects_non_string_environment_values(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(el.EvidenceLedgerError):
        el.fingerprint(repo, "A08", runtime_id=5)              # type: ignore[arg-type]
    with pytest.raises(el.EvidenceLedgerError):
        el.fingerprint(repo, "A08", python_version=["3.12"])   # type: ignore[arg-type]


@pytest.mark.parametrize(
    "mapping",
    [
        [],                                             # not an object
        {"A08": "src/command_center/orch.py"},          # a string, not a list of globs
        {"A08": [42]},                                  # non-string glob
        {"A08": ["/etc/passwd"]},                       # absolute
        {"A08": ["../outside.py"]},                     # escapes the repository
        {"A08": [".git/config"]},                       # git metadata
        {"A08": {"files": "src/command_center/orch.py"}},       # files must be a list
        {"A08": {"config": [42]}},                              # non-string config glob
        {"A08": {"config": ["../outside.json"]}},               # config escapes the repository
        {"A08": {"files": ["a.py"], "source": ["b.py"]}},        # two source spellings
        {"A08": {"unknown": []}},                                 # unknown declaration key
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
    loaded = el.load_dependencies(repo, dependencies={"R": ["a.py"], "C": {"config": ["c.json"]}})
    assert loaded["R"] == el.Dependency(files=("a.py",), config=())
    assert loaded["C"] == el.Dependency(files=(), config=("c.json",))


def test_load_dependencies_returns_the_real_map_entries():
    declared = el.load_dependencies(ROOT)
    expected = {
        "SD37": ("src/command_center/orch.py", "src/command_center/adcc_settings.py"),
        "SD39": ("src/command_center/orch.py", "src/command_center/adcc_settings.py"),
        "SD38": ("src/command_center/integrate.py",),
        "SD36": ("src/command_center/checkpoints.py", "src/command_center/transcripts.py"),
        "SD33": ("src/command_center/dcc.py", "src/command_center/agentpython.py"),
    }
    for requirement, files in expected.items():
        assert declared[requirement].files == files
        assert isinstance(declared[requirement].config, tuple)
    # Slice-1 entries remain declared.
    for requirement in ("SD35", "SD31", "A08", "G21"):
        assert requirement in declared


# ----------------------------------------------------------------------------------------------- status
def test_status_current_when_the_identity_is_unchanged(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.record(repo, "SD35", "reports/example.md#tests")
    assert el.status(repo, "SD35", recorded) == el.STATUS_CURRENT
    assert el.status(repo, "SD35", recorded["digest"]) == el.STATUS_CURRENT


def test_status_stale_when_a_mapped_source_file_changes(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.record(repo, "SD35", "reports/example.md#tests")
    write(repo, "src/command_center/keeper.py", "a different implementation\n")
    assert el.status(repo, "SD35", recorded) == el.STATUS_STALE


def test_status_stale_when_a_mapped_config_file_changes(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.record(repo, "CFG", "reports/example.md#config-tests")
    write(repo, "config/app.json", '{"changed": true}\n')
    assert el.status(repo, "CFG", recorded) == el.STATUS_STALE


def test_status_current_when_an_unrelated_file_or_config_changes(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.record(repo, "SD35", "reports/example.md#tests")
    write(repo, "unrelated.txt", "changed, but not declared\n")
    write(repo, "docs/guide/deep/note.md", "a docs change is unrelated to SD35\n")
    write(repo, "config/unrelated.json", "an undeclared config change is unrelated\n")
    assert el.status(repo, "SD35", recorded) == el.STATUS_CURRENT

    cfg_recorded = el.record(repo, "CFG", "reports/example.md#config-tests")
    write(repo, "config/settings.json", "an undeclared config change is unrelated to CFG\n")
    assert el.status(repo, "CFG", cfg_recorded) == el.STATUS_CURRENT


def test_status_stale_when_a_mapped_file_is_deleted(tmp_path):
    repo = make_repo(tmp_path)
    recorded = el.record(repo, "G21", "reports/example.md#tests")
    (repo / "src/command_center/credlabels.py").unlink()
    assert el.status(repo, "G21", recorded) == el.STATUS_STALE


@pytest.mark.parametrize("recorded", [None, "", "not-a-digest", {"digest": "x"}, {"identity": {}}])
def test_status_without_a_valid_record_is_never_qualified(tmp_path, recorded):
    repo = make_repo(tmp_path)
    assert el.status(repo, "A08", recorded) == el.STATUS_NEVER_QUALIFIED


def test_status_of_an_undeclared_requirement_is_a_configuration_error(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(el.UnknownRequirement):
        el.status(repo, "NOT-DECLARED", "0" * 64)


def test_status_of_a_requirement_matching_no_file_is_never_current(tmp_path):
    repo = make_repo(tmp_path)
    entry = el.record(repo, "EMPTY", "reports/example.md#empty")
    assert entry["identity"]["files"] == {}
    assert entry["identity"]["config"] == {}
    assert el.status(repo, "EMPTY", entry) == el.STATUS_STALE


def test_status_stale_when_the_python_runtime_version_changes(tmp_path):
    repo = make_repo(tmp_path)
    entry = el.record(repo, "A08", "reports/example.md#runtime", python_version="3.0.0")
    assert el.status(repo, "A08", entry, python_version="3.0.0") == el.STATUS_CURRENT
    assert el.status(repo, "A08", entry, python_version="3.0.1") == el.STATUS_STALE


def test_status_stale_when_the_promoted_runtime_id_changes(tmp_path):
    repo = make_repo(tmp_path)
    entry = el.record(repo, "A08", "reports/example.md#runtime", runtime_id="rt-2026-12-07")
    assert el.status(repo, "A08", entry, runtime_id="rt-2026-12-07") == el.STATUS_CURRENT
    assert el.status(repo, "A08", entry, runtime_id="rt-2026-12-08") == el.STATUS_STALE
    assert el.status(repo, "A08", entry) == el.STATUS_STALE              # unknown today is not equality
    other = el.record(repo, "A08", "reports/example.md#runtime", runtime_id="rt-2026-12-08")
    assert el.status(repo, "A08", other, runtime_id="rt-2026-12-07") == el.STATUS_STALE


# ----------------------------------------------------------------------------------------------- record/history
def test_record_freezes_the_identity_and_is_metadata_complete(tmp_path):
    repo = make_repo(tmp_path)
    entry = el.record(repo, "CFG", "  reports/R14C.md#tests  ", recorded_at="2026-12-07T09:00:00+00:00")

    assert entry["requirement"] == "CFG"
    assert entry["evidence_ref"] == "reports/R14C.md#tests"
    assert entry["recorded_at"] == "2026-12-07T09:00:00+00:00"
    assert entry["digest"] == entry["identity"]["digest"]
    assert entry["python_version"] == platform.python_version()
    assert entry["runtime_id"] is None
    assert list(entry["identity"]["config"]) == ["config/app.json"]

    write(repo, "src/command_center/orch.py", "changed after recording\n")
    assert entry["identity"]["files"] != el.fingerprint(repo, "CFG")["files"]


def test_a_stale_entry_keeps_its_historical_record_and_can_become_current_again(tmp_path):
    repo = make_repo(tmp_path)
    entry = el.record(repo, "CFG", "reports/example.md#history")
    history = copy.deepcopy(entry)

    write(repo, "config/app.json", '{"changed": true}\n')
    first = el.status(repo, "CFG", entry)
    second = el.status(repo, "CFG", entry)

    assert first == second == el.STATUS_STALE
    assert entry == history                                   # status never mutates or deletes the record
    assert entry["digest"] == history["digest"]
    assert list(entry["identity"]["config"]) == ["config/app.json"]

    write(repo, "config/app.json", "synthetic content of config/app.json\n")   # bit-for-bit restore
    assert el.status(repo, "CFG", entry) == el.STATUS_CURRENT
    assert entry == history


def test_record_refuses_an_empty_evidence_ref(tmp_path):
    repo = make_repo(tmp_path)
    for ref in ("", "   ", None):
        with pytest.raises(el.EvidenceLedgerError):
            el.record(repo, "A08", ref)                        # type: ignore[arg-type]


def test_record_refuses_a_malformed_recorded_at(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(el.EvidenceLedgerError):
        el.record(repo, "A08", "reports/example.md", recorded_at="")


def test_record_of_an_undeclared_requirement_raises(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(el.UnknownRequirement):
        el.record(repo, "NOT-DECLARED", "reports/example.md")


# ----------------------------------------------------------------------------------------------- impacted
def test_impacted_returns_sorted_requirements_for_mapped_changes(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, ["src/command_center/dcc.py"]) == ["SD35"]
    # credlabels.py is shared by SD31 and G21; the result is sorted.
    assert el.impacted(repo, ["src/command_center/credlabels.py"]) == ["G21", "SD31"]


def test_impacted_maps_declared_config_globs(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, ["config/app.json"]) == ["CFG", "CFGONLY"]
    assert el.impacted(repo, ["config/settings.json"]) == ["CFGONLY"]


def test_impacted_returns_nothing_for_unrelated_paths(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, ["unrelated.txt", "README.md", "config/unrelated.json"]) == []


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
    assert el.impacted(repo, "src\\command_center\\orch.py") == ["A08", "CFG"]


def test_impacted_ignores_outside_and_escaping_paths(tmp_path):
    repo = make_repo(tmp_path)
    outside = str((tmp_path / "outside.py").resolve())
    assert el.impacted(repo, [outside, "../outside.py", "..\\outside.py", ""]) == []


def test_impacted_accepts_a_single_path(tmp_path):
    repo = make_repo(tmp_path)
    assert el.impacted(repo, "src/command_center/host.py") == ["SD31"]
