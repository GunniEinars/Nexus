"""N21/G7: the DeepSeek balance client. Covers the normal path and every refusal/edge case: no key, 401, other
status, timeout, an unreachable server, a bad answer and a key that must never reach the result."""
import json
from datetime import datetime, timezone

import pytest

import deepseek_balance as balance

KEY = "sk-n21-fake-key-DO-NOT-LEAK-9f8e7d6c5b4a"
NOW = "2026-12-11T03:00:00Z"


def recorder(status=200, body="", error=None):
    calls = []

    def http_get(url, headers, timeout_s):
        calls.append({"url": url, "headers": dict(headers), "timeout_s": timeout_s})
        if error is not None:
            raise error
        return status, body

    return http_get, calls


def answer(**over):
    data = {"is_available": True, "balance_infos": [
        {"currency": "CNY", "total_balance": "110.00", "granted_balance": "10.00",
         "topped_up_balance": "100.00"},
        {"currency": "USD", "total_balance": "2.50", "granted_balance": "0.00",
         "topped_up_balance": "2.50"},
    ]}
    data.update(over)
    return json.dumps(data)


def assert_no_key(result):
    for text in (repr(result), str(result), json.dumps(result)):
        assert KEY not in text


def test_success_reports_availability_balances_clock_and_the_exact_request():
    http_get, calls = recorder(body=answer())
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)

    assert result == {
        "available": True,
        "balances": [{"currency": "CNY", "total": "110.00"}, {"currency": "USD", "total": "2.50"}],
        "checked_utc": NOW,
        "error": None,
    }
    assert calls == [{"url": "https://api.deepseek.com/user/balance",
                      "headers": {"Authorization": f"Bearer {KEY}", "Accept": "application/json"},
                      "timeout_s": 10}]
    assert_no_key(result)


def test_an_unavailable_balance_is_reported_as_false_with_no_error():
    http_get, _ = recorder(body=answer(is_available=False, balance_infos=[]))
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result == {"available": False, "balances": [], "checked_utc": NOW, "error": None}


@pytest.mark.parametrize("missing", [None, "", "   "])
def test_no_key_returns_a_plain_error_and_makes_no_request(missing):
    http_get, calls = recorder(body=answer())
    result = balance.fetch(lambda: missing, http_get, lambda: NOW)
    assert result == {"available": None, "balances": [], "checked_utc": None,
                      "error": "No DeepSeek key is set up"}
    assert calls == []


def test_a_refused_key_is_named_in_plain_words():
    http_get, _ = recorder(status=401, body='{"error": "unauthorized"}')
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result == {"available": None, "balances": [], "checked_utc": NOW,
                      "error": "DeepSeek refused the key"}
    assert_no_key(result)


def test_another_status_gives_a_short_reason_without_the_body():
    http_get, _ = recorder(status=500, body=f"server exploded with {KEY}")
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result == {"available": None, "balances": [], "checked_utc": NOW,
                      "error": "DeepSeek balance check failed (HTTP 500)"}
    assert_no_key(result)


def test_bad_json_is_a_short_reason():
    http_get, _ = recorder(body="not json at all")
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result["error"] == "DeepSeek sent a balance answer NEXUS could not read"
    assert result["available"] is None and result["balances"] == []
    assert_no_key(result)


def test_a_timeout_is_a_short_reason_and_never_the_exception_text():
    http_get, _ = recorder(error=TimeoutError(f"timed out for {KEY}"))
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result == {"available": None, "balances": [], "checked_utc": NOW,
                      "error": "DeepSeek did not answer within 10 seconds"}
    assert_no_key(result)


def test_an_exception_whose_message_contains_the_key_never_reaches_the_result():
    http_get, _ = recorder(error=RuntimeError(f"connection failed while using bearer {KEY}"))
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result == {"available": None, "balances": [], "checked_utc": NOW,
                      "error": "The DeepSeek balance check could not reach DeepSeek"}
    assert_no_key(result)


def test_a_key_getter_that_fails_with_the_key_in_its_message_is_contained():
    def get_key():
        raise RuntimeError(f"credential store failed for {KEY}")

    http_get, calls = recorder(body=answer())
    result = balance.fetch(get_key, http_get, lambda: NOW)
    assert result == {"available": None, "balances": [], "checked_utc": None,
                      "error": "The DeepSeek key could not be read"}
    assert calls == []
    assert_no_key(result)


@pytest.mark.parametrize("body", ["[]", '"hello"', "42", "null", "{}", '{"something": 1}'])
def test_a_json_answer_of_the_wrong_shape_is_unreadable(body):
    http_get, _ = recorder(body=body)
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result["error"] == "DeepSeek sent a balance answer NEXUS could not read"
    assert result["available"] is None and result["balances"] == []


def test_malformed_entries_are_skipped_and_a_numeric_total_becomes_a_string():
    body = json.dumps({"is_available": True, "balance_infos": [
        "junk",
        {"currency": "USD"},
        {"currency": "USD", "total_balance": {"nested": True}},
        {"currency": "CNY", "total_balance": 110},
    ]})
    http_get, _ = recorder(body=body)
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result["available"] is True
    assert result["balances"] == [{"currency": "CNY", "total": "110"}]
    assert result["error"] is None


def test_a_missing_availability_flag_keeps_the_balances_and_reports_unknown():
    http_get, _ = recorder(body=json.dumps({"balance_infos": [
        {"currency": "USD", "total_balance": "2.50"}]}))
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result == {"available": None,
                      "balances": [{"currency": "USD", "total": "2.50"}],
                      "checked_utc": NOW, "error": None}


def test_a_byte_body_is_decoded():
    http_get, _ = recorder(body=answer().encode("utf-8"))
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result["available"] is True and len(result["balances"]) == 2 and result["error"] is None


def test_a_datetime_clock_is_normalised_to_utc_z():
    http_get, _ = recorder(body=answer())
    result = balance.fetch(lambda: KEY, http_get,
                           lambda: datetime(2026, 12, 11, 5, 0, 0, tzinfo=timezone.utc))
    assert result["checked_utc"] == "2026-12-11T05:00:00Z"


def test_an_answer_that_echoes_the_key_cannot_leak_it():
    body = json.dumps({"is_available": True, "balance_infos": [
        {"currency": "USD", "total_balance": KEY}]})
    http_get, _ = recorder(body=body)
    result = balance.fetch(lambda: KEY, http_get, lambda: NOW)
    assert result["balances"] == [{"currency": "USD", "total": "[redacted]"}]
    assert_no_key(result)
