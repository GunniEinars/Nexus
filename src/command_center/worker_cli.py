"""The worker-facing supervisor commands (D116): only the heavy and native lane locks.

Workers used to be told to run `orch.py heavy ...`. The content-free guard judges a command by the script it runs and
scans that script's whole text; orch.py legitimately contains housekeeping code that walks folders, so every lane
request was refused as a "recursive enumeration" (R16A, R16B). This entry point runs only the lane commands, so the
guard judges exactly what executes, and workers no longer reach the rest of the supervisor CLI (least privilege).
"""
import sys

ALLOWED = {"heavy"}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ALLOWED:
        print("worker_cli: only `heavy acquire|release|show [--lane native] --package <ID>` is available to workers",
              file=sys.stderr)
        return 2
    import orch
    orch.main(argv)
    return 0


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    sys.exit(main(sys.argv[1:]))
