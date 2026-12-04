"""Launch environment validation and repair (DECISIONS D21).

Every test injects its own environment mapping, registry reader and ``is_file`` predicate; nothing here
reads this machine's registry, PATH or file system.
"""
from __future__ import annotations

import os
from pathlib import Path

import launchenv as le


def fake_reader(user: str | None, machine: str | None):
    def reader(hive_name: str, subkey: str, value_name: str) -> str | None:
        assert value_name == "Path"
        return user if hive_name == "HKCU" else machine
    return reader


def make_is_file(*paths: str):
    # Windows file systems are case-insensitive; normalize so PATHEXT casing does not matter.
    existing = {os.path.normcase(p) for p in paths}
    return lambda candidate: os.path.normcase(candidate) in existing


# --------------------------------------------------------------------------- expand_vars
def test_expand_vars_is_case_insensitive_and_repeats():
    env = {"systemroot": r"C:\Windows", "USERPROFILE": r"C:\Users\tester"}
    assert le.expand_vars(r"%SystemRoot%\System32", env) == r"C:\Windows\System32"
    assert le.expand_vars(r"%USERPROFILE%\bin", env) == r"C:\Users\tester\bin"
    assert le.expand_vars(r"%SystemRoot%\%USERPROFILE%", env) == r"C:\Windows\C:\Users\tester"


def test_expand_vars_leaves_unknown_and_double_percent_alone():
    assert le.expand_vars(r"%NOPE%\x", {"SystemRoot": r"C:\Windows"}) == r"%NOPE%\x"
    assert le.expand_vars(r"100%% done", {"A": "x"}) == r"100%% done"


# --------------------------------------------------------------------------- path_problems
def test_path_problems_literal_dollar_path():
    env = {"SystemRoot": r"C:\Windows"}
    problems = le.path_problems(r"C:\Windows\System32;${PATH}", env)
    assert "unexpanded:${PATH}" in problems
    assert "missing_system32" not in problems


def test_path_problems_unexpanded_percent_token():
    env = {"SystemRoot": r"C:\Windows"}
    problems = le.path_problems(r"%SystemRoot%\System32;%FOO%\bin", env)
    assert problems == ["unexpanded:%FOO%"]


def test_path_problems_missing_system32_ignores_case_and_trailing_slash():
    env = {"SYSTEMROOT": r"C:\Windows"}
    assert le.path_problems(r"C:\Tools", env) == ["missing_system32"]
    assert le.path_problems(r"c:\windows\system32\\", env) == []
    assert le.path_problems(r"%SystemRoot%\System32;C:\Tools", env) == []


def test_path_problems_sane_and_empty():
    env = {"SystemRoot": r"C:\Windows"}
    assert le.path_problems(r"C:\Windows\System32;C:\Tools", env) == []
    assert le.path_problems(None, env) == ["empty"]
    assert le.path_problems("", env) == ["empty"]
    assert le.path_problems("   ", env) == ["empty"]


# --------------------------------------------------------------------------- repaired_path
def test_repaired_path_machine_first_then_user_expanded_and_deduplicated():
    env = {"SystemRoot": r"C:\Windows", "USERPROFILE": r"C:\Users\tester"}
    machine = "%SystemRoot%\\System32;C:\\Machine;C:\\Dup\\"
    user = r"%USERPROFILE%\bin;c:\machine;c:\dup;C:\User"
    assert le.repaired_path(user, machine, env) == (
        r"C:\Windows\System32;C:\Machine;C:\Dup\;C:\Users\tester\bin;C:\User"
    )


def test_repaired_path_drops_empty_and_unexpandable_entries():
    env = {"SystemRoot": r"C:\Windows"}
    assert le.repaired_path(r";;C:\user;;", r"C:\ok;%NOPE%\x;${PATH};;", env) == r"C:\ok;C:\user"
    assert le.repaired_path(None, None, env) == ""


# --------------------------------------------------------------------------- resolve_executable
def test_resolve_absolute_present_and_absent():
    is_file = make_is_file(r"C:\tools\kilo.exe")
    assert le.resolve_executable(r"C:\tools\kilo.exe", "", {}, is_file) == os.path.abspath(r"C:\tools\kilo.exe")
    assert le.resolve_executable(r"C:\tools\missing.exe", "", {}, is_file) is None


def test_resolve_absolute_without_extension_tries_pathext():
    is_file = make_is_file(r"C:\tools\kilo.cmd")
    got = le.resolve_executable(r"C:\tools\kilo", "", {"PATHEXT": ".EXE;.CMD"}, is_file)
    assert os.path.normcase(got) == os.path.normcase(r"C:\tools\kilo.cmd")


def test_resolve_bare_name_searches_pathext():
    is_file = make_is_file(r"C:\bin\kilo.cmd")
    got = le.resolve_executable("kilo", r"C:\bin", {"PATHEXT": ".COM;.EXE;.BAT;.CMD"}, is_file)
    assert os.path.normcase(got) == os.path.normcase(r"C:\bin\kilo.cmd")


def test_resolve_relative_name_with_directory_is_rejected():
    is_file = make_is_file(r"bin\kilo.exe")
    assert le.resolve_executable(r"bin\kilo.exe", r"C:\bin", {}, is_file) is None


def test_resolve_respects_path_entry_order():
    is_file = make_is_file(r"C:\one\tool.exe", r"C:\two\tool.exe")
    assert le.resolve_executable("tool.exe", r"C:\one;C:\two", {}, is_file) == os.path.abspath(r"C:\one\tool.exe")
    assert le.resolve_executable("tool.exe", r"C:\two;C:\one", {}, is_file) == os.path.abspath(r"C:\two\tool.exe")


# --------------------------------------------------------------------------- read_registry_paths
def test_read_registry_paths_returns_injected_values():
    reader = fake_reader(r"C:\Users\tester\bin", r"C:\Windows\System32")
    assert le.read_registry_paths(reader=reader) == (r"C:\Users\tester\bin", r"C:\Windows\System32")


def test_read_registry_paths_missing_values_are_none():
    assert le.read_registry_paths(reader=fake_reader(None, None)) == (None, None)


def test_module_source_has_no_registry_writes():
    source = Path(le.__file__).read_text(encoding="utf-8")
    for forbidden in ("SetValue", "CreateKey", "DeleteKey"):
        assert forbidden not in source
    assert "KEY_READ" in source


# --------------------------------------------------------------------------- check
def test_check_broken_path_repaired_and_resolution_via_repaired_path():
    env = {"SystemRoot": r"C:\Windows", "PATH": r"C:\x;${PATH}"}
    reader = fake_reader(None, r"C:\bin")
    is_file = make_is_file(r"C:\bin\tool.exe")
    report = le.check(env, {"tool": "tool.exe"}, reader=reader, is_file=is_file)
    assert report["path_ok"] is False
    assert "unexpanded:${PATH}" in report["problems"]
    assert report["repaired_path"] == r"C:\bin"
    assert report["repaired_problems"] == ["missing_system32"]
    assert report["executables"]["tool"] == {
        "configured": "tool.exe",
        "resolved": os.path.abspath(r"C:\bin\tool.exe"),
        "via": "repaired_path",
    }


def test_check_sane_path_uses_current_path_and_does_not_read_registry():
    env = {"SystemRoot": r"C:\Windows", "PATH": r"C:\Windows\System32;C:\bin"}
    is_file = make_is_file(r"C:\bin\tool.exe")

    def boom(*_args):
        raise AssertionError("registry must not be read when PATH is sane")

    report = le.check(env, {"tool": "tool.exe"}, reader=boom, is_file=is_file)
    assert report["path_ok"] is True
    assert report["repaired_path"] is None
    assert report["repaired_problems"] == []
    assert report["executables"]["tool"]["via"] == "path"


def test_check_broken_path_with_no_registry_values_reports_empty():
    env = {"SystemRoot": r"C:\Windows", "PATH": r"C:\x;${PATH}"}
    report = le.check(env, {"tool": "tool.exe"}, reader=fake_reader(None, None), is_file=make_is_file())
    assert report["path_ok"] is False
    assert report["repaired_path"] == ""
    assert report["repaired_problems"] == ["empty"]
    assert report["executables"]["tool"] == {"configured": "tool.exe", "resolved": None, "via": None}


def test_check_absolute_executable_reports_via_absolute():
    env = {"SystemRoot": r"C:\Windows", "PATH": r"C:\Windows\System32"}
    is_file = make_is_file(r"C:\abs\tool.exe")
    report = le.check(env, {"tool": r"C:\abs\tool.exe"}, is_file=is_file)
    assert report["executables"]["tool"]["via"] == "absolute"
    assert report["executables"]["tool"]["resolved"] == os.path.abspath(r"C:\abs\tool.exe")


def test_check_executable_not_found_anywhere():
    env = {"SystemRoot": r"C:\Windows", "PATH": r"C:\Windows\System32"}
    report = le.check(env, {"tool": "nope.exe"}, reader=fake_reader(None, r"C:\bin"),
                      is_file=make_is_file(r"C:\bin\other.exe"))
    assert report["executables"]["tool"] == {"configured": "nope.exe", "resolved": None, "via": None}
