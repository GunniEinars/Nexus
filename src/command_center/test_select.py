"""Targeted test selection for faster merge gating (N09, FINISH_PLAN goal G2).

Given the files a task changed, :func:`select` names the pytest and vitest files that can plausibly exercise them, so
a merge gate can run minutes instead of the whole suite. The mapping is static and read-only. A change to a core
file, the test selection or gate itself, the Rust/launcher shell, a package/lock file or more than
:data:`MAX_CHANGED` files asks for the full suite instead, and so does any change the selector cannot map to tests
at all (F01, owner decision 2026-12-11): a targeted set that silently omits an unmapped change could miss its
regression. A fixed smoke set is always returned so the durable-record guards run even when no import points at
them.

The mapping is static and read-only. Python tests are matched by parsing their import statements (``import X`` /
``from X import``); desktop tests by the import specifiers of the ``.test.ts`` / ``.test.tsx`` files under
``apps/desktop/src``. Nothing is executed, imported or written, and the module uses only the standard library.
"""
from __future__ import annotations

import ast
import posixpath
import re
from pathlib import Path, PurePosixPath

#: Tests every targeted run includes. They guard the durable records and the mutation catalogue, which no
#: per-module import can point at.
SMOKE = ("tests/test_docs_integrity.py", "tests/test_mutation_catalogue.py")

#: A change to any of these makes every test potentially relevant. Python names match at any depth (the same
#: module can be imported from ``src/command_center`` or copied into a runtime snapshot); the two desktop paths
#: are matched exactly.
CORE_BASENAMES = frozenset({
    "conftest.py", "orch.py", "api.py", "store.py", "commands.py", "dcc.py", "contracts.py",
})
CORE_PATHS = frozenset({
    "apps/desktop/src/api/bridge.ts",
    "apps/desktop/src/App.tsx",
})

#: The test selection and the gate around it: a change here can change which tests run or how they are retried, so
#: a targeted selection can no longer be trusted. ``mutations.json`` decides which breakages the suite must catch.
#: Matched by basename at any depth, like :data:`CORE_BASENAMES`, because a runtime snapshot can carry the same file.
GATE_BASENAMES = frozenset({
    "test_select.py", "targeted_gate.py", "review_guard.py", "flaky_plugin.py", "mutations.json",
})

#: The desktop launcher is Rust plus Tauri configuration; neither pytest nor vitest can exercise it, so any change
#: under this directory runs the full suite.
TAURI_DIR = "apps/desktop/src-tauri"

#: Package manifests and lock files: a dependency or toolchain change can invalidate any test selection.
PACKAGE_BASENAMES = frozenset({
    "package.json", "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock",
    "bun.lockb", "bun.lock", "Cargo.toml", "Cargo.lock", "pyproject.toml", "requirements.txt",
    "setup.py", "setup.cfg", "Pipfile", "Pipfile.lock", "poetry.lock",
})

#: The task says "more than 25 files changed"; exactly 25 is still targeted.
MAX_CHANGED = 25

PY_SOURCE_DIR = "src/command_center"
DESKTOP_SRC = "apps/desktop/src"

_TS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_TS_INDEX = ("index.ts", "index.tsx", "index.js", "index.jsx")

#: ``import "./x"``, ``import { a } from "./x"``, ``require("./x")``, ``import("./x")`` and re-exports.
_TS_SPEC_RE = re.compile(
    r"""(?:from\s*|require\s*\(\s*|import\s*\(\s*|^[ \t]*import\s+)["']([^"']+)["']""", re.M
)

#: Fallback only for a Python file that cannot be parsed (AST is preferred because it ignores comments/strings).
_PY_IMPORT_RE = re.compile(
    r"^[ \t]*import[ \t]+([A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)", re.M
)
_PY_FROM_RE = re.compile(
    r"^[ \t]*from[ \t]+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)[ \t]+import[ \t]+([^\n#]+)", re.M
)
_DRIVE = re.compile(r"^[A-Za-z]:")


def _relative(repo: Path, path) -> str | None:
    """The repository-relative POSIX form of one changed path, or None when it cannot be placed in the repo."""
    raw = str(path).replace("\\", "/").strip()
    if not raw:
        return None
    while raw.startswith("./"):
        raw = raw[2:]
    if not raw:
        return None
    raw = re.sub(r"/+", "/", raw)
    if _DRIVE.match(raw) or raw.startswith("/"):
        try:
            return Path(raw).resolve().relative_to(repo.resolve()).as_posix()
        except (ValueError, OSError):
            return None
    norm = posixpath.normpath(raw)
    if norm in (".", "..") or norm.startswith("../"):
        return None
    return norm


def _changed_paths(repo: Path, changed: list[str]) -> list[str]:
    """Normalized, de-duplicated, order-preserving changed paths that stay inside the repository."""
    out: list[str] = []
    seen: set[str] = set()
    for path in changed or []:
        rel = _relative(repo, path)
        if rel is None or rel in seen:
            continue
        seen.add(rel)
        out.append(rel)
    return out


def _is_doc(rel: str) -> bool:
    """A documentation change: a ``*.md`` file under ``docs/`` or ``reports/`` (F01)."""
    path = PurePosixPath(rel)
    return path.suffix == ".md" and len(path.parts) > 1 and path.parts[0] in ("docs", "reports")


def _is_test_file(rel: str) -> bool:
    """A changed Python file under ``tests/``: the selector can always act on it (it is itself a test or helper)."""
    return rel.startswith("tests/") and rel.endswith(".py")


def _full_reasons(repo: Path, changed: list[str]) -> list[str]:
    reasons: list[str] = []
    for rel in changed:
        name = PurePosixPath(rel).name
        if rel in CORE_PATHS or name in CORE_BASENAMES:
            reasons.append(f"core file {rel}")
        elif name in GATE_BASENAMES:
            reasons.append(f"the test selection or gate changed ({rel})")
        elif name in PACKAGE_BASENAMES:
            reasons.append(f"package or lock file {rel}")
        elif rel == TAURI_DIR or rel.startswith(TAURI_DIR + "/"):
            # After the package rule: a Cargo.toml/Cargo.lock here is already a full-suite trigger above and keeps
            # its "package or lock file" reason. Every other launcher file needs this rule.
            reasons.append(f"the desktop launcher (Rust) changed ({rel})")
        elif not _mapped(repo, rel):
            # F01: a targeted set is safe only when every change is accounted for. Anything the selector cannot map
            # (a script, a plugin, a new module with no tests, ...) could regress an area no selected test covers.
            reasons.append(f"a change could not be mapped to tests: {rel}")
    if len(changed) > MAX_CHANGED:
        reasons.append(f"{len(changed)} files changed (more than {MAX_CHANGED})")
    return reasons


def _python_imports_regex(text: str) -> set[str]:
    names: set[str] = set()
    for match in _PY_IMPORT_RE.finditer(text):
        for part in match.group(1).split(","):
            module = part.strip().split(" as ")[0].strip()
            if module:
                names.add(module)
    for match in _PY_FROM_RE.finditer(text):
        module = match.group(1)
        names.add(module)
        if module == "command_center":
            imported = match.group(2).strip().strip("()")
            for part in imported.split(","):
                alias = part.strip().split(" as ")[0].strip()
                if alias and alias != "*":
                    names.add(alias)
    return names


def _python_imports(text: str) -> set[str]:
    """Module names a Python file imports, as ``import X`` / ``from X import`` would name them."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return _python_imports_regex(text)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                names.add(module)
            # ``from command_center import X`` names a module even though it is a package import; a relative
            # ``from . import X`` names a sibling module. Other packages may export objects, so their names are
            # not treated as modules to avoid false matches.
            if module in ("", "command_center") or node.level:
                for alias in node.names:
                    if alias.name != "*":
                        names.add(alias.name)
    return names


def _imports_module(names: set[str], module: str) -> bool:
    return any(name == module or name.endswith("." + module) for name in names)


def _python_dependents(repo: Path, module: str) -> list[str]:
    """``tests/test_*.py`` files that import ``module`` (static scan)."""
    out: list[str] = []
    tests_dir = repo / "tests"
    if not tests_dir.is_dir():
        return out
    for test in sorted(tests_dir.glob("test_*.py")):
        try:
            text = test.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _imports_module(_python_imports(text), module):
            out.append(test.relative_to(repo).as_posix())
    return out


def _is_vitest_test(name: str) -> bool:
    return name.endswith(".test.ts") or name.endswith(".test.tsx")


def _vitest_tests_in_dir(repo: Path, directory: str) -> list[str]:
    """``*.test.ts(x)`` files directly in ``directory`` (repo-relative POSIX)."""
    folder = repo / directory
    if not folder.is_dir():
        return []
    return [f.relative_to(repo).as_posix() for f in sorted(folder.iterdir())
            if f.is_file() and _is_vitest_test(f.name)]


def _ts_specs(text: str) -> list[str]:
    return [match.group(1) for match in _TS_SPEC_RE.finditer(text)]


def _resolve_ts_spec(base_dir: str, spec: str) -> str | None:
    """Resolve one import specifier to a repository path (without an extension), or None for a package."""
    if spec.startswith("."):
        joined = posixpath.join(base_dir, spec)
    elif spec.startswith("@/") or spec.startswith("~/"):
        joined = posixpath.join(DESKTOP_SRC, spec[2:])
    else:
        return None
    norm = posixpath.normpath(joined)
    if norm in (".", "..") or norm.startswith("../"):
        return None
    return norm


def _spec_points_to(target: str, changed: str) -> bool:
    if target == changed:
        return True
    if any(target + ext == changed for ext in _TS_EXTENSIONS):
        return True
    return any(posixpath.join(target, index) == changed for index in _TS_INDEX)


def _vitest_importers(repo: Path, changed: str) -> list[str]:
    """Desktop tests that import the changed file through a relative or ``@/`` path (static scan)."""
    src = repo / DESKTOP_SRC
    if not src.is_dir():
        return []
    out: list[str] = []
    for test in sorted(src.rglob("*")):
        if not test.is_file() or not _is_vitest_test(test.name):
            continue
        test_rel = test.relative_to(repo).as_posix()
        try:
            text = test.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        base = posixpath.dirname(test_rel)
        for spec in _ts_specs(text):
            target = _resolve_ts_spec(base, spec)
            if target is not None and _spec_points_to(target, changed):
                out.append(test_rel)
                break
    return out


def _mapped(repo: Path, rel: str) -> bool:
    """Whether the selector can map this changed path to tests (F01, owner decision 2026-12-11).

    Mappable: a documentation ``*.md`` under ``docs/``/``reports/``, a ``tests/`` Python file, a Python module
    under ``src/command_center`` with a known test or a test that imports it, or a desktop source under
    ``apps/desktop/src`` with a neighbouring ``.test.ts(x)`` file or a vitest test that imports it. Anything else
    is unmapped, and :func:`select` runs the full suite rather than a targeted set that omits it.
    """
    if _is_doc(rel) or _is_test_file(rel):
        return True
    if rel.startswith(PY_SOURCE_DIR + "/") and rel.endswith(".py"):
        module = PurePosixPath(rel).stem
        return (repo / "tests" / f"test_{module}.py").is_file() or bool(_python_dependents(repo, module))
    if rel.startswith(DESKTOP_SRC + "/"):
        return (bool(_vitest_tests_in_dir(repo, PurePosixPath(rel).parent.as_posix()))
                or bool(_vitest_importers(repo, rel)))
    return False


def select(repo: Path, changed: list[str]) -> dict:
    """Map the changed files to the test files that can exercise them.

    Returns ``{"pytest": [...], "vitest": [...], "full": bool, "reason": str}`` with repository-relative POSIX
    paths, sorted and without duplicates. ``full`` asks the caller to run the complete suite; ``reason`` is a
    plain-English explanation suitable for the owner. The smoke set is always present in ``pytest``.
    """
    repo = Path(repo)
    rels = _changed_paths(repo, changed)
    reasons = _full_reasons(repo, rels)
    if reasons:
        return {"pytest": list(SMOKE), "vitest": [], "full": True,
                "reason": "full test suite: " + "; ".join(reasons)}

    pytest_files: set[str] = set()
    vitest_files: set[str] = set()
    for rel in rels:
        path = PurePosixPath(rel)
        if path.parent == PurePosixPath(PY_SOURCE_DIR) and path.suffix == ".py":
            module = path.stem
            pytest_files.update(_python_dependents(repo, module))
            direct = f"tests/test_{module}.py"
            if (repo / direct).is_file():
                pytest_files.add(direct)
        elif rel.startswith("tests/") and rel.endswith(".py"):
            # A deleted test has nothing to run; a renamed one also appears under its new path. Only an
            # existing file is named, so the caller's pytest command cannot fail on a missing path.
            if (repo / rel).is_file():
                pytest_files.add(rel)
        elif rel.startswith(DESKTOP_SRC + "/"):
            vitest_files.update(_vitest_tests_in_dir(repo, path.parent.as_posix()))
            vitest_files.update(_vitest_importers(repo, rel))

    pytest_files.update(SMOKE)
    pytest_list = sorted(pytest_files)
    vitest_list = sorted(vitest_files)
    if not rels:
        reason = "targeted tests: no changed files; smoke set only"
    else:
        reason = (f"targeted tests: {len(pytest_list)} pytest file(s) and {len(vitest_list)} vitest file(s) "
                  f"for {len(rels)} changed file(s); smoke set always included")
    return {"pytest": pytest_list, "vitest": vitest_list, "full": False, "reason": reason}
