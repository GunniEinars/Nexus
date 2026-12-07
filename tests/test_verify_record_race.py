"""D109: a verify_command record read while its runner replaces it (a Windows sharing violation, PermissionError)
must not abort the supervisor tick (promotion 4098fdf26a1d failed on exactly this, 2026-12-07). The legitimate path:
a complete record is collected as before."""
import json
import pathlib
import sys

import orch
from test_authority_commands import SQLITE


def _env(make_env):
    return make_env(runtime={"goal_verifications": {"ok": {"argv": [sys.executable, "-c", "print(1)"],
                                                           "timeout_s": 30}}}, extra=SQLITE)


def test_a_record_being_replaced_is_skipped_this_tick_not_a_crash(make_env, monkeypatch):
    e = _env(make_env)
    rec_file = orch._vdir() / "C1.json"
    rec_file.write_text(json.dumps({"state": "done", "name": "ok", "exit_code": 0}), encoding="utf-8")
    real = pathlib.Path.read_text

    def locked(self, *a, **k):
        if self.name == "C1.json":
            raise PermissionError(13, "The process cannot access the file", str(self))
        return real(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "read_text", locked)
    assert orch._verification({"criterion_id": "C1", "spec": {"name": "ok"}, "state": "pending"},
                              orch.config()) is None


def test_a_complete_record_is_still_collected(make_env):
    e = _env(make_env)
    head = orch._base_head()
    rec_file = orch._vdir() / "C2.json"
    rec_file.write_text(json.dumps({"state": "done", "name": "ok", "exit_code": 0, "ended_by": None,
                                    "head_before": head, "head_after": head}), encoding="utf-8")
    state, ev = orch._verification({"criterion_id": "C2", "spec": {"name": "ok"}, "state": "pending"}, orch.config())
    assert state == "satisfied" and ev["exit_code"] == 0
