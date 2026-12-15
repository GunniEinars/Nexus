"""Generic task builder: render a worker prompt (preamble + package section) and build a task record.

Generic re-implementation of the source harness's per-release task generator (which hardcoded package lists,
branches and ports). Used by `orch.py new ...`; `orch.py add <task.json>` still accepts a hand-written record.

Placeholders replaced in the preamble and the package-specific section:
  {ID} {ID_LOWER} {WORKTREE} {BRANCH} {BASE} {PHASE} {CDP_PORT} {STATE_DIR} {DONE_FILE}
  {ORCH} {NATIVE} {PYTHON} {MAIN_CHECKOUT} {GUARD} {NATIVE_ROOT}
"""
from __future__ import annotations

import argparse
from pathlib import Path

import orch


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--id", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("--base", default=None, help="base ref (default: configured base_branch)")
    ap.add_argument("--worktree", default=None, help="default: <worktree_parent>/<worktree_prefix><branch>")
    ap.add_argument("--phase", default="", help="binding specification file for the worker")
    ap.add_argument("--specific", default=None, help="package-specific prompt section appended to the preamble")
    ap.add_argument("--preamble", default=None, help="default: configured preamble_file")
    ap.add_argument("--priority", type=int, default=50)
    ap.add_argument("--depends", default="", help="comma-separated task ids that must be MERGED first")
    ap.add_argument("--cdp-port", type=int, default=None)
    ap.add_argument("--model", default=None, help="per-task worker model override")
    ap.add_argument("--harness", default=None, choices=["agy", "codex"],
                    help="D92: run this task on an integrated harness instead of the project worker command")
    ap.add_argument("--state", default="READY", help="initial state (READY, HOLD, ...)")
    ap.add_argument("--scope", action="append", default=[],
                    help="repo-relative glob the task may write (repeatable); enforced when enforce_write_scopes")
    ap.add_argument("--requires", action="append", default=[],
                    help="D182: a repo-relative path that must exist before dispatch (repeatable)")
    ap.add_argument("--requires-research", action="append", default=[], metavar="PATH[:MIN_FILES]",
                    help="D182: a path under the staged research sources that must exist (with at least MIN_FILES files)")


def render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def build(ns: argparse.Namespace) -> dict:
    orch._need()
    S = orch.S
    tid = ns.id
    if not orch.valid_task_id(tid):  # R7C: the id becomes <state>/prompts/<id>.md; '../x' or 'CON' must not
        raise SystemExit(f"invalid task id {tid!r}: [A-Z][A-Z0-9-]{{0,31}}, not a Windows device name")
    if not orch.valid_branch(ns.branch):  # R7C: the branch names the default worktree folder
        raise SystemExit(f"invalid branch {ns.branch!r}: a name git accepts, without '..' or path escapes")
    worktree = Path(ns.worktree) if ns.worktree else S.worktree_parent / f"{S.worktree_prefix}{ns.branch}"
    if not ns.worktree:  # the derived folder must stay inside worktree_parent
        root = Path(S.worktree_parent).resolve()
        if root != worktree.resolve() and root not in worktree.resolve().parents:
            raise SystemExit(f"branch {ns.branch!r} would place the worktree outside {root}")
    base = ns.base or S.base_branch
    here = Path(orch.__file__).resolve().parent
    values = {
        "ID": tid, "ID_LOWER": tid.lower(), "WORKTREE": worktree.as_posix(), "BRANCH": ns.branch, "BASE": base,
        "PHASE": ns.phase, "CDP_PORT": str(ns.cdp_port or ""), "STATE_DIR": orch.STATE.as_posix(),
        "DONE_FILE": (orch.DONE / f"{tid}.json").as_posix(), "ORCH": (here / "worker_cli.py").as_posix(),  # D116
        "NATIVE": (here / "native.py").as_posix(), "PYTHON": Path(S.python).as_posix(),
        "MAIN_CHECKOUT": S.main_checkout.as_posix(), "GUARD": S.privacy_guard_script.as_posix(),
        "NATIVE_ROOT": S.native_instances_root.as_posix(),
    }
    preamble = Path(ns.preamble) if ns.preamble else S.preamble_file
    text = preamble.read_text(encoding="utf-8") if preamble.is_file() else ""
    if ns.specific:
        text += Path(ns.specific).read_text(encoding="utf-8")
    if not text.strip():
        raise SystemExit(f"no prompt text: preamble {preamble} missing and no --specific section given")
    orch.PROMPTS.mkdir(parents=True, exist_ok=True)
    prompt = orch.PROMPTS / f"{tid}.md"
    prompt.write_text(render(text, values), encoding="utf-8")
    task = {"id": tid, "kind": "package", "priority": ns.priority, "worktree": worktree.as_posix(),
            "branch": ns.branch, "base": base, "prompt_file": str(prompt),
            "depends_on": [d.strip() for d in ns.depends.split(",") if d.strip()], "state": ns.state}
    if ns.cdp_port:
        task["cdp_port"] = ns.cdp_port
    if ns.model:
        task["model"] = ns.model
    if ns.harness:
        task["harness"] = ns.harness
    if ns.scope:
        import scope
        task["write_scope"] = [scope.normalize_pattern(s) for s in ns.scope]  # rejects '..' and absolute paths
    reqs: list = list(getattr(ns, "requires", None) or [])
    for item in getattr(ns, "requires_research", None) or []:
        path, _, n = str(item).partition(":")
        reqs.append({"path": path, "root": "research", "kind": "dir", "min_files": int(n) if n.isdigit() else 1})
    if reqs:
        task["requires"] = reqs
    return task
