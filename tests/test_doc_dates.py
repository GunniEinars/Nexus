"""Plan §11 "Date check": every "weekday + date" pair in docs/ matches the calendar (weekdays were wrong three times on
11 Dec). The pairs below were written before this check; they are corrected by dated addenda in the same documents
(addenda, never edits), so they are known history. Any other mismatch fails."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "command_center"))
import date_check  # noqa: E402

KNOWN = {("docs/plan/FINISH_PLAN.md", "Mon 15 Dec"), ("docs/plan/FINISH_PLAN.md", "Fri 19 Dec"),
         ("docs/status/NIGHT_2026-12-10.md", "Fri 12 Dec"), ("docs/status/NIGHT_2026-12-10.md", "Wed 17 Dec")}


def test_no_new_weekday_mistakes_in_the_docs():
    files = [p for p in (ROOT / "docs").rglob("*.md") if "archive" not in p.relative_to(ROOT).parts]
    found = date_check.check_files(files, 2026)
    new = [f"{Path(x['file']).relative_to(ROOT).as_posix()}:{x['line']} {x['text']} (is a {x['actual']})"
           for x in found if (Path(x["file"]).relative_to(ROOT).as_posix(), x["text"]) not in KNOWN]
    assert not new, "weekday does not match the date: " + "; ".join(new)


def test_the_check_catches_a_wrong_weekday():
    """D26: the check is live, not vacuous."""
    assert date_check.find_mismatches("Handback on Mon 15 Dec 2026.", 2026)
    assert not date_check.find_mismatches("Handback on Tue 15 Dec 2026.", 2026)
