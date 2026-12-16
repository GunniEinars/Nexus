"""Tests for desknotify: toast XML escaping, fixed injection-safe argv, and one-time alert notifications."""
from __future__ import annotations

import os
import base64
import json

import desknotify


class RecordingRunner:
    def __init__(self, rc: int = 0):
        self.calls: list[tuple[list[str], dict]] = []
        self.rc = rc

    def __call__(self, argv, env):
        self.calls.append((argv, env))
        return self.rc

    def decoded_xmls(self) -> list[str]:
        return [base64.b64decode(env["NEXUS_TOAST_B64"]).decode("utf-8") for _, env in self.calls]


def test_toast_xml_escapes_title_and_body():
    xml = desknotify.toast_xml("a < b & c > d", "x & y < z")
    assert xml.startswith('<toast><visual><binding template="ToastGeneric">')
    assert xml.endswith("</binding></visual></toast>")
    assert "<text>a &lt; b &amp; c &gt; d</text>" in xml
    assert "<text>x &amp; y &lt; z</text>" in xml
    assert xml.count("<text>") == 2


def test_toast_xml_escapes_quotes():
    xml = desknotify.toast_xml('say "hi"', "it's fine")
    assert "&quot;hi&quot;" in xml
    assert "it&apos;s fine" in xml
    assert '"hi"' not in xml
    assert "it's" not in xml


def test_toast_xml_truncates_title_and_body():
    xml = desknotify.toast_xml("t" * 130, "b" * 410)
    assert "<text>" + "t" * 120 + "</text>" in xml
    assert "t" * 121 not in xml
    assert "<text>" + "b" * 400 + "</text>" in xml
    assert "b" * 401 not in xml


def test_toast_xml_truncates_before_escaping():
    xml = desknotify.toast_xml("&" * 121, "b")
    assert "<text>" + "&amp;" * 120 + "</text>" in xml
    assert "&amp;" * 121 not in xml


def test_powershell_argv_is_fixed_and_carries_xml_only_in_env():
    xml = desknotify.toast_xml("Title", "Body")
    argv, env = desknotify.powershell_argv(xml)
    assert argv[0].lower().endswith(r"\windowspowershell\v1.0\powershell.exe") and os.path.isabs(argv[0])
    assert argv[1:4] == ["-NoProfile", "-NonInteractive", "-Command"]
    assert len(argv) == 5
    assert set(env) == {"NEXUS_TOAST_B64"}
    assert base64.b64decode(env["NEXUS_TOAST_B64"]).decode("utf-8") == xml
    script = argv[-1]
    assert "Windows.UI.Notifications" in script
    assert "Windows.Data.Xml.Dom" in script
    assert "NEXUS_TOAST_B64" in script
    assert desknotify.APP_ID in script


def test_injection_title_never_reaches_argv_or_script():
    title = 'evil"; Remove-Item x; `$(Remove-Item x)` "'
    xml = desknotify.toast_xml(title, "body")
    argv, env = desknotify.powershell_argv(xml)
    joined = "\n".join(argv)
    assert "Remove-Item" not in joined
    assert "evil" not in joined
    assert title not in joined
    assert "evil" not in argv[-1]
    decoded = base64.b64decode(env["NEXUS_TOAST_B64"]).decode("utf-8")
    assert "Remove-Item x" in decoded
    assert "&quot;" in decoded


def test_notify_once_per_id_and_count(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    alerts = [{"id": "a1", "message": "needs owner", "count": 1, "severity": "action"}]
    assert desknotify.notify_new(state, alerts, runner, 100.0) == ["a1"]
    assert desknotify.notify_new(state, alerts, runner, 101.0) == []
    assert len(runner.calls) == 1
    assert "needs owner" in runner.decoded_xmls()[0]


def test_new_count_notifies_again(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    first = [{"id": "a1", "message": "m", "count": 1}]
    second = [{"id": "a1", "message": "m", "count": 2}]
    assert desknotify.notify_new(state, first, runner, 1.0) == ["a1"]
    assert desknotify.notify_new(state, second, runner, 2.0) == ["a1"]
    assert len(runner.calls) == 2


def test_info_severity_is_skipped(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    alerts = [{"id": "i1", "message": "fyi", "count": 1, "severity": "info"}]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == []
    assert runner.calls == []
    assert desknotify.notify_new(state, alerts, runner, 2.0) == []


def test_missing_severity_counts_as_action(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    alerts = [{"id": "a1", "message": "m", "count": 1}]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == ["a1"]
    assert len(runner.calls) == 1


def test_stopped_severity_notifies(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    alerts = [{"id": "s1", "message": "task stopped", "count": 1, "severity": "stopped"}]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == ["s1"]
    assert len(runner.calls) == 1


def test_three_per_call_cap_and_rest_next_call(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    alerts = [{"id": f"a{i}", "message": f"m{i}", "count": 1} for i in range(5)]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == ["a0", "a1", "a2"]
    assert len(runner.calls) == 3
    assert desknotify.notify_new(state, alerts, runner, 2.0) == ["a3", "a4"]
    assert len(runner.calls) == 5
    assert desknotify.notify_new(state, alerts, runner, 3.0) == []
    assert len(runner.calls) == 5


def test_corrupt_state_file_starts_fresh(tmp_path):
    state = tmp_path / "toast-state.json"
    state.write_text("{not valid json", encoding="utf-8")
    runner = RecordingRunner()
    alerts = [{"id": "a1", "message": "m", "count": 1}]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == ["a1"]
    data = json.loads(state.read_text(encoding="utf-8"))
    assert data["notified"] == [["a1", "#1"]]
    assert data["updated"] == 1.0


def test_wrong_shape_state_file_starts_fresh(tmp_path):
    state = tmp_path / "toast-state.json"
    state.write_text(json.dumps({"notified": "nonsense"}), encoding="utf-8")
    runner = RecordingRunner()
    alerts = [{"id": "a1", "message": "m", "count": 1}]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == ["a1"]


def test_missing_state_file_starts_fresh_and_parent_created(tmp_path):
    state = tmp_path / "sub" / "dir" / "toast-state.json"
    runner = RecordingRunner()
    alerts = [{"id": "a1", "message": "m", "count": 1}]
    assert desknotify.notify_new(state, alerts, runner, 5.0) == ["a1"]
    assert state.exists()
    assert json.loads(state.read_text(encoding="utf-8"))["notified"] == [["a1", "#1"]]


def test_failed_runner_is_not_remembered(tmp_path):
    state = tmp_path / "toast-state.json"
    failing = RecordingRunner(rc=1)
    alerts = [{"id": "a1", "message": "m", "count": 1}]
    assert desknotify.notify_new(state, alerts, failing, 1.0) == []
    assert len(failing.calls) == 1
    ok = RecordingRunner()
    assert desknotify.notify_new(state, alerts, ok, 2.0) == ["a1"]
    assert len(ok.calls) == 1


def test_state_write_leaves_no_temp_files(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    desknotify.notify_new(state, [{"id": "a1", "message": "m", "count": 1}], runner, 1.0)
    leftovers = [p.name for p in tmp_path.iterdir() if p.name != state.name]
    assert leftovers == []


def test_duplicate_pair_within_one_call_notifies_once(tmp_path):
    state = tmp_path / "toast-state.json"
    runner = RecordingRunner()
    alerts = [
        {"id": "a1", "message": "first", "count": 1},
        {"id": "a1", "message": "second", "count": 1},
    ]
    assert desknotify.notify_new(state, alerts, runner, 1.0) == ["a1"]
    assert len(runner.calls) == 1


def test_the_toast_title_is_the_alerts_first_line(tmp_path):
    """D179: the toast makes sense without opening the app: its title is the alert's headline."""
    seen = []

    def runner(argv, env):
        seen.append(base64.b64decode(env["NEXUS_TOAST_B64"]).decode("utf-8"))
        return 0
    alerts = [{"id": "claude-limit-p", "count": 1,
               "message": "p: Principal parked until Mon 09:00, weekly limit\nDetails follow here."}]
    assert desknotify.notify_new(tmp_path / "s.json", alerts, runner, 0.0) == ["claude-limit-p"]
    xml = seen[0]
    assert xml.index("Principal parked until Mon 09:00, weekly limit") < xml.index("Details follow here.")


def test_an_alert_cleared_and_raised_again_is_notified_again(tmp_path):
    """D181: the 14 Dec demo: the park alert was cleared, raised again with count 1, and stayed silent."""
    calls = []
    runner = lambda argv, env: calls.append(1) or 0  # noqa: E731
    first = [{"id": "claude-limit-p", "count": 1, "since": "2026-12-14T20:24:12Z", "message": "a\nb"}]
    again = [{"id": "claude-limit-p", "count": 1, "since": "2026-12-14T21:55:00Z", "message": "a\nb"}]
    assert desknotify.notify_new(tmp_path / "s.json", first, runner, 0.0) == ["claude-limit-p"]
    assert desknotify.notify_new(tmp_path / "s.json", first, runner, 1.0) == []          # same occurrence: once
    assert desknotify.notify_new(tmp_path / "s.json", again, runner, 2.0) == ["claude-limit-p"]
    assert len(calls) == 2


def test_the_end_of_an_autopilot_run_reaches_the_desktop_but_other_info_alerts_do_not(tmp_path):
    """D199: "Handback ready" (plan 7.2): the 16 Dec run ended with an info alert and no desktop notification."""
    import desknotify
    shown = []
    alerts = [{"id": "autopilot-androidcontrol", "count": 1, "since": "2026-12-16T07:12:28Z", "severity": "info",
               "message": "androidcontrol: Autopilot finished, the time limit was reached\nDetails."},
              {"id": "note-x", "count": 1, "since": "2026-12-16T07:00:00Z", "severity": "info", "message": "FYI"}]
    out = desknotify.notify_new(tmp_path / "n.json", alerts, lambda argv, env: shown.append(env) or 0, 0.0)
    assert out == ["autopilot-androidcontrol"] and len(shown) == 1
