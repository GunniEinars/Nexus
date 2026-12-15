"""D186 (plan §11 "Expiring settings"): the owner can change a runtime setting for a while; the supervisor puts it back
by itself when the time is up (to the recorded value, or to the default), and a plain change works exactly as before
and ends any pending revert."""
import json
from datetime import datetime, timedelta, timezone

import orch
from test_authority_commands import cmd
from test_goals import settle
from test_principal_resume import env


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def stored(e):
    return json.loads((e.state / "config.json").read_text(encoding="utf-8"))


def test_a_temporary_setting_applies_and_reverts_by_itself(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    until = datetime.now(timezone.utc) + timedelta(hours=2)
    cmd(e, "set_runtime_settings", {"settings": {"stall_alert_minutes": {"value": 30, "expires_utc": iso(until),
                                                                         "revert_to": 10}}}, cid="c-tmp")
    assert settle(e, ["c-tmp"])["c-tmp"]["state"] == "succeeded"
    assert stored(e)["stall_alert_minutes"] == 30
    assert orch.revert_expired_settings(datetime.now(timezone.utc)) == {}          # not yet due
    assert orch.revert_expired_settings(until + timedelta(seconds=1)) == {"stall_alert_minutes": 10}
    assert stored(e)["stall_alert_minutes"] == 10
    assert orch.revert_expired_settings(until + timedelta(hours=1)) == {}           # once only


def test_without_revert_to_the_setting_returns_to_its_default(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    until = datetime.now(timezone.utc) + timedelta(minutes=30)
    cmd(e, "set_runtime_settings", {"settings": {"max_auto_retries": {"value": 5, "expires_utc": iso(until)}}},
        cid="c-def")
    settle(e, ["c-def"])
    orch.revert_expired_settings(until + timedelta(seconds=1))
    assert "max_auto_retries" not in stored(e)


def test_a_plain_setting_works_as_before_and_ends_a_pending_revert(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    until = datetime.now(timezone.utc) + timedelta(minutes=30)
    cmd(e, "set_runtime_settings", {"settings": {"stall_alert_minutes": {"value": 30, "expires_utc": iso(until),
                                                                         "revert_to": 10}}}, cid="c-a")
    settle(e, ["c-a"])
    cmd(e, "set_runtime_settings", {"settings": {"stall_alert_minutes": 20}}, cid="c-b")     # D26: plain path
    assert settle(e, ["c-b"])["c-b"]["state"] == "succeeded" and stored(e)["stall_alert_minutes"] == 20
    assert orch.revert_expired_settings(until + timedelta(seconds=1)) == {}
    assert stored(e)["stall_alert_minutes"] == 20


def test_a_past_expiry_is_refused(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    r, _ = cmd(e, "set_runtime_settings", {"settings": {"stall_alert_minutes": {"value": 30, "expires_utc": iso(past)}}})
    assert r.returncode != 0 and "future" in (r.stdout + r.stderr)
