"""D146 style: every binding safety rule stays stated in the always-loaded instruction files.

`AGENTS.md` and `CLAUDE.md` are loaded by every agent before it touches this repository, so a safety rule that
quietly disappears from them stops binding anyone. Each entry below is one short, exact phrase that names one
binding rule; the test fails, naming the phrase and its file, when a phrase is removed or reworded. The legitimate
path (the current files) must pass. `tests/mutations.json` carries the matching `binding-rule-removed` entry, so the
phrase list counts as evidence only once one of its phrases has been deleted and the resulting failure was seen
(D26, D146). Do not weaken the phrases to make a change fit: change the rule deliberately, then this list with it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# A promoted runtime snapshot carries code and tests only, not the always-loaded instructions (found 14 Dec: the
# promotion suite failed 28 checks for missing AGENTS.md/CLAUDE.md). The rules bind the source repository, so the
# check runs there; in a snapshot (MANIFEST.json, no .git) it is skipped. A missing file in the repo still fails.
pytestmark = pytest.mark.skipif((ROOT / "MANIFEST.json").is_file() and not (ROOT / ".git").exists(),
                                reason="runtime snapshot: the always-loaded instructions live in the source repository")

#: (file, exact phrase, rule the phrase identifies). One phrase per binding safety rule. Phrases are ASCII and lie
#: within one line of their file so a legitimate re-wrap cannot silently match a different rule.
BINDING_RULES = [
    # AGENTS.md — the permanent safety rules
    ("AGENTS.md", "Never terminate processes by hand.", "no-manual-process-termination"),
    ("AGENTS.md", "Never terminate unrelated", "never-unrelated-kilo-claude-trae-processes"),
    ("AGENTS.md", "**No elevation.**", "no-elevation-or-uac-prompt"),
    ("AGENTS.md", "User-space installs only (D11).", "user-space-installs-only"),
    ("AGENTS.md", "If the guard refuses a call, do not work around", "a-privacy-guard-refusal-stops-the-work"),
    ("AGENTS.md", "Never read, list, search or print protected", "no-protected-locations-or-source-material"),
    ("AGENTS.md", "Never commit `privacy/protected_roots.json`,", "no-committing-protected-lists"),
    ("AGENTS.md", "Never put client names, project numbers, real file names, credentials, API keys, tokens or "
                  "session ids", "no-secrets-client-data-or-session-ids"),
    ("AGENTS.md", "**No paid sessions in tests.**", "no-real-worker-or-architect-in-tests"),
    ("AGENTS.md", "No network access in tests.", "no-network-in-tests"),
    ("AGENTS.md", "only through `native.py`", "native-apps-only-through-native-py"),
    ("AGENTS.md", "never run it with `--apply`", "session-purge-never-applied-by-agents"),
    ("AGENTS.md", "**Honesty.**", "honest-reporting-with-measured-counts"),
    ("AGENTS.md", "Never state a number you did not", "never-an-unmeasured-number"),
    ("AGENTS.md", "Keep the runtime standard-library only.", "runtime-standard-library-only"),
    ("AGENTS.md", "`tasks.json` has one writer: `orch.py` under `state.lock`.", "tasks-json-single-writer"),
    ("AGENTS.md", "Commit locally; never push unless the owner says so.", "pushes-only-when-the-owner-says-so"),
    # CLAUDE.md — the Claude-session rules that bind in addition to AGENTS.md
    ("CLAUDE.md", "**`AGENTS.md` is binding and takes precedence**", "agents-md-precedence"),
    ("CLAUDE.md", "Never point tests at real `kilo`/`claude`.", "tests-never-use-real-providers"),
    ("CLAUDE.md", "Never read `<state>/logs/` (raw worker transcripts).", "never-read-raw-worker-transcripts"),
    ("CLAUDE.md", "Never enable an advisor or another billed route", "no-billed-route-without-authorization"),
    ("CLAUDE.md", "Gate commits on pytest's own exit code (never on a pipe's `tail`)", "gate-on-pytests-exit-code"),
    ("CLAUDE.md", "Never rewrite a durable doc with", "no-truncating-durable-docs"),
    ("CLAUDE.md", "Every safety gate needs a test that the legitimate path passes",
     "every-gate-needs-a-legitimate-path-test"),
    ("CLAUDE.md", "Git Bash rewrites arguments that start with `/`; pass prompts to CLIs on stdin.",
     "git-bash-arguments-on-stdin"),
    ("CLAUDE.md", "Done means run the way the owner runs it (D157)", "done-means-the-owners-route"),
]


def _read(file: str) -> str:
    path = ROOT / file
    assert path.is_file(), f"{file} is missing: every binding rule it carries has stopped binding anyone"
    return path.read_text(encoding="utf-8")


def _require(text: str, file: str, phrase: str, rule: str) -> None:
    assert phrase in text, (
        f"{file}: binding rule {rule!r} is no longer stated by the phrase {phrase!r} "
        f"(removed or reworded; restore the rule in {file} and keep this list in step)")


@pytest.mark.parametrize("file,phrase,rule", BINDING_RULES, ids=[r[2] for r in BINDING_RULES])
def test_each_binding_rule_phrase_is_present(file: str, phrase: str, rule: str) -> None:
    _require(_read(file), file, phrase, rule)


def test_the_list_covers_both_files_with_one_phrase_per_rule() -> None:
    assert {f for f, _, _ in BINDING_RULES} == {"AGENTS.md", "CLAUDE.md"}
    assert 15 <= len(BINDING_RULES) <= 30, "keep 15-30 phrases: one per binding safety rule"
    rules = [r for _, _, r in BINDING_RULES]
    assert len(rules) == len(set(rules)), "each rule lists at most one phrase"


def test_every_phrase_occurs_exactly_once_in_its_file() -> None:
    for file, phrase, rule in BINDING_RULES:
        assert phrase == phrase.strip(), (rule, "phrase must not carry surrounding whitespace")
        assert len(phrase) >= 12, (rule, "phrase is too short to identify a rule")
        assert "\n" not in phrase, (rule, "phrase must lie within one line")
        n = _read(file).count(phrase)
        assert n == 1, f"{file}: phrase {phrase!r} of rule {rule!r} occurs {n} times (must be exactly once)"


def test_the_check_notices_a_phrase_that_disappeared() -> None:
    """D26: the check bites. The legitimate path passes and the same text without the phrase is reported."""
    text = _read("AGENTS.md")
    phrase, rule = "**No elevation.**", "no-elevation-or-uac-prompt"
    _require(text, "AGENTS.md", phrase, rule)
    with pytest.raises(AssertionError, match=re.escape(phrase)):
        _require(text.replace(phrase, "Elevation is fine.", 1), "AGENTS.md", phrase, rule)
