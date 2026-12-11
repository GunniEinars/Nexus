"""G4/R1c toolchain detector: marker-only detection, Low-PATH probing with an injected runner, and the
`ToolchainInfo` shape. Hermetic: temp repositories and empty fake executables; no real tool is run."""
from __future__ import annotations

from pathlib import Path

import pytest

import toolchain


def write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


class FakeRunner:
    def __init__(self, code: int = 0, text: str = "", error: Exception | None = None):
        self.code, self.text, self.error = code, text, error
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        if self.error is not None:
            raise self.error
        return self.code, self.text


# --- detect ---------------------------------------------------------------------------------------------------

def test_detect_reads_markers_in_the_root_and_one_level_of_subfolders(tmp_path):
    touch(tmp_path / "pyproject.toml")
    touch(tmp_path / "backend" / "package.json")
    touch(tmp_path / "app" / "Cargo.toml")
    touch(tmp_path / "android" / "build.gradle.kts")
    touch(tmp_path / "service" / "go.mod")
    touch(tmp_path / "web" / "App.csproj")
    touch(tmp_path / "legacy" / "Solution.sln")
    assert toolchain.detect(tmp_path) == ["python", "node", "npm", "cargo", "gradle", "java", "go", "dotnet"]


def test_detect_treats_each_gradle_marker_as_gradle_and_java(tmp_path):
    for name in ("build.gradle", "settings.gradle", "settings.gradle.kts", "gradlew"):
        repo = tmp_path / name.replace(".", "_")
        touch(repo / name)
        assert toolchain.detect(repo) == ["gradle", "java"], name


def test_detect_requirements_variants_and_setup_py_mean_python_once(tmp_path):
    touch(tmp_path / "requirements.txt")
    touch(tmp_path / "requirements-dev.txt")
    touch(tmp_path / "server" / "setup.py")
    assert toolchain.detect(tmp_path) == ["python"]


def test_detect_searches_only_one_level_and_skips_dependency_and_build_folders(tmp_path):
    touch(tmp_path / "deep" / "nested" / "pyproject.toml")
    touch(tmp_path / "node_modules" / "package.json")
    touch(tmp_path / ".git" / "Cargo.toml")
    touch(tmp_path / "target" / "go.mod")
    touch(tmp_path / "build" / "settings.gradle")
    touch(tmp_path / "dist" / "App.csproj")
    assert toolchain.detect(tmp_path) == []
    touch(tmp_path / "go.mod")
    assert toolchain.detect(tmp_path) == ["go"]


def test_detect_ignores_similar_file_names_and_marker_directories(tmp_path):
    touch(tmp_path / "pyproject.toml.bak")
    touch(tmp_path / "package.json5")
    touch(tmp_path / "Cargo.lock")
    touch(tmp_path / "requirements-dev.txt.bak")
    (tmp_path / "requirements.txt").mkdir()
    assert toolchain.detect(tmp_path) == []


def test_detect_matches_marker_names_case_insensitively(tmp_path):
    touch(tmp_path / "PYPROJECT.TOML")
    touch(tmp_path / "front" / "PACKAGE.JSON")
    touch(tmp_path / "lib" / "LIBRARY.CSPROJ")
    assert toolchain.detect(tmp_path) == ["python", "node", "npm", "dotnet"]


def test_detect_reports_nothing_for_a_missing_or_empty_repository(tmp_path):
    assert toolchain.detect(tmp_path / "does-not-exist") == []
    assert toolchain.detect(tmp_path) == []


# --- probe ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ext", [".exe", ".cmd", ".bat"])
def test_probe_finds_windows_executables_and_asks_for_the_version(tmp_path, ext):
    exe = touch(tmp_path / "bin" / f"node{ext}")
    runner = FakeRunner(text="v24.5.0")
    result = toolchain.probe("node", [str(tmp_path / "bin")], runner)
    assert result == {"tool": "node", "version": "24.5.0", "found": True, "note": None}
    assert runner.calls == [[str(exe), "--version"]]


def test_probe_reports_a_missing_tool_without_running_anything(tmp_path):
    runner = FakeRunner()
    result = toolchain.probe("python", [str(tmp_path / "empty"), str(tmp_path / "gone")], runner)
    assert result["tool"] == "python"
    assert result["version"] is None
    assert result["found"] is False
    assert "not found" in result["note"] and "python" in result["note"]
    assert runner.calls == []


def test_probe_prefers_an_exe_over_a_script_shim_in_the_same_folder(tmp_path):
    touch(tmp_path / "bin" / "gradle.cmd")
    exe = touch(tmp_path / "bin" / "gradle.exe")
    runner = FakeRunner(text="Gradle 8.14")
    assert toolchain.probe("gradle", [str(tmp_path / "bin")], runner)["version"] == "8.14"
    assert runner.calls == [[str(exe), "--version"]]


def test_probe_searches_folders_in_the_given_order(tmp_path):
    first = touch(tmp_path / "first" / "python.bat")
    touch(tmp_path / "second" / "python.exe")
    runner = FakeRunner(text="Python 3.13.1")
    assert toolchain.probe("python", [str(tmp_path / "first"), str(tmp_path / "second")], runner)["found"] is True
    assert runner.calls == [[str(first), "--version"]]


@pytest.mark.parametrize("code,text,version,note_part", [
    (0, "Python 3.13.1\n", "3.13.1", None),
    (0, "v24.5.0", "24.5.0", None),
    (0, "go version go1.24.3 windows/amd64", "1.24.3", None),
    (0, "Gradle 8.14", "8.14", None),
    (1, "error: cannot start", None, "exit code 1"),
    (0, "no numbers here", None, "did not print a version"),
    (2, "tool 1.2.3 failed", "1.2.3", "exit code 2"),
])
def test_probe_parses_the_first_version_token_and_explains_failures(tmp_path, code, text, version, note_part):
    touch(tmp_path / "bin" / "tool.exe")
    result = toolchain.probe("tool", [str(tmp_path / "bin")], FakeRunner(code=code, text=text))
    assert result["found"] is True
    assert result["version"] == version
    if note_part is None:
        assert result["note"] is None
    else:
        assert note_part in result["note"]


def test_probe_accepts_version_text_as_bytes(tmp_path):
    touch(tmp_path / "bin" / "python.exe")
    result = toolchain.probe("python", [str(tmp_path / "bin")], FakeRunner(text=b"Python 3.13.1\r\n"))
    assert result["version"] == "3.13.1"


def test_probe_survives_a_runner_error_with_a_plain_note(tmp_path):
    touch(tmp_path / "bin" / "dotnet.exe")
    result = toolchain.probe("dotnet", [str(tmp_path / "bin")], FakeRunner(error=OSError("denied")))
    assert result["found"] is True and result["version"] is None
    assert "could not be run" in result["note"] and "OSError" in result["note"]


# --- info -----------------------------------------------------------------------------------------------------

def test_info_marks_available_and_missing_tools_with_plain_notes(tmp_path):
    touch(tmp_path / "pyproject.toml")
    touch(tmp_path / "package.json")
    bin_dir = tmp_path / "low-bin"
    touch(bin_dir / "python.exe")
    touch(bin_dir / "npm.cmd")

    def runner(argv):
        return (0, "Python 3.12.9") if Path(argv[0]).name == "python.exe" else (0, "10.9.2")

    result = toolchain.info(tmp_path, [str(bin_dir)], runner)
    assert result == {"tools": [
        {"tool": "python", "version": "3.12.9", "available_at_low": True, "note": None},
        {"tool": "node", "version": None, "available_at_low": False,
         "note": "not available to NEXUS workers; install it for your user or tell NEXUS where it is"},
        {"tool": "npm", "version": "10.9.2", "available_at_low": True, "note": None},
    ]}


def test_info_uses_the_exact_missing_note_for_every_missing_tool(tmp_path):
    touch(tmp_path / "go.mod")
    result = toolchain.info(tmp_path, [], FakeRunner())
    assert [row["tool"] for row in result["tools"]] == ["go"]
    assert result["tools"][0]["available_at_low"] is False
    assert result["tools"][0]["note"] == toolchain.MISSING_NOTE
    assert result["tools"][0]["note"] == (
        "not available to NEXUS workers; install it for your user or tell NEXUS where it is")


def test_info_keeps_a_version_check_failure_note_for_a_found_tool(tmp_path):
    touch(tmp_path / "Cargo.toml")
    touch(tmp_path / "low-bin" / "cargo.exe")
    result = toolchain.info(tmp_path, [str(tmp_path / "low-bin")], FakeRunner(code=1, text="boom"))
    row = result["tools"][0]
    assert row["tool"] == "cargo" and row["available_at_low"] is True and row["version"] is None
    assert "exit code 1" in row["note"] and row["note"] != toolchain.MISSING_NOTE


def test_info_reports_each_needed_tool_once_and_probes_it_once(tmp_path):
    touch(tmp_path / "pyproject.toml")
    touch(tmp_path / "requirements-dev.txt")
    touch(tmp_path / "setup.py")
    touch(tmp_path / "low-bin" / "python.exe")
    runner = FakeRunner(text="Python 3.13.0")
    result = toolchain.info(tmp_path, [str(tmp_path / "low-bin")], runner)
    assert [row["tool"] for row in result["tools"]] == ["python"]
    assert len(runner.calls) == 1


def test_info_returns_an_empty_tool_list_for_an_unmarked_repository(tmp_path):
    runner = FakeRunner()
    assert toolchain.info(tmp_path, [], runner) == {"tools": []}
    assert runner.calls == []
