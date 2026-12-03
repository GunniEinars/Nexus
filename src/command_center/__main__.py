"""`python -m command_center <command>` is the same as `python src/command_center/orch.py <command>`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orch  # noqa: E402

if __name__ == "__main__":
    orch.main()
