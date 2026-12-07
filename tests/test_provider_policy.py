"""D113 (BILLMODES): the universal provider usage policy. Free-only, paid without a NEXUS cap and paid with budgets
behave differently; a request that can never fit fails at once; legacy routes (DeepSeek) are unchanged."""
from datetime import datetime

import provider_policy as pp

MODEL = "vendor/model-a"
NOW_LOCAL = datetime(2026, 12, 7, 12, 0)
NOW = NOW_LOCAL.timestamp()


def entry(mode, mechanism, **kw):
    e = {"mode": mode, "mechanism": mechanism,
         "models": {MODEL: {"limits": {"context": 131072, "max_output": 65536, "rpm": 30, "rpd": 1000, "tpm": 8000,
                                       "tpd": 200000, "reserve_pct": 10, "source": "test", "as_of": "2026-12-07"},
                            "pricing": {"input_per_mtok": 0.15, "output_per_mtok": 0.6, "source": "test"}}}}
    e.update(kw)
    return e


def test_legacy_routes_without_an_entry_are_unchanged():
    assert pp.admit(None, "deepseek/deepseek-flash", 150000, 8000, pp.Usage(), now=NOW) == \
        ("ok", "no policy entry: unchanged legacy route", 0.0)


def test_free_only_refuses_what_can_never_fit_instead_of_retrying():
    v, why, _ = pp.admit(entry("free_only", "free_tier"), MODEL, 22000, 1000, pp.Usage(), now=NOW, now_local=NOW_LOCAL)
    assert v == "never_fits" and "tokens-per-minute" in why                  # a Kilo-sized request on 8K TPM
    assert pp.admit(entry("free_only", "free_tier"), MODEL, 3000, 1000, pp.Usage(), now=NOW,
                    now_local=NOW_LOCAL)[0] == "ok"                          # a small bounded request fits


def test_free_only_waits_on_a_minute_limit_and_stops_at_the_daily_reserve_without_paid_fallback():
    e = entry("free_only", "free_tier")
    u = pp.Usage(events=[(NOW - 10, 3000), (NOW - 20, 3000)])
    v, why, after = pp.admit(e, MODEL, 1500, 500, u, now=NOW, now_local=NOW_LOCAL)
    assert v == "wait" and why == "tpm limit" and after == 60.0
    u = pp.Usage(events=[(NOW - 70 - 60 * i, 100) for i in range(901)])     # 901 requests today, none this minute
    v, why, _ = pp.admit(e, MODEL, 100, 100, u, now=NOW, now_local=NOW_LOCAL)
    assert v == "disabled" and "no paid fallback" in why


def test_paid_uncapped_has_no_free_reserve_and_no_monetary_cap_but_respects_technical_limits():
    e = entry("paid_uncapped", "pay_as_you_go")
    u = pp.Usage(spend=[(NOW - 60, 10_000.0, "T")])                       # any amount already spent
    assert pp.admit(e, MODEL, 3000, 1000, u, now=NOW, now_local=NOW_LOCAL)[0] == "ok"
    assert pp.admit(e, MODEL, 200000, 1000, u, now=NOW, now_local=NOW_LOCAL)[0] == "never_fits"   # context window


def test_paid_capped_counts_in_flight_estimates_and_refuses_without_pricing():
    e = entry("paid_capped", "prepaid", budgets={"daily": 0.01})
    u = pp.Usage(spend=[(NOW - 60, 0.0095, "T")])
    v, why, _ = pp.admit(e, MODEL, 3000, 1000, u, task="T", now=NOW, now_local=NOW_LOCAL)
    assert v == "budget" and "daily" in why and "estimate" in why
    u2 = pp.Usage(in_flight={"r1": (4000, 0.0099, "T")})
    assert pp.admit(e, MODEL, 1000, 100, u2, task="T", now=NOW, now_local=NOW_LOCAL)[0] == "budget"
    e2 = entry("paid_capped", "prepaid", budgets={"daily": 5})
    del e2["models"][MODEL]["pricing"]
    assert pp.admit(e2, MODEL, 100, 100, pp.Usage(), now=NOW, now_local=NOW_LOCAL)[0] == "budget"
    assert pp.admit(entry("paid_capped", "prepaid", budgets={"daily": 5}), MODEL, 3000, 1000, pp.Usage(),
                    now=NOW, now_local=NOW_LOCAL)[0] == "ok"


def test_disabled_and_unapproved_models_and_dated_temporary_override():
    assert pp.admit(entry("disabled", "free_tier"), MODEL, 10, 10, pp.Usage(), now=NOW)[0] == "disabled"
    assert pp.admit(entry("free_only", "free_tier"), "other/model", 10, 10, pp.Usage(), now=NOW)[0] == "disabled"
    e = entry("disabled", "prepaid", temporary={"date": "2026-12-07", "mode": "paid_uncapped"})
    assert pp.effective_mode(e, NOW_LOCAL) == "paid_uncapped"
    assert pp.effective_mode(e, datetime(2026, 12, 8, 0, 1)) == "disabled"      # never carries into the next day


def test_validation_refuses_unsafe_combinations():
    assert pp.validate(entry("paid_uncapped", "free_tier"))                    # cannot pay on a free tier
    assert pp.validate(entry("free_only", "pay_as_you_go"))                    # would bill unless confirmed
    assert not pp.validate(entry("free_only", "pay_as_you_go", free_allowance_confirmed=True))
    assert pp.validate(entry("paid_uncapped", "prepaid", budgets={"daily": 5}))  # budgets only when capped
    assert pp.validate(entry("paid_capped", "prepaid", budgets={"weekly": 5}))
    assert not pp.validate(entry("paid_capped", "prepaid", budgets={"daily": 5, "monthly": 50}))


def test_limits_are_refreshed_from_response_headers_with_their_source():
    e = entry("free_only", "free_tier")
    learned = pp.observe_headers(e, MODEL, {"X-RateLimit-Limit-Tokens": "6000", "x-ratelimit-limit-requests": "14400"})
    assert learned == {"tpm": 6000, "rpd": 14400}
    assert e["models"][MODEL]["limits"]["source"] == "response headers"
