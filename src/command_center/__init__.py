"""AI Development Command Center: local supervisor for coding-agent workers and a principal architect.

The modules use flat imports (``import orch``, ``import janitor``) because the supervisor starts its detached
runners as ``python <this dir>/orch.py _runworker ...``; each entry module puts its own directory on sys.path.
"""
import sys
from pathlib import Path

_here = str(Path(__file__).resolve().parent)
if _here not in sys.path:
    sys.path.insert(0, _here)

__version__ = "0.1.0"
