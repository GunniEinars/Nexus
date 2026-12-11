"""G1 (FINISH_PLAN, must-fix first): a stronger principal review for merge, data and safety paths, and a wiring check.

The headless principal accepted C3A with a data-loss path (`git read-tree --reset -u` over the owner's worktree) and
C12B with a panel that no screen mounted (2026-12-10). This module inspects a finished task's diff mechanically and
returns a section for the principal's prompt:

* **Risk checklist.** When the diff touches merge, git, file-deletion or security paths (by file or by added line),
  the review must name the test that fails without the change, run it against the base to see it fail, and check
  each listed item. Acceptance without that evidence is not allowed.
* **Wiring.** A new UI component (a non-test `.tsx` file under `apps/desktop/src`) must be reachable through imports
  from the app's entry (`main.tsx` / `App.tsx`). An unreachable one is a blocking finding, not a style note.

Read-only: it runs `git diff` in the worktree and reads files; it never changes anything.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

# Paths whose changes always get the stronger review (repository-relative, forward slashes).
RISKY_PATHS = [
    (re.compile(r"(^|/)(integrate_flow|safeint|gitstate|newproject|nexusupdate|appinstall|merge_gate)\.py$"),
     "merge / git / update path"),
    (re.compile(r"(^|/)(orch|commands|store|api|gateway|principal_account|credentials|lowil|sandbox|security"
                r"|localroute|guard\w*)\.py$"), "protected or security module"),
    (re.compile(r"^apps/desktop/src-tauri/"), "desktop launcher (Rust, owner actions)"),
    (re.compile(r"^docs/security/"), "security documents"),
    (re.compile(r"(^|/)\.git/hooks/|(^|/)hooks?/"), "hooks"),
]

# Added-line patterns that make any file risky (data loss, history rewrite, privilege, secrets).
RISKY_LINES = [
    (re.compile(r"read-tree|reset\s+--hard|\breset\b.*-u\b|checkout\s+(-f|--force|--\s)|\bclean\s+-[a-z]*f"),
     "overwrites a worktree or the index"),
    (re.compile(r"rmtree|\.unlink\(|os\.remove\(|Remove-Item|\brm\s+-[a-z]*r|remove_dir_all|remove_file"),
     "deletes files"),
    (re.compile(r"\bpush\b.*(--force|-f\b)|\bpush\b|update-ref|branch\s+-D|reflog\s+expire"),
     "pushes or rewrites refs"),
    (re.compile(r"\bmerge\b.*(--strategy|-X|-s\s)|\bmerge\b"), "merges"),
    (re.compile(r"icacls|integrity|runas|elevat|SeDebug|\btoken\b|credential|api[_-]?key|secret", re.I),
     "privilege, labels or secrets"),
]

CHECKLIST = """\
- Name the test that fails without this change, run it on the base branch (or with the change reverted) and quote the
  failure. No such test means NEEDS_FIX, not acceptance.
- Every destructive step (overwrite, delete, reset, push, ref update) states what it may destroy and is refused when
  the owner has uncommitted or unmerged work there. Find the test for that refusal.
- The legitimate path passes too (D26): a test where the guarded operation succeeds.
- A guard added or changed has a mutation entry in `tests/mutations.json` that the suite kills.
- No secret, token or protected path reaches a prompt, log, report or worker-readable file.
- Nothing here weakens an existing guard (diff the guard's tests: none deleted or loosened)."""

_IMPORT = re.compile(r"""(?:import|export)\s[^'"]*?from\s*['"](\.{1,2}/[^'"]+)['"]|import\(\s*['"](\.{1,2}/[^'"]+)['"]\s*\)"""
                     r"""|^\s*import\s*['"](\.{1,2}/[^'"]+)['"]""", re.M)
_EXTS = (".tsx", ".ts", "/index.tsx", "/index.ts", ".jsx", ".js")
UI_ROOT = "apps/desktop/src"
ENTRIES = ("main.tsx", "App.tsx")


def _git(wt: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    return r.stdout if r.returncode == 0 else ""


def is_test_file(rel: str) -> bool:
    return bool(re.search(r"(\.test\.|\.spec\.|/__tests__/|/test/|/tests/)", rel))


def risk_reasons(changed: list[str], added_lines: list[str]) -> list[str]:
    """Plain-words reasons the diff needs the stronger review (empty when none)."""
    out: list[str] = []
    for path in changed:
        for rx, why in RISKY_PATHS:
            if rx.search(path):
                out.append(f"{path}: {why}")
                break
    seen = set()
    for line in added_lines:
        for rx, why in RISKY_LINES:
            if why not in seen and rx.search(line):
                seen.add(why)
                out.append(f"added code {why}: `{line.strip()[:120]}`")
    return out


def _resolve(src: Path, spec: str, files: set[Path]) -> Path | None:
    base = (src.parent / spec).resolve()
    if base in files:
        return base
    for ext in _EXTS:
        cand = Path(str(base) + ext)
        if cand in files:
            return cand
    return None


def reachable(root: Path) -> set[Path]:
    """Files under `<root>/apps/desktop/src` reachable through relative imports from the app entries, ignoring
    imports made by test files (a test importing a component does not mount it)."""
    ui = root / UI_ROOT
    files = {p.resolve() for p in ui.rglob("*") if p.suffix in (".ts", ".tsx", ".js", ".jsx")
             and "node_modules" not in p.parts}
    todo = [p for p in ((ui / e).resolve() for e in ENTRIES) if p in files]
    seen: set[Path] = set(todo)
    while todo:
        cur = todo.pop()
        if is_test_file(cur.relative_to(root.resolve()).as_posix()):
            continue
        try:
            text = cur.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in _IMPORT.finditer(text):
            spec = m.group(1) or m.group(2) or m.group(3)
            dst = _resolve(cur, spec, files)
            if dst is not None and dst not in seen:
                seen.add(dst)
                todo.append(dst)
    return seen


def unreachable_components(root: Path, added: list[str]) -> list[str]:
    """New non-test `.tsx` files under the UI root that the app never imports (directly or indirectly)."""
    cands = [a for a in added if a.startswith(UI_ROOT + "/") and a.endswith(".tsx") and not is_test_file(a)]
    if not cands:
        return []
    live = reachable(root)
    return [a for a in cands if (root / a).resolve() not in live]


def inspect(worktree: Path, base: str) -> dict:
    """The mechanical review findings for a task's worktree against `base` (merge-base diff)."""
    wt = Path(worktree)
    changed = [line for line in _git(wt, "diff", "--name-only", f"{base}...HEAD").splitlines() if line]
    added = [line for line in _git(wt, "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD").splitlines() if line]
    lines = [line[1:] for line in _git(wt, "diff", "-U0", f"{base}...HEAD", "--", ".", ":(exclude)*.md").splitlines()
             if line.startswith("+") and not line.startswith("+++")]
    return {"risks": risk_reasons(changed, lines), "unreachable": unreachable_components(wt, added),
            "changed": len(changed)}


def review_section(task_id: str, worktree: Path, base: str) -> str:
    """Markdown for the principal's prompt; empty when the diff needs nothing beyond the normal review."""
    try:
        f = inspect(worktree, base)
    except Exception as exc:  # noqa: BLE001 - the review must still happen; say the check did not run
        return (f"\n### {task_id}: the mechanical review check could not run ({type(exc).__name__}); review the diff "
                f"with the stronger checklist below anyway.\n\n{CHECKLIST}\n")
    if not f["risks"] and not f["unreachable"]:
        return ""
    parts = [f"\n### {task_id}: stronger review required (G1)\n"]
    if f["risks"]:
        parts.append("This diff touches merge, data or safety paths:\n" + "".join(f"- {r}\n" for r in f["risks"][:12])
                     + "\nBefore ACCEPTED or MERGED, record in the decision log how each item holds:\n" + CHECKLIST + "\n")
    if f["unreachable"]:
        parts.append("\n**Wiring: blocking.** These new UI components are not reachable from the app's entry (no "
                     "import chain from `main.tsx`/`App.tsx`), so the owner can never see them:\n"
                     + "".join(f"- `{u}`\n" for u in f["unreachable"])
                     + "Send the task back (NEEDS_FIX/CONTINUE) to mount them, or record why they are intentionally "
                       "unmounted. A whole-app test must show the component rendered from `App`.\n")
    return "".join(parts)


if __name__ == "__main__":  # `python review_guard.py <task id> <worktree> [base]`: the same section, for a principal
    import sys
    if len(sys.argv) < 3:
        raise SystemExit("usage: review_guard.py <task id> <worktree> [base]")
    text = review_section(sys.argv[1], Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "main")
    print(text or f"{sys.argv[1]}: no merge, data or safety path touched and no unmounted UI; normal review.")
