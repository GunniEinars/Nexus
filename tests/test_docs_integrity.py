"""Durable records must never shrink silently (found 2026-12-05: two doc patches truncated EVIDENCE.md and
DECISIONS.md with an `open(p, "w").write(open(p).read() + ...)` pattern; restored from git). These are the
project's permanent memory (AGENTS.md, D47): decisions stay contiguous, evidence keeps its historical runs, the
mandate registry keeps every mandate. Skipped inside a runtime snapshot (no docs there)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
pytestmark = pytest.mark.skipif(not (DOCS / "DECISIONS.md").exists(), reason="runtime snapshot without docs")


def test_decisions_are_contiguous_from_d1_without_duplicates():
    nums = [int(n) for n in re.findall(r"^## D(\d+)\b", (DOCS / "DECISIONS.md").read_text(encoding="utf-8"), re.M)]
    assert nums, "no decisions found"
    assert sorted(nums) == list(range(1, max(nums) + 1)), "decision records missing or duplicated"


def test_evidence_keeps_its_historical_runs():
    text = (DOCS / "operations" / "EVIDENCE.md").read_text(encoding="utf-8")
    for anchor in ("## R1 —", "## R2 —", "## R3 —", "## R4 —", "## Mission 03", "## R6 —",
                   "## Kilo native cancellation qualification over ACP", "## W3 native capture qualification"):
        assert anchor in text, f"EVIDENCE.md lost: {anchor}"


def test_mandate_registry_keeps_every_mandate_and_its_verbatim_file():
    reg = (DOCS / "product" / "MANDATES.md").read_text(encoding="utf-8")
    for mid in ("M01", "M04", "REC", "GOALS", "DEC2", "POL1", "POL2", "HOST", "INK", "LAI"):
        assert re.search(rf"^\| {mid} \|", reg, re.M), f"registry lost {mid}"
    for link in re.findall(r"\]\((mandates/[^)]+\.md)\)", reg):
        assert (DOCS / "product" / link).is_file(), f"missing verbatim mandate file {link}"


def test_no_control_characters_in_tracked_text():
    """2026-12-08: patch scripts written through shell heredocs turned `\b`, `\a`, `\1` and `\3` into control
    characters in docs and in a test regex (which then matched nothing and passed vacuously). Text files must not
    carry C0 control characters other than tab, newline and carriage return."""
    import subprocess
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        pytest.skip("not a Git checkout (runtime snapshot)")
    names = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True,
                           check=True).stdout.splitlines()
    bad = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
    ext = (".py", ".md", ".ts", ".tsx", ".rs", ".json", ".toml", ".js", ".css", ".ps1", ".txt", ".yml", ".yaml")
    hits = []
    for n in names:
        if n.endswith(ext) and (root / n).is_file():
            for i, line in enumerate((root / n).read_text(encoding="utf-8", errors="replace").split("\n"), 1):
                if bad.search(line):
                    hits.append(f"{n}:{i}")
    assert not hits, hits
    assert bad.search("a\bb") and not bad.search("a\tb\r")                # the check itself bites (D26)
