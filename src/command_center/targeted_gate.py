"""G2 (FINISH_PLAN, faster gating): the targeted merge gate.

A project's `merge_gate` (owner config, `<state>/config.json`) may run this file instead of the whole suite:
`<python> src/command_center/targeted_gate.py`. In the gate's fresh Low clone of the merged head it takes the files
the merge changed (first parent `HEAD^1` against `HEAD`), asks `test_select` which pytest and vitest files can
exercise them, and runs those plus the smoke set. A change to a core file, a package file or more than
`test_select.MAX_CHANGED` files runs the complete pytest suite instead. Desktop changes also run `tsc --noEmit`.

The full gate is not replaced: Update NEXUS still requires (or runs) a full clean passing gate of the exact commit
(nexusupdate.FULL_GATE), and the nightly full gate stays. Exit code: 0 only when every step passed.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import test_select  # noqa: E402

PYTEST = ["-m", "pytest", "-q", "-p", "no:cacheprovider"]


def changed_files(repo: Path) -> list[str]:
    """Files the head commit changed against its first parent (a merge: what the merged task brought in)."""
    r = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", "HEAD^1", "HEAD"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("cannot list the merge's changes: " + r.stderr.strip()[:300])
    return [line for line in r.stdout.splitlines() if line]


def plan(repo: Path, python: str = sys.executable) -> tuple[list[list[str]], str]:
    """The commands to run (argv lists, cwd = repo unless the first element is a `cd` marker) and the reason."""
    changed = changed_files(repo)
    sel = test_select.select(repo, changed)
    if sel["full"]:
        return [[python, *PYTEST]], sel["reason"]
    steps = [[python, *PYTEST, *sel["pytest"]]]
    if sel["vitest"] or any(c.startswith(test_select.DESKTOP_SRC + "/") for c in changed):
        npm = "npm.cmd" if os.name == "nt" else "npm"
        npx = "npx.cmd" if os.name == "nt" else "npx"
        if sel["vitest"]:
            rel = [v[len("apps/desktop/"):] for v in sel["vitest"]]
            # the clone's node_modules is a read-only link at Low: vitest must not touch its module cache there
            steps.append(["@apps/desktop", npm, "test", "--", *rel, "--fsModuleCache=false"])
        steps.append(["@apps/desktop", npx, "tsc", "--noEmit"])
    return steps, sel["reason"]


def run(repo: Path, steps: list[list[str]]) -> int:
    worst = 0
    for argv in steps:
        cwd = repo
        if argv and argv[0].startswith("@"):
            cwd, argv = repo / argv[0][1:], argv[1:]
        print("[targeted-gate] run:", " ".join(argv), flush=True)
        code = subprocess.run(argv, cwd=str(cwd)).returncode
        print(f"[targeted-gate] exit {code}", flush=True)
        worst = worst or code
    return worst


def main() -> int:
    repo = Path.cwd()
    steps, reason = plan(repo)
    print(f"[targeted-gate] {reason}", flush=True)
    return run(repo, steps)


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    sys.exit(main())
