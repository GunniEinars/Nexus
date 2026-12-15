"""D194: OpenRouter and Google AI Studio have key slots in the app; a stored key reaches only its own route's worker,
and both routes stay refused until the owner adds the provider to allowed_worker_providers (D14: a billed route is the
owner's decision)."""
import pytest

SECRET = "AIza-synthetic-000000000000000000000"


def test_both_slots_are_offered_in_the_app(tmp_path):
    import credstore
    names = {s["name"]: s for s in credstore.services(tmp_path)}
    assert {"openrouter", "google"} <= set(names)
    assert names["google"]["env"] == "GOOGLE_GENERATIVE_AI_API_KEY" and not names["google"]["present"]
    assert "off until you enable" in names["google"]["used_by"]


@pytest.mark.needs_medium
def test_a_google_key_reaches_only_a_google_worker(tmp_path, monkeypatch):
    import credstore
    import orch
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    credstore.set_secret(tmp_path, "google", SECRET)
    env = {}
    assert orch.route_credentials(env, "google/gemini-2.5-flash") == ["GOOGLE_GENERATIVE_AI_API_KEY", "GEMINI_API_KEY"]
    assert env == {"GOOGLE_GENERATIVE_AI_API_KEY": SECRET, "GEMINI_API_KEY": SECRET}
    other = {}
    assert orch.route_credentials(other, "deepseek/deepseek-flash") == [] and other == {}


def test_the_routes_stay_refused_until_the_owner_enables_them(make_env):
    import orch
    make_env()
    cfg = {"allowed_worker_providers": ["deepseek"]}
    for model in ("google/gemini-2.5-flash", "openrouter/anthropic/claude-x"):
        assert orch.worker_route_refusal(model, cfg) is not None
    assert orch.worker_route_refusal("deepseek/deepseek-flash", cfg) is None                # D26
    assert orch.worker_route_refusal("google/gemini-2.5-flash", {"allowed_worker_providers": ["google"]}) is None
