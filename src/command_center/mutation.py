"""MUTATE (owner mandate, D146): a safety check counts as evidence only once it has been shown to FAIL against a
deliberately broken implementation.

`tests/mutations.json` is the catalogue. Each entry names a safety check, one exact text replacement that breaks
the guarded code (`file`, `old` -> `new`; `old` must occur exactly once at HEAD) and the tests that must then fail.

`dcc gate mutate` runs it under the host heavy lane (D144), in a throwaway detached worktree of HEAD:
1. **Legitimate path (D26).** The listed tests pass on the unbroken code.
2. **Mutation.** With the replacement applied, the listed tests must fail. A test run that still passes is a
   **survivor**: that check is not evidence until its test is fixed.

Results go to `<data root>/gates/<utc>-mutate-<head>/mutate.json`. The worktree is removed afterwards.
`tests/test_mutation_catalogue.py` keeps the catalogue honest in every gate: each `old` still matches exactly once.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

CATALOGUE = Path("tests") / "mutations.json"


def load(repo: Path) -> list[dict]:
    return json.loads((repo / CATALOGUE).read_text(encoding="utf-8"))["mutations"]


def check_catalogue(repo: Path) -> list[str]:
    """Problems with the catalogue against the working tree (empty when every entry applies exactly once)."""
    problems, seen = [], set()
    for m in load(repo):
        mid = m.get("id")
        if not mid or mid in seen:
            problems.append(f"missing or duplicate id: {mid!r}")
        seen.add(mid)
        for k in ("file", "old", "new", "tests", "guards"):
            if not m.get(k):
                problems.append(f"{mid}: no {k}")
        f = repo / m.get("file", "")
        if not f.is_file():
            problems.append(f"{mid}: {m.get('file')} not found")
            continue
        n = f.read_text(encoding="utf-8").count(m.get("old", "\0"))
        if n != 1:
            problems.append(f"{mid}: `old` occurs {n} times in {m['file']} (must be exactly once)")
        if m.get("old") == m.get("new"):
            problems.append(f"{mid}: `new` equals `old`")
    return problems


def _pytest(argv_tests: list[str], cwd: Path, env: dict, timeout: int) -> tuple[int | None, str]:
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *argv_tests],
                           cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timed out"
    lines = [l for l in (r.stdout + r.stderr).strip().splitlines() if l.strip()]
    return r.returncode, (lines[-1] if lines else "")[:300]


def run(repo: Path, out_dir: Path, env: dict, only: list[str] | None = None, timeout: int = 900) -> dict:
    """Run the catalogue in a detached worktree of HEAD. The caller holds the host heavy lane."""
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    wt = out_dir / "wt"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "--detach", str(wt), head], capture_output=True,
                   check=True)
    results = []
    try:
        problems = check_catalogue(wt)
        for m in load(wt):
            if only and m["id"] not in only:
                continue
            if any(p.startswith(f"{m['id']}:") for p in problems):
                results.append({"id": m["id"], "verdict": "invalid", "why": [p for p in problems
                                                                              if p.startswith(f"{m['id']}:")]})
                continue
            f = wt / m["file"]
            original = f.read_text(encoding="utf-8")
            t0 = time.time()
            base_code, base_sum = _pytest(m["tests"], wt, env, timeout)
            f.write_text(original.replace(m["old"], m["new"], 1), encoding="utf-8")
            try:
                mut_code, mut_sum = _pytest(m["tests"], wt, env, timeout)
            finally:
                f.write_text(original, encoding="utf-8")
            if base_code != 0:
                verdict = "baseline_failed"       # the legitimate path does not pass: fix before judging
            elif mut_code == 0:
                verdict = "survived"              # the check did not notice the breakage: not evidence
            else:
                verdict = "killed"
            results.append({"id": m["id"], "guards": m["guards"], "verdict": verdict, "tests": m["tests"],
                            "baseline": {"exit": base_code, "summary": base_sum},
                            "mutated": {"exit": mut_code, "summary": mut_sum},
                            "seconds": round(time.time() - t0, 1)})
    finally:
        subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt)], capture_output=True)
        shutil.rmtree(wt, ignore_errors=True)
        subprocess.run(["git", "-C", str(repo), "worktree", "prune"], capture_output=True)
    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in ("killed", "survived", "baseline_failed",
                                                                        "invalid")}
    return {"head": head, "results": results, "counts": counts,
            "verdict": "passed" if results and counts["killed"] == len(results) else "failed"}
