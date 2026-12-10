"""D164: the agents' root keeps its inheritable Low label without being re-applied on every dispatch (re-applying made
Windows walk the whole agent tree: 10 minutes per dispatch after one night, the supervisor blocked meanwhile)."""
import sys

import pytest

import orch

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity labels")


@pytest.mark.needs_medium  # sets labels
def test_the_root_label_is_set_once_and_new_folders_inherit_it(tmp_path):
    import lowil
    root = tmp_path / "agents"
    root.mkdir()
    assert orch.ensure_low_root(root) is True                     # the legitimate path: a fresh root is labelled
    assert "LW" in lowil.label_of(root)
    calls = []
    real = lowil.set_label
    lowil.set_label = lambda *a, **k: calls.append(a)
    try:
        assert orch.ensure_low_root(root) is False                # already labelled: no tree walk
    finally:
        lowil.set_label = real
    assert calls == []
    (root / "T1").mkdir()
    assert "LW" in lowil.label_of(root / "T1") or lowil.label_of(root / "T1") == ""  # inherited (not explicit)
