"""Desktop toast notifications for owner alerts.

Why this exists: alerts such as a stopped task or a decision the owner must act on should reach the
owner on Windows instead of sitting silently in the app. This module builds the toast XML, prepares a
fixed PowerShell launcher that reads the XML only from an environment variable (so alert text never
appears in a command line), and remembers which alert counts were already shown so each condition
notifies once and a later recurrence notifies again.
"""
from __future__ import annotations

import base64
import json
import os
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

MAX_PER_CALL = 3
TITLE_LIMIT = 120
BODY_LIMIT = 400
APP_ID = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe"
NOTIFY_TITLE = "AI Development Command Center"

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$bytes = [System.Convert]::FromBase64String($env:NEXUS_TOAST_B64)
$text = [System.Text.Encoding]::UTF8.GetString($bytes)
$doc = New-Object Windows.Data.Xml.Dom.XmlDocument
$doc.LoadXml($text)
$toast = New-Object Windows.UI.Notifications.ToastNotification -ArgumentList $doc
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe')
$notifier.Show($toast)
""".strip()


def _escape(value: str) -> str:
    return escape(value, {'"': "&quot;", "'": "&apos;"})


def toast_xml(title: str, body: str) -> str:
    """Build the ToastGeneric XML with the title and body escaped and length-limited."""
    safe_title = _escape(str(title)[:TITLE_LIMIT])
    safe_body = _escape(str(body)[:BODY_LIMIT])
    return (
        '<toast><visual><binding template="ToastGeneric">'
        f"<text>{safe_title}</text><text>{safe_body}</text>"
        "</binding></visual></toast>"
    )


def powershell_exe() -> str:
    """Windows PowerShell 5.1 by absolute path: a bare `powershell.exe` is not on every process's PATH (found 14 Dec:
    the first real toast failed with WinError 2 from a process without System32 on its PATH)."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    return os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def powershell_argv(xml: str) -> tuple[list[str], dict]:
    """Return the fixed PowerShell 5.1 argv and the environment addition carrying the toast XML."""
    argv = [powershell_exe(), "-NoProfile", "-NonInteractive", "-Command", _SCRIPT]
    encoded = base64.b64encode(xml.encode("utf-8")).decode("ascii")
    return argv, {"NEXUS_TOAST_B64": encoded}


def _load_notified(state_file: Path) -> set[tuple[str, str]]:
    try:
        raw = json.loads(Path(state_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(raw, dict):
        return set()
    entries = raw.get("notified")
    if not isinstance(entries, list):
        return set()
    out: set[tuple[str, str]] = set()
    for entry in entries:  # older records keyed (id, count) are ignored: at worst one extra notification
        if isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str) and isinstance(entry[1], str):
            out.add((entry[0], entry[1]))
    return out


def _atomic_write(state_file: Path, data: object) -> None:
    path = Path(state_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def notify_new(state_file: Path, alerts: list[dict], runner, now_epoch: float) -> list[str]:
    """Show a toast for each alert (id, count) not yet notified; return the notified alert ids.

    Only severity "action" or "stopped" is shown (a missing severity counts as "action"). At most
    three toasts are attempted per call; the rest wait for a later call. A failed runner call is not
    remembered, so it can be retried.
    """
    state_path = Path(state_file)
    notified = _load_notified(state_path)
    shown: list[str] = []
    attempted = 0
    seen_this_call: set[tuple[str, str]] = set()

    for alert in alerts:
        if attempted >= MAX_PER_CALL:
            break
        if not isinstance(alert, dict):
            continue
        alert_id = alert.get("id")
        if alert_id is None:
            continue
        alert_id = str(alert_id)
        severity = alert.get("severity")
        if severity is None:
            severity = "action"
        # D199: an Autopilot run's end is the "Handback ready" notification (plan section 7.2), although it is
        # information only; other information alerts stay in the app (16 Dec: the run ended without a toast).
        if severity not in ("action", "stopped") and not alert_id.startswith("autopilot-"):
            continue
        try:
            count = int(alert.get("count"))
        except (TypeError, ValueError):
            continue
        # D181: an occurrence is the alert's start time plus its count, so an alert that was cleared and raised
        # again (a new "since", the count back at 1) is notified again (14 Dec demo: the re-raised park stayed silent).
        pair = (alert_id, f"{alert.get('since') or ''}#{count}")
        if pair in notified or pair in seen_this_call:
            continue
        seen_this_call.add(pair)
        message = "" if alert.get("message") is None else str(alert.get("message"))
        # D179: the alert's first line is the toast title (readable without opening the app); the rest is the body.
        head, _, rest = message.partition("\n")
        xml = toast_xml(head.strip() or NOTIFY_TITLE, rest.strip() if head.strip() else message)
        argv, env = powershell_argv(xml)
        attempted += 1
        try:
            result = runner(argv, env)
        except Exception:
            result = 1
        if result == 0:
            notified.add(pair)
            shown.append(alert_id)

    _atomic_write(state_path, {
        "notified": [[alert_id, count] for alert_id, count in sorted(notified)],
        "updated": now_epoch,
    })
    return shown
