"""D110: a test run never touches live NEXUS state through inherited supervisor variables."""
import os

import orch
from conftest import NEXUS_RUNTIME_VARS


def test_supervisor_variables_are_cleared_for_every_test():
    assert not any(os.environ.get(v) for v in NEXUS_RUNTIME_VARS)
    assert orch._data_root() is None                         # no data root: no live slots, no live state
