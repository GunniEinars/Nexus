"""G18 / D85: the native process tree is validated by creation time; a recycled parent id never adopts an unrelated
process, and a root whose start time changed yields nothing but itself (D26: the legitimate tree is still found)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import native  # noqa: E402


def setup(monkeypatch, parents, starts):
    monkeypatch.setattr(native.janitor, "snapshot", lambda: parents)
    monkeypatch.setattr(native, "_created", lambda pid: starts.get(pid))


def test_legitimate_tree_is_found(monkeypatch):
    # dev command 100 -> app 200 -> webview 300, 301
    setup(monkeypatch, {200: 100, 300: 200, 301: 200, 999: 1}, {100: 10, 200: 11, 300: 12, 301: 13, 999: 5})
    assert sorted(native.descendants(100, pid_start=10)) == [100, 200, 300, 301]


def test_recycled_parent_id_does_not_adopt_an_unrelated_process(monkeypatch):
    # 400 names 200 as parent but was created BEFORE 200 existed: an unrelated process that inherited the pid number
    setup(monkeypatch, {200: 100, 400: 200}, {100: 10, 200: 11, 400: 3})
    assert sorted(native.descendants(100, pid_start=10)) == [100, 200]


def test_reused_root_pid_yields_only_itself(monkeypatch):
    setup(monkeypatch, {200: 100}, {100: 99, 200: 100})
    assert native.descendants(100, pid_start=10) == [100]       # recorded start 10, current process started at 99
    assert native.tree_windows.__code__.co_argcount == 2
