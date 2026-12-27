"""Acceptance tests: checking prices against two public lists, and suggested new models (ADR 0011 #3, #4, #9)."""

import pytest
from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, FakePriceLists
from tests.test_catalogue_api import MANUAL, catalogue, model, new_model

OFF_PEAK = {"input_cost_per_token": 0.15e-6, "output_cost_per_token": 0.6e-6, "cache_read_input_token_cost": 0.003e-6}


@pytest.fixture
def lists():
    return FakePriceLists()


@pytest.fixture
def c(settings, lists):
    return TestClient(create_app(settings, backend=FakeBackend(), price_lists=lists))


def check(c):
    r = c.post("/api/ai/prices/check")
    assert r.status_code == 200, r.text
    return r.json()


def approve(c, *changes):
    keys = ("model_id", "peak_rate", "source", "source_url")
    return c.post("/api/ai/prices", json=[{**{k: ch[k] for k in keys}, "prices": ch["new"]} for ch in changes])


def test_nothing_changed(c):
    out = check(c)
    assert out["changes"] == [] and out["not_found"] == [] and out["compared"] is True
    assert catalogue(c)["last_checked_at"] == out["checked_at"]


def test_check_shows_changes_and_saves_no_price(c, lists):
    lists.add("claude-opus-5-5", input=3, output=15, read=0.15, write=3.75, write_1h=6)
    [ch] = check(c)["changes"]
    assert ch["model_id"] == "claude-opus-5-5"
    assert ch["old"]["input"] == 4 and ch["new"] == {
        "input": 3, "output": 15, "cache_write_5m": 3.75, "cache_write_1h": 6, "cache_read": 0.15}
    assert ch["source_url"] == "https://anthropic.example/pricing" and ch["disagreement"] is None
    assert model(c, "claude-opus-5-5")["price"]["prices"]["input"] == 4


def test_skipped_change_returns(c, lists):
    lists.add("claude-opus-5-5", input=3)
    lists.add("claude-sonnet-5", input=1)
    changes = {ch["model_id"]: ch for ch in check(c)["changes"]}
    assert approve(c, changes["claude-sonnet-5"]).status_code == 200
    assert model(c, "claude-opus-5-5")["price"]["prices"]["input"] == 4
    assert [ch["model_id"] for ch in check(c)["changes"]] == ["claude-opus-5-5"]


def test_approval_saves_shown_values(c, lists):
    lists.add("claude-opus-5-5", input=3)
    [ch] = check(c)["changes"]
    lists.add("claude-opus-5-5", input=77)  # the list moves on before the owner approves
    approve(c, ch)
    price = model(c, "claude-opus-5-5")["price"]
    assert price["prices"]["input"] == 3 and price["source"] == "litellm"


def test_approving_several_is_all_or_nothing(c, lists):
    lists.add("claude-opus-5-5", input=3)
    [ch] = check(c)["changes"]
    assert approve(c, ch, {**ch, "model_id": "nope"}).status_code == 404
    assert model(c, "claude-opus-5-5")["price"]["prices"]["input"] == 4


def test_disagreement_is_flagged_with_reason(c, lists):
    lists.add("claude-opus-5-5", input=3, second={"input": 4})
    lists.add("deepseek-flash", "deepseek", input=0.3, output=1.2, read=0.006, write=0, write_1h=None,
              second={"input": 0.15, "output": 0.6, "read": 0.003, "write": None}, off_peak_pricing=OFF_PEAK)
    r = c.post("/api/ai/models", json=new_model(id="deepseek-flash", provider_id="deepseek", price=MANUAL))
    assert r.status_code == 201, r.text
    ch = {x["model_id"]: x for x in check(c)["changes"]}
    assert ch["claude-opus-5-5"]["disagreement"] == {
        "fields": [{"field": "input", "litellm": 3, "modelsdev": 4}], "reason": None}
    ds = ch["deepseek-flash"]
    assert ds["peak_rate"] is True and "off-peak" in ds["disagreement"]["reason"]
    assert ds["new"]["cache_write_1h"] == 0


def test_an_unchanged_price_the_lists_disagree_on_is_flagged_too(c, lists):
    lists.add("claude-opus-5-5", second={"input": 3})
    out = check(c)
    assert out["changes"] == []
    assert [d["model_id"] for d in out["unchanged_disagreements"]] == ["claude-opus-5-5"]


def test_litellm_down_changes_nothing(c, lists):
    before = check(c)["checked_at"]
    lists.litellm_down = True
    r = c.post("/api/ai/prices/check")
    assert r.status_code == 502 and "LiteLLM" in r.json()["detail"]
    assert catalogue(c)["last_checked_at"] == before


def test_modelsdev_down_not_compared(c, lists):
    check(c)
    lists.modelsdev_down = True
    lists.add("claude-opus-5-5", input=3)
    lists.add("claude-next")
    out = check(c)
    assert out["compared"] is False and len(out["changes"]) == 1 and out["suggestions"] == []
    assert catalogue(c)["last_checked_at"] == out["checked_at"]
    lists.modelsdev_down = False
    assert [s["name"] for s in check(c)["suggestions"]] == ["claude-next"]  # found by the next full check


def test_missing_model_reported(c, lists):
    del lists.litellm_data["claude-sonnet-5"]
    out = check(c)
    assert [m["model_id"] for m in out["not_found"]] == ["claude-sonnet-5"]
    assert model(c, "claude-sonnet-5")["price"]["prices"]["input"] == 2


def test_switched_off_models_are_not_checked(c, lists):
    c.post("/api/ai/models", json=new_model())
    assert [m["model_id"] for m in check(c)["not_found"]] == ["claude-new-6"]
    c.put("/api/ai/models/claude-new-6", json=new_model(enabled=False))
    assert check(c)["not_found"] == []


def test_first_check_suggests_nothing(c, lists):
    lists.add("claude-other")
    assert check(c)["suggestions"] == []


def test_first_check_after_adding_a_provider_suggests_nothing_from_it(c, lists):
    check(c)
    c.post("/api/ai/providers", json={"id": "acme", "label": "Acme", "api_format": "openai",
                                      "base_url": "https://acme.example/v1", "api_key_env": "ACME_KEY"})
    lists.add("acme-1", "acme")
    assert check(c)["suggestions"] == []
    lists.add("acme-2", "acme")
    assert check(c)["suggestions"] == [{"provider_id": "acme", "name": "acme-2"}]


def test_new_release_suggested_once(c, lists):
    check(c)
    lists.add("claude-next")
    assert check(c)["suggestions"] == [{"provider_id": "anthropic", "name": "claude-next"}]
    assert catalogue(c)["suggestions"]  # stays until handled
    left = c.post("/api/ai/suggestions/dismiss", json={"provider_id": "anthropic", "name": "claude-next"})
    assert left.status_code == 200 and left.json() == []
    assert check(c)["suggestions"] == []
    assert c.post("/api/ai/models", json=new_model(id="claude-next")).status_code == 201  # by hand still works


def test_added_suggestion_disappears(c, lists):
    check(c)
    lists.add("claude-next")
    check(c)
    assert c.post("/api/ai/models", json=new_model(id="claude-next")).status_code == 201
    assert catalogue(c)["suggestions"] == [] and check(c)["suggestions"] == []


def test_noise_is_not_suggested(c, lists):
    check(c)
    lists.add("claude-next-2026-12-20"); lists.add("claude-next-20261220")
    lists.add("claude-draw", second={"out": ("image",)})
    lists.add("claude-embed", mode="embedding")
    lists.add("claude-one-list", only_first=True)
    lists.add("gpt-9-pro", "openai", mode="responses")
    assert check(c)["suggestions"] == []


def test_lookup_prefills_form(c, lists):
    lists.add("claude-next", input=6, output=30)
    out = c.get("/api/ai/models/lookup", params={"provider": "anthropic", "name": "claude-next"}).json()
    assert out["blocked"] is None and out["listed"] is True
    assert out["price"]["prices"]["input"] == 6 and out["price"]["source"] == "litellm"
    assert out["model"]["effort_levels"] == ["low", "medium", "high"] and out["model"]["image_input"] is True
    assert out["model"]["max_output_tokens"] == 128000


def test_lookup_finds_names_with_a_repeated_provider_prefix(c, lists):
    lists.add("deepseek/deepseek-next", "deepseek", only_first=True)
    out = c.get("/api/ai/models/lookup", params={"provider": "deepseek", "name": "deepseek-next"}).json()
    assert out["listed"] is True and out["model"]["id"] == "deepseek-next"


def test_responses_model_refused(c, lists):
    lists.add("gpt-9-special", "openai", mode="responses")
    out = c.get("/api/ai/models/lookup", params={"provider": "openai", "name": "gpt-9-special"}).json()
    assert "connection" in out["blocked"]


def test_unlisted_model_or_unreachable_list_leaves_the_price_to_the_owner(c, lists):
    out = c.get("/api/ai/models/lookup", params={"provider": "anthropic", "name": "claude-secret"}).json()
    assert out["listed"] is False and out["reachable"] is True and out["price"] is None and out["blocked"] is None
    lists.litellm_down = True
    out = c.get("/api/ai/models/lookup", params={"provider": "anthropic", "name": "claude-secret"}).json()
    assert out["reachable"] is False and out["price"] is None
