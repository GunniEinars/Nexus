"""D176: owner alerts reach the desktop while the app is closed, once per alert occurrence; with the app open, nothing
is sent (its banners show the alerts)."""
import alerts
import dcc


def test_alerts_reach_the_desktop_only_while_the_app_is_closed_and_once(tmp_path):
    root, kd = tmp_path / "data", tmp_path / "keeper"
    root.mkdir()
    kd.mkdir()
    alerts.raise_alert(root, "stuck-p1", "p1: nothing has moved for 11 min while work waits.")
    calls = []

    def runner(argv, env):
        calls.append((argv, env))
        return 0
    assert dcc.keeper_notify(kd, root, runner, app_open=True) == [] and not calls       # the app shows it
    assert dcc.keeper_notify(kd, root, runner, app_open=False) == ["stuck-p1"]
    assert len(calls) == 1 and "nothing has moved" not in " ".join(calls[0][0])       # text only via env
    assert dcc.keeper_notify(kd, root, runner, app_open=False) == []                   # once
    alerts.raise_alert(root, "stuck-p1", "again")                                       # a new occurrence
    assert dcc.keeper_notify(kd, root, runner, app_open=False) == ["stuck-p1"]
