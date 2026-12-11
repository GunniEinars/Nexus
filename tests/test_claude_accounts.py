"""G5/CP17 (N19): the Claude account folder reader.

Every test uses temporary folders and synthetic stream-json lines. No test reads a real config folder, sign-in,
transcript or log. The sign-in test proves that ``.credentials.json`` is never opened or read.
"""
import builtins
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import claude_accounts as ca


def iso(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def rate(windows: dict, when: str | None = None) -> dict:
    event = {"type": "rate_limit_event",
             "rate_limit_info": {"status": "allowed_warning", "unifiedWindows": windows}}
    if when is not None:
        event["written_at"] = when
    return event


def write_log(path: Path, events: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- accounts


def test_accounts_lists_each_folder_with_sign_in_and_active(tmp_path):
    claude = tmp_path / "claude"
    alpha = claude / "alpha"
    beta = claude / "beta"
    alpha.mkdir(parents=True)
    beta.mkdir()
    (alpha / ".credentials.json").write_text("synthetic sign-in", encoding="utf-8")
    (claude / "notes.txt").write_text("not a folder", encoding="utf-8")

    rows = ca.accounts(tmp_path, str(beta))

    assert [row["name"] for row in rows] == ["alpha", "beta"]
    assert rows[0] == {"name": "alpha", "signed_in": True, "active": False,
                       "five_hour": None, "seven_day": None, "observed_utc": None}
    assert rows[1]["signed_in"] is False
    assert rows[1]["active"] is True


def test_accounts_without_a_claude_folder_is_empty(tmp_path):
    assert ca.accounts(tmp_path, None) == []


def test_active_matching_is_case_insensitive_and_normalised(tmp_path):
    folder = tmp_path / "claude" / "Work"
    folder.mkdir(parents=True)

    assert ca.accounts(tmp_path, None)[0]["active"] is False
    assert ca.accounts(tmp_path, str(folder))[0]["active"] is True
    assert ca.accounts(tmp_path, str(folder).upper())[0]["active"] is True
    assert ca.accounts(tmp_path, str(folder).replace("\\", "/").upper() + "/")[0]["active"] is True


def test_signed_in_never_reads_the_credentials_file(tmp_path, monkeypatch):
    folder = tmp_path / "claude" / "alpha"
    folder.mkdir(parents=True)
    credential = folder / ".credentials.json"
    credential.write_text("TOP-SECRET", encoding="utf-8")

    def refuse(name: str | None) -> None:
        if name == ".credentials.json":
            raise AssertionError("the credentials file must never be opened or read")

    real_open = Path.open
    real_read_text = Path.read_text
    real_read_bytes = Path.read_bytes
    real_builtin_open = builtins.open

    def guarded_open(self, *args, **kwargs):
        refuse(Path(self).name)
        return real_open(self, *args, **kwargs)

    def guarded_read_text(self, *args, **kwargs):
        refuse(Path(self).name)
        return real_read_text(self, *args, **kwargs)

    def guarded_read_bytes(self, *args, **kwargs):
        refuse(Path(self).name)
        return real_read_bytes(self, *args, **kwargs)

    def guarded_builtin_open(file, *args, **kwargs):
        try:
            name = Path(os.fspath(file)).name
        except TypeError:
            name = None
        refuse(name)
        return real_builtin_open(file, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)
    monkeypatch.setattr(builtins, "open", guarded_builtin_open)

    assert ca.accounts(tmp_path, None)[0]["signed_in"] is True


def test_a_directory_named_credentials_is_not_a_sign_in(tmp_path):
    folder = tmp_path / "claude" / "alpha"
    (folder / ".credentials.json").mkdir(parents=True)
    assert ca.accounts(tmp_path, None)[0]["signed_in"] is False


# ------------------------------------------------------------ latest_windows


def test_latest_windows_takes_the_last_event_and_parses_windows():
    first = rate({"five_hour": {"utilization": 0.01, "status": "allowed"}})
    last = rate({"five_hour": {"utilization": 0.06, "status": "allowed"},
                 "seven_day": {"utilization": 0.91, "resetsAt": 1797238800, "status": "allowed_warning"}},
                when="2026-12-09T10:00:00Z")
    lines = [json.dumps(first), "not json", json.dumps({"type": "result"}), json.dumps(last), ""]

    assert ca.latest_windows(lines) == {
        "five_hour": {"utilization": 0.06, "resets_utc": None, "status": "allowed"},
        "seven_day": {"utilization": 0.91, "resets_utc": iso(1797238800), "status": "allowed_warning"},
        "observed_utc": "2026-12-09T10:00:00Z",
    }


def test_last_event_wins_even_without_unified_windows():
    valid = rate({"five_hour": {"utilization": 0.5, "status": "allowed"}})
    bare = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}}

    assert ca.latest_windows([json.dumps(valid), json.dumps(bare)]) == \
        {"five_hour": None, "seven_day": None, "observed_utc": None}


def test_malformed_and_unrelated_lines_yield_none():
    lines = ["", "not json", "[]", "null", json.dumps({"type": "assistant"}),
             json.dumps({"type": "rate_limit_event"}),
             json.dumps({"type": "rate_limit_event", "rate_limit_info": "nope"})]

    assert ca.latest_windows(lines) is None
    assert ca.latest_windows([]) is None
    assert ca.latest_windows(iter(())) is None
    assert ca.latest_windows(5) is None


def test_odd_window_values_are_not_invented():
    unusable = {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
        "five_hour": {"utilization": True, "status": "allowed"},
        "seven_day": {"utilization": "0.5", "status": "allowed"},
    }}}
    assert ca.latest_windows([json.dumps(unusable)]) == \
        {"five_hour": None, "seven_day": None, "observed_utc": None}

    partial = {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
        "five_hour": {"utilization": 0.2, "resetsAt": "not a time", "status": 7},
        "seven_day": {"utilization": 0.3, "resetsAt": 1797238800000},
    }}}
    result = ca.latest_windows([json.dumps(partial)])
    assert result["five_hour"] == {"utilization": 0.2, "resets_utc": None, "status": ""}
    assert result["seven_day"]["resets_utc"] == iso(1797238800)


def test_observed_time_falls_back_from_written_at_to_timestamp():
    event = rate({"five_hour": {"utilization": 0.2, "status": "allowed"}})
    event["written_at"] = "not a time"
    event["timestamp"] = "2026-12-09T11:00:00Z"

    assert ca.latest_windows([json.dumps(event)])["observed_utc"] == "2026-12-09T11:00:00Z"


# --------------------------------------------------------------- usage_for


def test_usage_for_uses_the_newest_matching_log(tmp_path):
    account = tmp_path / "claude" / "work"
    account.mkdir(parents=True)
    logs = tmp_path / "logs"
    older = write_log(logs / "older.jsonl",
                      [rate({"five_hour": {"utilization": 0.1, "status": "allowed"}})])
    newer = write_log(logs / "newer.jsonl",
                      [rate({"five_hour": {"utilization": 0.9, "status": "allowed_warning"},
                             "seven_day": {"utilization": 0.4, "status": "allowed"}})])
    other = write_log(logs / "other.jsonl",
                      [rate({"five_hour": {"utilization": 0.99, "status": "allowed"}})])
    os.utime(older, (1_000, 1_000))
    os.utime(newer, (2_000, 2_000))
    os.utime(other, (3_000, 3_000))

    result = ca.usage_for(str(account), [
        (older, str(account)),
        (newer, str(account).upper()),
        (other, str(tmp_path / "claude" / "elsewhere")),
    ])

    assert result["five_hour"]["utilization"] == 0.9
    assert result["seven_day"]["utilization"] == 0.4


def test_usage_for_without_a_matching_log_is_none(tmp_path):
    account = tmp_path / "claude" / "work"
    account.mkdir(parents=True)
    log = write_log(tmp_path / "logs" / "a.jsonl",
                    [rate({"five_hour": {"utilization": 0.2, "status": "allowed"}})])

    assert ca.usage_for(str(account), []) is None
    assert ca.usage_for(str(account), [(log, None)]) is None
    assert ca.usage_for(str(account), [(log, str(tmp_path / "claude" / "other"))]) is None
    assert ca.usage_for(str(account), [("only-one",), None]) is None


def test_usage_for_reads_only_the_newest_matching_file(tmp_path):
    account = tmp_path / "claude" / "work"
    account.mkdir(parents=True)
    logs = tmp_path / "logs"
    with_usage = write_log(logs / "a.jsonl",
                           [rate({"five_hour": {"utilization": 0.2, "status": "allowed"}})])
    without = write_log(logs / "b.jsonl", [{"type": "result", "subtype": "success"}])
    os.utime(with_usage, (1_000, 1_000))
    os.utime(without, (2_000, 2_000))

    assert ca.usage_for(str(account), [(with_usage, str(account)), (without, str(account))]) is None


def test_usage_for_missing_or_unreadable_files_are_none(tmp_path):
    account = tmp_path / "claude" / "work"
    account.mkdir(parents=True)
    missing = tmp_path / "logs" / "missing.jsonl"
    a_directory = tmp_path / "logs" / "directory.jsonl"
    a_directory.mkdir(parents=True)

    assert ca.usage_for(str(account), [(missing, str(account))]) is None
    assert ca.usage_for(str(account), [(a_directory, str(account))]) is None


def test_usage_for_malformed_log_content_is_none(tmp_path):
    account = tmp_path / "claude" / "work"
    account.mkdir(parents=True)
    log = tmp_path / "logs" / "bad.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text("this is not json\n{broken\n", encoding="utf-8")

    assert ca.usage_for(str(account), [(log, str(account))]) is None
