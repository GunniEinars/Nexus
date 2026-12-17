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

import json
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

# The privilege/secret rule alone ignores prose: a comment or a docstring saying "token" is not code that uses one.
# The overwrite, delete, push and merge rules still fire on every added line (N36).
PRIVILEGE_REASON = "privilege, labels or secrets"
_TRIPLES = ('"""', "'''")
# A quoted literal that names a test file, e.g. an entry in a list: `"tests/test_docs_integrity.py",`.
_TEST_PATH_RE = re.compile(
    r"(^|/)(?:tests?|__tests__)/|(^|/)test_[A-Za-z0-9_]+\.(?:py|tsx?|jsx?)$|\.(?:test|spec)\.[A-Za-z0-9]+$",
    re.I)
_LITERAL_RE = re.compile(r"""^(?:[rRbBuU]{0,2})(?P<q>\"\"\"|'''|\"|')(?P<body>.*)(?P=q)$""", re.S)
_JS_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")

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


def _string_literal_body(text: str) -> str | None:
    """The body of a line that is nothing but one quoted literal (an optional trailing comma allowed), else None."""
    s = text.strip()
    if s.endswith(","):
        s = s[:-1].rstrip()
    m = _LITERAL_RE.match(s)
    return m.group("body") if m else None


def _is_test_path_literal(text: str) -> bool:
    """Whether this line is only a string literal naming a test file (test data, not code that uses a word)."""
    body = _string_literal_body(text)
    return body is not None and bool(_TEST_PATH_RE.search(body))


def _comment_or_docstring(path: str, text: str, state: dict) -> bool:
    """True when the added line is only prose: a comment, a docstring line, or a test-file path literal.

    `state["doc"]` carries an open triple-quoted string across consecutive added lines (reset at each hunk by the
    caller), so a docstring body does not trigger the privilege/secret rule. Code lines -- including a code line with
    a trailing comment, a TS/JS `#private` field, or code after a closed block comment -- are never prose, so a real
    use of `icacls`, `token =` or `get_secret(` still fires.
    """
    s = text.strip()
    if not s:
        return True
    if state.get("doc"):
        if any(q in s for q in _TRIPLES):
            state["doc"] = False
        return True
    if s.startswith("//"):
        return True
    if s.startswith("/*"):
        end = s.find("*/")
        return end == -1 or not s[end + 2:].strip()
    if s.startswith("*/"):
        return not s[2:].strip()
    if s.startswith("#"):
        if path.lower().endswith(_JS_SUFFIXES):
            return len(s) == 1 or s[1].isspace() or s[1] == "!"  # `#private` is TS/JS code, not a comment
        return True
    if re.match(r"^\*(?:\s|/|$)", s):  # a C-style block comment continuation
        return True
    for q in _TRIPLES:
        if s.startswith(q):
            if q not in s[len(q):]:  # an opening delimiter: the rest of the docstring follows on later lines
                state["doc"] = True
                return True
            pattern = r"(?:[rRbBuU]{0,2})" + re.escape(q) + r".*" + re.escape(q)
            return bool(re.fullmatch(pattern, s, re.S))  # prose only when the line is nothing but the literal
    return _is_test_path_literal(s)


def risk_reasons(changed: list[str], added_lines: list) -> list[str]:
    """Plain-words reasons the diff needs the stronger review (empty when none).

    `added_lines` holds plain strings or `(path, line)` pairs (and, from `inspect`, `(path, line, prose)` triples).
    A finding names its file path when one is known, so the principal can go straight to it.
    """
    out: list[str] = []
    for path in changed:
        for rx, why in RISKY_PATHS:
            if rx.search(path):
                out.append(f"{path}: {why}")
                break
    seen = set()
    state = {"doc": False}
    last_path: str | None = None
    for item in added_lines:
        prose: bool | None = None
        if isinstance(item, tuple):
            if len(item) == 3:
                path, line, prose = item
            else:
                path, line = item
        else:
            path, line = "", item
        if prose is None:
            if path != last_path:
                state = {"doc": False}
                last_path = path
            prose = _comment_or_docstring(path, line, state)
        for rx, why in RISKY_LINES:
            key = (path, why)
            if key in seen or (prose and why == PRIVILEGE_REASON):
                continue
            if rx.search(line):
                seen.add(key)
                where = f"{path}: " if path else ""
                out.append(f"{where}added code {why}: `{line.strip()[:120]}`")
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


def _diff_path(raw: str) -> str:
    """The repository-relative path from a `+++ b/...` header (empty for `/dev/null`)."""
    raw = raw.strip()
    if raw == "/dev/null":
        return ""
    if raw.startswith('"') and raw.endswith('"'):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = raw[1:-1]
    return raw[2:] if raw.startswith(("a/", "b/")) else raw


def _added_lines_with_path(diff_text: str) -> list[tuple[str, str, bool]]:
    """Added lines as `(path, text, prose)`, with the docstring state reset at every file and hunk boundary.

    Resetting per hunk keeps an unclosed docstring in one hunk from swallowing a real code line in the next.
    """
    out: list[tuple[str, str, bool]] = []
    path = ""
    state = {"doc": False}
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            path, state = "", {"doc": False}
        elif line.startswith("@@"):
            state = {"doc": False}
        elif line.startswith("+++ "):
            path = _diff_path(line[4:])
        elif line.startswith("+") and not line.startswith("+++"):
            text = line[1:]
            out.append((path, text, _comment_or_docstring(path, text, state)))
    return out


def inspect(worktree: Path, base: str) -> dict:
    """The mechanical review findings for a task's worktree against `base` (merge-base diff)."""
    wt = Path(worktree)
    changed = [line for line in _git(wt, "diff", "--name-only", f"{base}...HEAD").splitlines() if line]
    added = [line for line in _git(wt, "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD").splitlines() if line]
    lines = _added_lines_with_path(
        _git(wt, "diff", "-U0", f"{base}...HEAD", "--", ".", ":(exclude)*.md"))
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
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    import sys
    if len(sys.argv) < 3:
        raise SystemExit("usage: review_guard.py <task id> <worktree> [base]")
    text = review_section(sys.argv[1], Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "main")
    print(text or f"{sys.argv[1]}: no merge, data or safety path touched and no unmounted UI; normal review.")
