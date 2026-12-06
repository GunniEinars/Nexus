"""Edge-case tests for agy_adapter._usage_remaining and agy_adapter.entitlement_check."""
from __future__ import annotations

import agy_adapter


def test_several_pools_lowest_remaining_percentage_decides():
    text = (
        "Gemini Models\tWeekly Limit Remaining\t80%\t2026-12-13T17:37:53Z\n"
        "Claude Models\t5-hour Limit Remaining\t12.5%\t2026-12-06T22:00:00Z\n"
        "Other Pool\tDaily Limit Remaining\t100%\t2026-12-07T00:00:00Z\n"
    )
    assert agy_adapter._usage_remaining(text) == 12.5
    assert agy_adapter.entitlement_check(lambda argv: (0, text)) is None

    exhausted_text = (
        "Gemini Models\tWeekly Limit Remaining\t100%\t2026-12-13T17:37:53Z\n"
        "Claude Models\t5-hour Limit Remaining\t0%\t2026-12-06T22:00:00Z\n"
    )
    assert agy_adapter._usage_remaining(exhausted_text) == 0.0
    assert agy_adapter.entitlement_check(lambda argv: (0, exhausted_text)) == "entitlement_exhausted"


def test_decimal_percentage_is_parsed():
    text = "Gemini Models\tWeekly Limit Remaining\t37.5%\t2026-12-13T17:37:53Z\n"
    assert agy_adapter._usage_remaining(text) == 37.5
    assert agy_adapter.entitlement_check(lambda argv: (0, text)) is None


def test_trailing_spaces_and_blank_lines_are_tolerated():
    text = (
        "\n"
        "   \n"
        "Gemini Models\tWeekly Limit Remaining\t75%\t2026-12-13T17:37:53Z   \n"
        "\n"
        "Claude Models\t5-hour Limit Remaining\t50%\t2026-12-06T22:00:00Z  \t \n"
        "\n"
    )
    assert agy_adapter._usage_remaining(text) == 50.0
    assert agy_adapter.entitlement_check(lambda argv: (0, text)) is None


def test_missing_percentage_column_makes_output_unverified():
    valid_row = "Gemini Models\tWeekly Limit Remaining\t100%\t2026-12-13T17:37:53Z\n"
    missing_pct = "Claude Models\t5-hour Limit Remaining\t2026-12-06T22:00:00Z\n"
    empty_pct = "Claude Models\t5-hour Limit Remaining\t\t2026-12-06T22:00:00Z\n"

    for bad in (missing_pct, empty_pct, valid_row + missing_pct):
        assert agy_adapter._usage_remaining(bad) is None
        assert agy_adapter.entitlement_check(lambda argv, out=bad: (0, out)) == "entitlement_unverified"


def test_extra_fifth_column_makes_output_unverified():
    valid_row = "Gemini Models\tWeekly Limit Remaining\t100%\t2026-12-13T17:37:53Z\n"
    fifth_col = "Claude Models\t5-hour Limit Remaining\t50%\t2026-12-06T22:00:00Z\textra\n"

    for bad in (fifth_col, valid_row + fifth_col):
        assert agy_adapter._usage_remaining(bad) is None
        assert agy_adapter.entitlement_check(lambda argv, out=bad: (0, out)) == "entitlement_unverified"


def test_nonzero_exit_mentioning_not_logged_in_yields_not_logged_in():
    assert agy_adapter.entitlement_check(lambda argv: (1, "Error: user is not logged in")) == "not_logged_in"
    assert agy_adapter.entitlement_check(lambda argv: (2, "Not Logged In: please authenticate")) == "not_logged_in"
