"""Weekday/date consistency checker (plan section 11, "Date check").

Standard library only. ``find_mismatches`` scans English text for "weekday + date" pairs and reports every pair
whose weekday does not match the calendar for the stated year (or ``year_hint`` / the current UTC year). A pair
whose date does not exist (for example 31 Feb) is reported with reason "no such date" and ``actual`` None.
Weekday names without an adjacent date are ignored.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from pathlib import Path

_CANON = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

_WEEKDAYS = {
    "mon": 0, "monday": 0,
    "tue": 1, "tuesday": 1,
    "wed": 2, "wednesday": 2,
    "thu": 3, "thursday": 3,
    "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5,
    "sun": 6, "sunday": 6,
}

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_WEEKDAY_ALT = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))

_PAIR_RE = re.compile(
    r"(?<![A-Za-z])(?P<weekday>" + _WEEKDAY_ALT + r")"
    r",?\s+"
    r"(?P<day>\d{1,2})\s+"
    r"(?P<month>" + _MONTH_ALT + r")"
    r"(?:\s+(?P<year>\d{4}))?"
    r"(?:\s+(?P<time>\d{1,2}:\d{2}))?"
    r"(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def find_mismatches(text: str, year_hint: int | None = None) -> list[dict]:
    """Return every weekday/date pair in ``text`` whose weekday disagrees with the calendar."""
    default_year = year_hint if year_hint is not None else datetime.now(timezone.utc).year
    results: list[dict] = []
    for match in _PAIR_RE.finditer(text):
        claimed = _CANON[_WEEKDAYS[match.group("weekday").lower()]]
        year = int(match.group("year")) if match.group("year") else int(default_year)
        day = int(match.group("day"))
        month = _MONTHS[match.group("month").lower()]
        line = text.count("\n", 0, match.start()) + 1
        try:
            actual = _CANON[date(year, month, day).weekday()]
            reason = "weekday mismatch"
        except ValueError:
            actual = None
            reason = "no such date"
        if reason == "no such date" or actual != claimed:
            results.append({
                "text": match.group(0),
                "line": line,
                "claimed": claimed,
                "actual": actual,
                "reason": reason,
            })
    return results


def check_files(paths: list[Path], year_hint: int | None = None) -> list[dict]:
    """Run ``find_mismatches`` over each file in ``paths``, adding ``file`` to every result."""
    results: list[dict] = []
    for path in paths:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for item in find_mismatches(text, year_hint=year_hint):
            entry = {"file": str(path)}
            entry.update(item)
            results.append(entry)
    return results
