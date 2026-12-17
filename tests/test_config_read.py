"""D24 (11 Dec gate, `test_goals` failed once): the supervisor re-reads <state>/config.json every tick while settings
writers replace it; on Windows the open fails with a sharing violation during that moment. Real exclusive handle."""
import ctypes
import json
import sys
import threading
import time
from ctypes import wintypes

import pytest

import orch
from test_principal_resume import env


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sharing modes")
def test_the_tick_config_read_waits_out_a_writer_holding_the_file(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    (e.state / "config.json").write_text(json.dumps({"stall_alert_minutes": 17}), encoding="utf-8")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.CreateFileW(str(e.state / "config.json"), 0x80000000, 0, None, 3, 0x80, None)  # GENERIC_READ, no sharing
    assert h and h != wintypes.HANDLE(-1).value
    threading.Timer(0.3, k.CloseHandle, args=(h,)).start()
    t0 = time.time()
    assert orch.config()["stall_alert_minutes"] == 17                       # waited, then read the owner's value
    assert time.time() - t0 >= 0.2
    assert orch.config()["stall_alert_minutes"] == 17                       # D26: the normal path is unchanged
