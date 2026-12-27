"""Acceptance tests: the model and effort of each AI feature, chosen on Settings (ADR 0011 #6, #7, #10)."""

import pytest
from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, FakePriceLists, good_answer
from tests.test_catalogue_api import catalogue, model, new_model, new_template

URL = "/api/settings/ai-features"
FEATURES = {"template_create", "template_edit", "template_suggest", "brand_font_suggest", "creative_critique"}


@pytest.fixture
def c(settings, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    return TestClient(create_app(settings, backend=FakeBackend(good_answer(), good_answer()), price_lists=FakePriceLists()))


def save(c, **changes):
    features = {**c.get(URL).json()["features"], **changes}
    return c.put(URL, json=features)


def option(c, feature, mid):
    return next(o for o in c.get(URL).json()["options"][feature] if o["model"] == mid)


def test_defaults_until_first_save(c, monkeypatch):
    f = c.get(URL).json()["features"]
    assert set(f) == FEATURES
    assert f["template_create"] == {"model": "claude-opus-5-5", "effort": "high"}
    assert f["brand_font_suggest"] == {"model": "claude-sonnet-5-5", "effort": "low"}


@pytest.mark.parametrize("feature", sorted(FEATURES))
def test_each_feature_uses_saved_choice(c, feature):
    c.post("/api/ai/models", json=new_model())
    choice = {"model": "claude-new-6", "effort": "low"}
    r = save(c, **{feature: choice})
    assert r.status_code == 200 and r.json()["features"][feature] == choice, r.text
    for service in (c.app.state.builder.config, c.app.state.brand_service.ai.config, c.app.state.creatives.config):
        fm = service.for_feature(feature)
        assert (fm.model, fm.effort, fm.max_output_tokens) == ("claude-new-6", "low", 64000)


def test_next_call_sends_the_saved_model_effort_and_limits(c):
    c.post("/api/ai/models", json=new_model(max_output_tokens=9000))
    save(c, template_create={"model": "claude-new-6", "effort": "low"})
    assert new_template(c).status_code == 201
    req = c.app.state.builder.backend.requests[-1]
    assert (req.model, req.effort, req.fallback_model, req.max_tokens) == ("claude-new-6", "low", None, 9000)


def test_saved_values_win_over_the_environment(settings, c, monkeypatch):
    save(c)
    monkeypatch.setenv("MA_EFFORT_CREATE", "low")
    again = TestClient(create_app(settings, backend=FakeBackend(), price_lists=FakePriceLists()))
    assert again.get(URL).json()["features"]["template_create"]["effort"] == "high"


def test_blocked_choices_give_reason(c):
    c.post("/api/ai/models", json=new_model(id="claude-blind", image_input=False))
    c.post("/api/ai/models", json=new_model(id="gpt-x", provider_id="openai"))
    assert "image" in option(c, "creative_critique", "claude-blind")["blocked"]
    assert option(c, "template_edit", "claude-blind")["blocked"] is None
    assert "later" in option(c, "template_edit", "gpt-x")["blocked"]
    low = "low"
    for choice in ({"model": "claude-blind", "effort": low}, {"model": "gpt-x", "effort": low},
                   {"model": "nope", "effort": low}, {"model": "claude-opus-5-5", "effort": "extreme"}):
        r = save(c, creative_critique=choice)
        assert r.status_code == 422 and r.json()["detail"], choice


def test_a_provider_without_a_key_cannot_be_chosen(c, monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY"); monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert "ANTHROPIC_API_KEY" in option(c, "template_edit", "claude-opus-5-5")["blocked"]
    assert save(c).status_code == 422


def test_switched_off_models_are_not_offered(c):
    c.post("/api/ai/models", json=new_model())
    c.put("/api/ai/models/claude-new-6", json=new_model(enabled=False))
    assert "claude-new-6" not in [o["model"] for o in c.get(URL).json()["options"]["template_edit"]]
    assert save(c, template_edit={"model": "claude-new-6", "effort": "low"}).status_code == 422


def test_in_use_follows_the_saved_choice(c):
    c.post("/api/ai/models", json=new_model())
    save(c, template_edit={"model": "claude-new-6", "effort": "low"})
    r = c.put("/api/ai/models/claude-new-6", json=new_model(enabled=False))
    assert r.status_code == 409 and "Edit a template" in r.json()["detail"]
    assert model(c, "claude-new-6")["used_by"] and catalogue(c)


def test_reference_image_is_blocked_before_paying_when_the_model_cannot_read_images(c, product_png):
    c.post("/api/ai/models", json=new_model(id="claude-blind", image_input=False))
    save(c, template_create={"model": "claude-blind", "effort": "low"})
    ref = c.post("/api/references", files={"file": ("a.png", product_png, "image/png")})
    assert ref.status_code in (200, 201), ref.text
    rid = ref.json().get("id") or ref.json()["reference"]["id"]
    r = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x", "reference_id": rid})
    assert r.status_code == 422 and "image" in r.json()["detail"]
    assert c.app.state.builder.backend.requests == []
