"""Tests for the weekday/date checker (date_check.py)."""
from __future__ import annotations

from pathlib import Path

from date_check import check_files, find_mismatches


def test_correct_formats_return_empty():
    assert find_mismatches("Mon 14 Dec", year_hint=2026) == []
    assert find_mismatches("Monday 14 December 2026") == []
    assert find_mismatches("Mon, 14 Dec 2026") == []
    assert find_mismatches("Mon 14 Dec 2026 09:00") == []
    assert find_mismatches("Monday, 14 December", year_hint=2026) == []
    assert find_mismatches("monday 14 december 2026") == []


def test_wrong_formats_reported():
    r = find_mismatches("Tue 14 Dec", year_hint=2026)
    assert len(r) == 1
    assert r[0] == {"text": "Tue 14 Dec", "line": 1, "claimed": "Tue", "actual": "Mon",
                    "reason": "weekday mismatch"}

    r = find_mismatches("Tuesday 14 December 2026")
    assert len(r) == 1
    assert r[0]["claimed"] == "Tue" and r[0]["actual"] == "Mon"
    assert r[0]["reason"] == "weekday mismatch"

    r = find_mismatches("Sun, 14 Dec 2026")
    assert len(r) == 1 and r[0]["text"] == "Sun, 14 Dec 2026" and r[0]["actual"] == "Mon"

    r = find_mismatches("Wed 14 Dec 2026 09:00")
    assert len(r) == 1
    assert r[0]["text"] == "Wed 14 Dec 2026 09:00"
    assert r[0]["claimed"] == "Wed" and r[0]["actual"] == "Mon"

    r = find_mismatches("Sunday, 14 December", year_hint=2026)
    assert len(r) == 1 and r[0]["claimed"] == "Sun" and r[0]["actual"] == "Mon"


def test_year_hint_changes_actual_weekday():
    assert find_mismatches("Mon 14 Dec", year_hint=2026) == []
    r = find_mismatches("Mon 14 Dec", year_hint=2025)
    assert len(r) == 1
    assert r[0]["claimed"] == "Mon" and r[0]["actual"] == "Sun"
    assert r[0]["reason"] == "weekday mismatch"


def test_no_such_date():
    r = find_mismatches("Mon 31 Feb 2026")
    assert len(r) == 1
    assert r[0]["claimed"] == "Mon" and r[0]["actual"] is None
    assert r[0]["reason"] == "no such date"
    assert r[0]["text"] == "Mon 31 Feb 2026"

    r = find_mismatches("Tue 31 Feb", year_hint=2026)
    assert len(r) == 1 and r[0]["reason"] == "no such date"


def test_bare_weekday_ignored():
    assert find_mismatches("on Monday we met", year_hint=2026) == []
    assert find_mismatches("Monday, 14", year_hint=2026) == []
    assert find_mismatches("Monday we 14 Dec", year_hint=2026) == []


def test_line_number():
    text = "header\nok Mon 14 Dec 2026\nwrong Tue 14 Dec 2026\ntail\n"
    r = find_mismatches(text)
    assert len(r) == 1
    assert r[0]["line"] == 3
    assert r[0]["text"] == "Tue 14 Dec 2026"


def test_two_pairs_on_one_line():
    text = "Mon 14 Dec 2026 and Tue 14 Dec 2026"
    r = find_mismatches(text)
    assert len(r) == 1
    assert r[0]["line"] == 1 and r[0]["claimed"] == "Tue" and r[0]["actual"] == "Mon"

    text = "Tue 14 Dec 2026 and Wed 14 Dec 2026"
    r = find_mismatches(text)
    assert len(r) == 2
    assert [x["claimed"] for x in r] == ["Tue", "Wed"]
    assert [x["actual"] for x in r] == ["Mon", "Mon"]
    assert all(x["line"] == 1 for x in r)


def test_check_files(tmp_path: Path):
    good = tmp_path / "good.txt"
    good.write_text("Meet on Mon 14 Dec 2026.\nMonday, 14 December 2026 works.\n", encoding="utf-8")
    bad = tmp_path / "bad.txt"
    bad.write_text("First line\nDue Tue 14 Dec 2026\nAlso Wed 14 Dec 2026\n", encoding="utf-8")

    assert check_files([good]) == []
    r = check_files([good, bad])
    assert len(r) == 2
    assert all(x["file"] == str(bad) for x in r)
    assert [x["line"] for x in r] == [2, 3]
    assert [x["claimed"] for x in r] == ["Tue", "Wed"]
    assert all(x["actual"] == "Mon" and x["reason"] == "weekday mismatch" for x in r)
    assert r[0]["text"] == "Tue 14 Dec 2026"
