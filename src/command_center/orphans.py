"""List verified abandoned processes of this workspace's build output (detection only).

  python orphans.py list         # janitor-verified orphans (build output only, parent gone, >60 min, idle >=10 min)

The source harness also had an owner-only `terminate` subcommand guarded by a Claude Code permission rule. It was
deliberately NOT carried into this project (docs/DECISIONS.md D1): no part of the Command Center terminates
processes. The owner ends reported orphans manually (Task Manager) at convenience.
Selection is janitor.select(): the executable must lie in the configured build output; installed applications,
editors, workers and system processes can never qualify.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import janitor  # noqa: E402
import orch  # noqa: E402


def verified() -> list[dict]:
    orch._need()
    state = orch.STATE / "janitor.json"
    parents = janitor.snapshot()
    procs = {pid: i for pid in parents if (i := janitor.info(pid))}
    observed = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    pids = janitor.select(procs, parents, observed, time.time(), janitor.DEFAULTS)
    return [{"pid": p, "exe": procs[p]["path"].rsplit("/", 1)[-1],
             "build_dir": janitor._build_dir(procs[p]["path"]) or "",
             "age_min": round((time.time() - procs[p]["created"]) / 60)} for p in pids]


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd != "list":
        raise SystemExit("only 'list' is supported; this project never terminates processes (DECISIONS D1)")
    orch.configure()
    print(json.dumps(verified(), indent=1))
