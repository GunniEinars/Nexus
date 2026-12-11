"""G1 (owner addendum 2026-12-11): check a worker's own claims and whether its tests exercise the change.

The merge gate already reruns the whole suite on the merged head. This module adds two checks the gate does not
make, without an LLM and without running anything on its own:

* **Do the claims hold?** A worker's done file carries a receipt with a list of test commands and the counts each
  printed. :func:`parse_pytest_summary` reads pytest's final summary line, :func:`rerunnable` decides whether a
  claimed command is a plain pytest run that can be repeated safely, and :func:`rerun` repeats it through an
  injected ``runner`` and parses the output. :func:`verify` compares the observed counts with the claimed ones and
  explains every disagreement in plain words.
* **Do the tests exercise the change?** :func:`mocks_changed_code` flags a test that patches a changed module
  itself (which proves the real module was never exercised), and :func:`untested_changes` flags a changed module that
  no supplied test imports.

Read-only and standard-library only. Nothing here executes a command: the caller injects ``runner`` (the principal
wires a Low-integrity sandbox run), so tests can pass a fake and assert it was never called for unsafe commands.
"""
from __future__ import annotations

import re
import shlex

#: Result keys returned by :func:`parse_pytest_summary`; a kind absent from the summary line is 0.
COUNT_KEYS = ("passed", "failed", "skipped", "xfailed", "xpassed", "errors", "deselected", "warnings")

#: Shell operators that make a claimed command something other than a plain pytest run. A pipeline, a redirect, a
#: command separator or a command substitution would run more than pytest, so such a command is never repeated.
_SHELL_OPERATORS = ("|", ";", "&", ">", "<", "`", "$(")

#: The note stored for a command that is not a plain pytest run.
NOT_RERUN = "not rerun: not a plain pytest command"

#: Interpreters accepted before ``-m pytest``. ``python`` and ``py`` are the two Windows spellings.
_INTERPRETERS = ("python", "py")

#: One ``<number> <kind>`` token of a pytest summary line. ``errors``/``error`` and ``warnings``/``warning`` share
#: a slot; the mapping below normalises them.
_KIND_TOKEN = r"(passed|failed|skipped|xfailed|xpassed|deselected|errors?|warnings?)"
_KIND_ONLY = r"(?:passed|failed|skipped|xfailed|xpassed|deselected|errors?|warnings?)"
_COUNT_RE = re.compile(r"(\d+)\s+" + _KIND_TOKEN + r"\b")
_KIND_MAP = {
    "passed": "passed", "failed": "failed", "skipped": "skipped", "xfailed": "xfailed",
    "xpassed": "xpassed", "deselected": "deselected", "error": "errors", "errors": "errors",
    "warning": "warnings", "warnings": "warnings",
}

#: pytest's final line, without the ``===`` decorations: either the counts joined by ``", "`` or ``no tests ran``,
#: then `` in <duration>``. A duration is seconds (``3.1s``, ``4.00s``) or minutes and seconds (``1m23.45s``).
_SUMMARY_RE = re.compile(
    r"^(?:no tests ran|(?:\d+\s+" + _KIND_ONLY + r")(?:,\s*\d+\s+" + _KIND_ONLY + r")*)"
    r"\s+in\s+(?:\d+m)?\d+(?:\.\d+)?s$"
)

#: ANSI colour codes a captured terminal may still contain; stripped before matching.
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

MODULE_DIR = "src/command_center/"


def _empty_counts() -> dict:
    return {key: 0 for key in COUNT_KEYS}


def parse_pytest_summary(text: str) -> dict | None:
    """Counts from pytest's final summary line, or ``None`` when there is no such line.

    Handles the quiet form (``12 passed in 3.1s``), the decorated form
    (``=== 3 failed, 10 passed, 2 skipped in 4.00s ===``) and the no-test form (``no tests ran in 0.01s``).
    ``error``/``errors`` map to ``errors`` and ``warning``/``warnings`` to ``warnings``. Every kind is present in
    the result; a kind missing from the line is 0.
    """
    if not isinstance(text, str):
        return None
    for raw in reversed(text.splitlines()):
        line = _ANSI_RE.sub("", raw).strip().strip("= ").strip()
        if not line or not _SUMMARY_RE.match(line):
            continue
        counts = _empty_counts()
        for match in _COUNT_RE.finditer(line):
            kind = _KIND_MAP[match.group(2)]
            counts[kind] += int(match.group(1))
        return counts
    return None


def rerunnable(command: str) -> list[str] | None:
    """The argv for a claimed command when it is a plain pytest run, else ``None``.

    Accepted forms are ``python -m pytest ...``, ``py -m pytest ...`` and ``pytest ...``. A command containing a
    shell operator, a newline, or any other program is refused. The interpreter is normalised to the literal
    ``"python"`` so the caller can substitute its own; a bare ``pytest`` run becomes ``python -m pytest ...``.
    """
    if not isinstance(command, str):
        return None
    text = command.strip()
    if not text:
        return None
    if any(op in text for op in _SHELL_OPERATORS) or "\n" in text or "\r" in text:
        return None
    try:
        parts = shlex.split(text, posix=True)
    except ValueError:
        return None
    if not parts:
        return None
    head = parts[0].lower()
    rest = parts[1:]
    if head in _INTERPRETERS:
        if len(rest) >= 2 and rest[0] == "-m" and rest[1].lower() == "pytest":
            return ["python", *rest]
        return None
    if head == "pytest":
        return ["python", "-m", "pytest", *rest]
    return None


def _as_int(value) -> int | None:
    """An integer count from a receipt, or ``None`` when the field is absent/not a real integer (bools refused)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def rerun(commands: list[str], runner) -> dict:
    """Repeat every rerunnable claimed command through ``runner`` and parse what it printed.

    ``runner(argv) -> (exit_code, text)`` is injected; this function runs nothing itself. Returns
    ``{"results": [...]}`` with one item per command in order: a rerun item carries ``argv``, ``exit_code`` and
    ``counts`` (``None`` when the output had no pytest summary); a refused command carries ``argv=None`` and the
    plain note :data:`NOT_RERUN`. A runner that raises is recorded, never propagated, so one bad command cannot
    hide the rest of the receipt.
    """
    results = []
    for command in list(commands or []):
        argv = rerunnable(command)
        if argv is None:
            results.append({"command": command, "argv": None, "exit_code": None, "counts": None,
                            "note": NOT_RERUN})
            continue
        try:
            exit_code, text = runner(argv)
        except Exception as exc:  # noqa: BLE001 - a verifier must survive one broken run and report it
            results.append({"command": command, "argv": argv, "exit_code": None, "counts": None,
                            "note": f"rerun failed: {type(exc).__name__}"})
            continue
        code = _as_int(exit_code)
        if code is None:
            try:
                code = int(exit_code)
            except (TypeError, ValueError):
                code = None
        counts = parse_pytest_summary(text) if isinstance(text, str) else None
        results.append({"command": command, "argv": argv, "exit_code": code, "counts": counts})
    return {"results": results}


def _changed_modules(changed_files: list[str]) -> list[tuple[str, str]]:
    """``(repository path, module name)`` for changed files directly under ``src/command_center``."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in list(changed_files or []):
        rel = str(raw).replace("\\", "/").strip()
        while rel.startswith("./"):
            rel = rel[2:]
        if not rel.startswith(MODULE_DIR) or rel in seen:
            continue
        rest = rel[len(MODULE_DIR):]
        if not rest.endswith(".py") or "/" in rest:
            continue
        module = rest[:-3]
        if not module or not module.isidentifier():
            continue
        seen.add(rel)
        out.append((rel, module))
    return out


def _mock_patterns(module: str) -> tuple[re.Pattern, ...]:
    name = re.escape(module)
    return (
        re.compile(r"monkeypatch\s*\.\s*setattr\s*\(\s*" + name + r"\s*,"),
        re.compile(r"monkeypatch\s*\.\s*setattr\s*\(\s*['\"]" + name + r"\."),
        re.compile(r"mock\s*\.\s*patch\s*\(\s*['\"]" + name + r"\."),
        re.compile(r"patch\s*\.\s*object\s*\(\s*" + name + r"\s*,"),
    )


def mocks_changed_code(changed_files: list[str], test_texts: dict[str, str]) -> list[str]:
    """Plain sentences for test files that patch a changed module itself.

    Such a test replaces the code under review with a fake, so a pass proves the fake was called, not that the
    change works. A module is ``src/command_center/<mod>.py``; the four recognised patch forms are
    ``monkeypatch.setattr(<mod>, ...)``, ``monkeypatch.setattr("<mod>....")``, ``mock.patch("<mod>....")`` and
    ``patch.object(<mod>, ...)``. Tests are checked in a stable order.
    """
    findings: list[str] = []
    seen: set[tuple[str, str]] = set()
    tests = sorted((str(path), text) for path, text in (test_texts or {}).items()
                   if isinstance(text, str))
    for rel, module in _changed_modules(changed_files):
        patterns = _mock_patterns(module)
        for test_path, text in tests:
            if (test_path, module) in seen:
                continue
            if any(pattern.search(text) for pattern in patterns):
                seen.add((test_path, module))
                findings.append(f"{test_path} mocks {module} itself, so it does not exercise the changed module "
                                f"({rel})")
    return findings


def _import_patterns(module: str) -> tuple[re.Pattern, ...]:
    name = re.escape(module)
    return (
        re.compile(r"\bimport\s+(?:[A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*\s*,\s*)*" + name + r"\b"),
        re.compile(r"\bfrom\s+" + name + r"\s+import\b"),
        re.compile(r"\bcommand_center\s*\.\s*" + name + r"\b"),
        re.compile(r"\bfrom\s+command_center\s+import\s+[^\n;]*\b" + name + r"\b"),
    )


def untested_changes(changed_files: list[str], test_texts: dict[str, str]) -> list[str]:
    """Changed modules under ``src/command_center`` that none of the supplied tests imports.

    Import forms recognised are ``import <mod>``, ``from <mod> import``, ``command_center.<mod>`` and
    ``from command_center import <mod>``. The repository-relative paths of the untested files are returned in the
    order given.
    """
    tests = [text for text in (test_texts or {}).values() if isinstance(text, str)]
    untested: list[str] = []
    for rel, module in _changed_modules(changed_files):
        patterns = _import_patterns(module)
        if not any(pattern.search(text) for pattern in patterns for text in tests):
            untested.append(rel)
    return untested


def _claims_any_count(entries: list[dict]) -> bool:
    fields = ("passed", "failed", "skipped", "xfailed", "xpassed", "errors")
    return any(_as_int(entry.get(field)) is not None for entry in entries for field in fields)


def verify(receipt: dict, changed_files: list[str], test_texts: dict[str, str], runner) -> dict:
    """Compare a receipt with a fresh rerun and with the changed code, returning plain findings.

    ``receipt`` is ``{"tests": [{"command": str, "passed": int?, ...}, ...]}``. For every entry whose command is a
    plain pytest run, ``runner(argv)`` is called once (never more) and its output parsed. A finding is produced when
    a claimed command fails on rerun, when the rerun shows fewer passes than claimed, when it shows any
    failure/error, when it shows more skipped/xfailed than claimed, when counts are claimed but no command can be
    repeated, when the receipt has no tests, when a test mocks a changed module, or when a changed module is
    untested. ``ok`` is True only when there are no findings.
    """
    findings: list[str] = []
    entries = []
    if isinstance(receipt, dict) and isinstance(receipt.get("tests"), list):
        entries = [entry for entry in receipt["tests"] if isinstance(entry, dict)]
    if not entries:
        findings.append("the receipt lists no tests, so there is nothing to check")

    runnable_entries = [entry for entry in entries if isinstance(entry.get("command"), str)]
    commands = [entry["command"] for entry in runnable_entries]
    results = rerun(commands, runner)["results"]

    per_command = list(zip(runnable_entries, results))
    rerunnable_results = [result for result in results if result.get("argv") is not None]

    if _claims_any_count(entries) and not rerunnable_results:
        findings.append("the receipt claims test counts, but no listed command is a plain pytest run, so the "
                        "claims cannot be checked")

    for entry, result in per_command:
        if result.get("argv") is None:
            continue
        command = result.get("command")
        code = result.get("exit_code")
        counts = result.get("counts")
        if isinstance(code, int) and code != 0:
            findings.append(f"`{command}` failed when rerun (exit code {code}), but the receipt reports it as "
                            f"passing")
        if not isinstance(counts, dict):
            continue
        claimed_passed = _as_int(entry.get("passed"))
        if claimed_passed is not None and counts["passed"] < claimed_passed:
            findings.append(f"`{command}` now reports {counts['passed']} passed, fewer than the {claimed_passed} "
                            f"the receipt claims")
        if counts["failed"] > 0 or counts["errors"] > 0:
            findings.append(f"`{command}` now reports {counts['failed']} failed and {counts['errors']} error(s) on "
                            f"rerun")
        claimed_skipped = (_as_int(entry.get("skipped")) or 0) + (_as_int(entry.get("xfailed")) or 0)
        observed_skipped = counts["skipped"] + counts["xfailed"]
        if observed_skipped > claimed_skipped:
            findings.append(f"`{command}` now reports {observed_skipped} skipped/xfailed, more than the "
                            f"{claimed_skipped} the receipt claims")

    findings.extend(mocks_changed_code(changed_files, test_texts))
    for rel in untested_changes(changed_files, test_texts):
        findings.append(f"{rel} is not imported by any supplied test, so the change is not exercised")

    unique = list(dict.fromkeys(findings))
    totals = _empty_counts()
    for result in rerunnable_results:
        counts = result.get("counts")
        if isinstance(counts, dict):
            for key in COUNT_KEYS:
                totals[key] += int(counts.get(key, 0))
    observed = {"counts": totals, "commands": results, "rerun_count": len(rerunnable_results)}
    return {"ok": not unique, "findings": unique, "observed": observed}
