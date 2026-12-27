"""Acceptance tests: the model catalogue, its prices and the logging of unknown model names (ADR 0011 #1, #2, #8)."""

import pytest
from fastapi.testclient import TestClient

from marketing_automations.ai.backend import AIResult, UsagePart
from marketing_automations.api.app import create_app
from marketing_automations.costs.pricing import Usage
from tests.fakes import FakeBackend, FakePriceLists, good_answer

PRICES = {"input": 4.0, "output": 20.0, "cache_write_5m": 5.0, "cache_write_1h": 8.0, "cache_read": 0.2}
MANUAL = {"prices": PRICES, "peak_rate": False, "source": "manual", "source_url": None}


def make_client(settings, *answers, **kw):
    return TestClient(create_app(settings, backend=FakeBackend(*answers, **kw), price_lists=FakePriceLists()))


def catalogue(c):
    return c.get("/api/ai/catalogue").json()


def model(c, mid):
    return next(m for m in catalogue(c)["models"] if m["id"] == mid)


def new_model(**over):
    return {"id": "claude-new-6", "provider_id": "anthropic", "label": "Claude New 6", "image_input": True,
            "strict_output": True, "effort_levels": ["low", "high"], "max_output_tokens": 64000,
            "fallback_model_id": None, "accepted_names": [], "price": MANUAL, **over}


def new_template(c):
    return c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x"})


def ai_calls(c):
    with c.app.state.db.connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM ai_calls ORDER BY id")]


def test_first_start_lists_providers_models_and_seed_prices(settings):
    c = make_client(settings)
    cat = catalogue(c)
    assert {p["id"]: p["api_format"] for p in cat["providers"]} == {
        "anthropic": "anthropic", "deepseek": "openai", "openai": "openai"}
    assert {m["id"] for m in cat["models"]} == {
        "claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-4-8", "claude-sonnet-5"}
    opus = model(c, "claude-opus-5-5")
    assert opus["price"]["prices"] == PRICES and opus["price"]["source"] == "seed"
    assert opus["price"]["approved_at"] and opus["fallback_model_id"] == "claude-opus-4-8"
    assert cat["last_checked_at"] is None and cat["suggestions"] == []


def test_approved_price_is_used_by_next_call_only(settings):
    c = make_client(settings, good_answer(), good_answer())
    first = new_template(c).json()
    assert first["round_cost_micro_usd"] == 1000 * 4 + 500 * 20
    doubled = {k: v * 2 for k, v in PRICES.items()}
    r = c.post("/api/ai/prices", json=[{**MANUAL, "model_id": "claude-opus-5-5", "prices": doubled}])
    assert r.status_code == 200, r.text
    assert new_template(c).json()["round_cost_micro_usd"] == 2 * first["round_cost_micro_usd"]
    earlier = c.get(f"/api/builder/templates/{first['template']['id']}").json()
    assert earlier["template"]["cost_micro_usd"] == first["round_cost_micro_usd"]


def test_editing_the_price_file_has_no_effect_after_first_start(settings, tmp_path):
    from marketing_automations.settings import Settings
    s = Settings(root=tmp_path, data_dir=tmp_path / "d")
    text = settings.prices_path.read_text()
    (tmp_path / "prices.toml").write_text(text)
    make_client(s)
    (tmp_path / "prices.toml").write_text(text.replace("input = 4.00", "input = 99.00"))
    assert model(make_client(s), "claude-opus-5-5")["price"]["prices"]["input"] == 4.0


def test_price_history_keeps_dates_and_sources(settings):
    c = make_client(settings)
    url = "https://claude.example/pricing"
    c.post("/api/ai/prices", json=[{**MANUAL, "model_id": "claude-opus-5-5", "source": "litellm", "source_url": url}])
    c.post("/api/ai/prices", json=[{**MANUAL, "model_id": "claude-opus-5-5"}])
    rows = c.get("/api/ai/prices", params={"model_id": "claude-opus-5-5"}).json()
    assert [r["source"] for r in rows] == ["manual", "litellm", "seed"]  # newest first
    assert rows[1]["source_url"] == url and all(r["approved_at"] for r in rows)


def test_model_added_by_hand_with_price(settings):
    c = make_client(settings)
    r = c.post("/api/ai/models", json=new_model())
    assert r.status_code == 201, r.text
    assert model(c, "claude-new-6")["price"]["prices"] == PRICES
    assert c.post("/api/ai/models", json=new_model()).status_code == 409  # already there


def test_model_without_price_refused(settings):
    c = make_client(settings)
    body = new_model()
    del body["price"]
    assert c.post("/api/ai/models", json=body).status_code == 422
    assert c.post("/api/ai/models", json=new_model(price={**MANUAL, "prices": {**PRICES, "input": -1}})).status_code == 422
    assert "claude-new-6" not in {m["id"] for m in catalogue(c)["models"]}


@pytest.mark.parametrize("name", ["gpt-5.5-pro", "gpt-5.3-codex"])
def test_openai_models_for_the_newer_connection_are_refused(settings, name):
    r = make_client(settings).post("/api/ai/models", json=new_model(id=name, provider_id="openai"))
    assert r.status_code == 422 and "connection" in r.json()["detail"]


def test_fallback_only_for_claude_style_models_with_a_price(settings):
    c = make_client(settings)
    assert c.post("/api/ai/models", json=new_model(fallback_model_id="claude-opus-4-8")).status_code == 201
    r = c.post("/api/ai/models", json=new_model(id="gpt-x", provider_id="openai", fallback_model_id="claude-opus-4-8"))
    assert r.status_code == 422
    assert c.post("/api/ai/models", json=new_model(id="claude-y", fallback_model_id="nope")).status_code == 422


def test_provider_added_and_key_status_shown(settings, monkeypatch):
    monkeypatch.delenv("MOONSHOT_API_KEY", raising=False)
    c = make_client(settings)
    body = {"id": "moonshot", "label": "Moonshot", "api_format": "openai", "base_url": "https://api.moonshot.ai/v1",
            "api_key_env": "MOONSHOT_API_KEY"}
    r = c.post("/api/ai/providers", json=body)
    assert r.status_code == 201, r.text
    shown = lambda: next(p for p in catalogue(c)["providers"] if p["id"] == "moonshot")  # noqa: E731
    assert shown()["key_set"] is False and shown()["api_key_env"] == "MOONSHOT_API_KEY"
    monkeypatch.setenv("MOONSHOT_API_KEY", "sk-secret-value")
    assert shown()["key_set"] is True
    assert "sk-secret-value" not in c.get("/api/ai/catalogue").text


@pytest.mark.parametrize("over", [{"base_url": "http://api.x.ai"}, {"api_format": "grpc"}, {"base_url": "https://"}])
def test_unsafe_or_unknown_provider_refused(settings, over):
    body = {"id": "x", "label": "X", "api_format": "openai", "base_url": "https://api.x.ai", "api_key_env": "X_KEY"}
    assert make_client(settings).post("/api/ai/providers", json={**body, **over}).status_code == 422


def test_model_in_use_cannot_be_switched_off(settings):
    c = make_client(settings)
    opus = model(c, "claude-opus-5-5")
    r = c.put("/api/ai/models/claude-opus-5-5", json={**opus, "enabled": False})
    assert r.status_code == 409 and "AI critique" in r.json()["detail"]
    provider = next(p for p in catalogue(c)["providers"] if p["id"] == "anthropic")
    r = c.put("/api/ai/providers/anthropic", json={**provider, "enabled": False})
    assert r.status_code == 409 and "AI critique" in r.json()["detail"]
    c.post("/api/ai/models", json=new_model())
    r = c.put("/api/ai/models/claude-new-6", json=new_model(enabled=False))
    assert r.status_code == 200 and model(c, "claude-new-6")["enabled"] is False  # still listed


def test_model_ids_may_contain_a_slash(settings):
    c = make_client(settings)
    assert c.post("/api/ai/models", json=new_model(id="team/claude-x")).status_code == 201
    r = c.put("/api/ai/models/team/claude-x", json=new_model(id="team/claude-x", label="Renamed"))
    assert r.status_code == 200 and model(c, "team/claude-x")["label"] == "Renamed"


def test_unknown_model_is_logged_then_fails(settings):
    c = make_client(settings, good_answer(), good_answer(), model="claude-surprise")
    r = new_template(c)
    assert r.status_code == 502
    assert "claude-surprise" in r.json()["detail"] and "accepted names" in r.json()["detail"]
    row = ai_calls(c)[0]
    assert row["status"] == "unknown_model" and row["cost_estimated"] == 1
    assert row["cost_micro_usd"] == 1000 * 4 + 500 * 20 and "claude-surprise" in row["serving_models"]
    # The message's advice works: accept the name, and the next call passes.
    opus = model(c, "claude-opus-5-5")
    c.put("/api/ai/models/claude-opus-5-5", json={**opus, "accepted_names": ["claude-surprise"]})
    assert new_template(c).status_code == 201 and ai_calls(c)[1]["cost_estimated"] == 0


@pytest.mark.parametrize("served", ["claude-opus-5-5-2026-09-22", "claude-opus-5-5-20260922", "claude-opus-4-8-20260528"])
def test_dated_name_is_known(settings, served):
    c = make_client(settings, AIResult(good_answer(), [UsagePart(served, Usage(1000, 0))], "r", "end_turn"))
    assert new_template(c).status_code == 201
    row = ai_calls(c)[0]
    assert row["status"] == "ok" and row["cost_estimated"] == 0
    assert row["cost_micro_usd"] == (5000 if "4-8" in served else 4000)  # the model that served it sets the price
