"""Unit tests: name rules, price list parsing and the structure check behind the model catalogue (ADR 0011)."""

import pytest

from marketing_automations.ai.structure import parse_answer, structure_problems
from marketing_automations.catalogue import price_lists as pl
from marketing_automations.catalogue.names import has_date_suffix, is_dated_version, needs_responses_api
from marketing_automations.costs.pricing import Cost, cost_fields
from tests.fakes import FakePriceLists, litellm_entry, modelsdev_entry


@pytest.mark.parametrize("name, dated", [
    ("gpt-5.5-2026-04-23", True), ("claude-x-20260423", True), ("deepseek-v4.1-flash-1214", True),
    ("gpt-5.5", False), ("claude-opus-5-5", False), ("gpt-9-2026-99-99", False), ("model-9999", False), ("gpt-4096", False)])
def test_date_suffix(name, dated):
    assert has_date_suffix(name) is dated


def test_only_the_requested_name_plus_a_date_is_a_version_of_it():
    assert is_dated_version("gpt-5.5-2026-04-23", "gpt-5.5")
    assert not is_dated_version("gpt-5.5-pro-2026-04-23", "gpt-5.5")
    assert not is_dated_version("gpt-5.5", "gpt-5.5") and not is_dated_version("gpt-5.52026-04-23", "gpt-5.5")


@pytest.mark.parametrize("provider, name, needs", [
    ("openai", "gpt-5.5-pro", True), ("openai", "gpt-5.5-pro-2026-04-23", True), ("openai", "gpt-5.1-codex-mini", True),
    ("openai", "gpt-5.5", False), ("deepseek", "deepseek-v4-pro", False)])
def test_newer_connection_names(provider, name, needs):
    assert needs_responses_api(provider, name) is needs


def test_litellm_prices_are_per_million_tokens_without_float_noise():
    price = pl.litellm_price(litellm_entry(input=0.3, output=1.2, read=0.006, write=None, write_1h=None))
    assert price == {"input": 0.3, "output": 1.2, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0.006}


def test_an_unlisted_cache_read_price_is_never_understated():
    entry = litellm_entry(input=3)
    del entry["cache_read_input_token_cost"]
    assert pl.litellm_price(entry)["cache_read"] == 3


def test_entries_without_a_usable_price_are_ignored():
    entry = litellm_entry()
    del entry["output_cost_per_token"]
    assert pl.litellm_price(entry) is None
    assert pl.litellm_price({**litellm_entry(), "input_cost_per_token": "free"}) is None


def test_names_are_taken_from_the_provider_only_and_lose_a_repeated_prefix():
    raw = {"deepseek/a": litellm_entry("deepseek", input=1), "a": litellm_entry("deepseek", input=2),
           "deepseek/b": litellm_entry("deepseek"), "azure/a": litellm_entry("azure"), "sample_spec": "text"}
    models = pl.litellm_models(raw, "deepseek")
    assert set(models) == {"a", "b"} and models["a"]["input_cost_per_token"] == 2e-6  # the plain name wins


def test_disagreement_only_compares_what_both_lists_have():
    entry = litellm_entry(input=4)
    other = modelsdev_entry("m", write=None)
    assert pl.disagreement(entry, other) is None
    assert pl.disagreement(entry, {"id": "m"}) is None
    assert pl.disagreement(entry, None) is None


def test_public_lists_turn_every_failure_into_list_unavailable():
    import httpx
    for response in (httpx.Response(500), httpx.Response(200, text="<html>"), httpx.Response(200, json=[])):
        lists = pl.PublicPriceLists(transport=httpx.MockTransport(lambda r, resp=response: resp))
        with pytest.raises(pl.ListUnavailable):
            lists.litellm()
        with pytest.raises(pl.ListUnavailable):
            lists.modelsdev()


def test_new_listed_text_models():
    lists = FakePriceLists()
    assert pl.suggestable(lists.litellm(), lists.modelsdev(), "anthropic") == set(FakePriceLists.CLAUDE)
    assert pl.suggestable(lists.litellm(), lists.modelsdev(), "nobody") == set()


def test_a_sum_of_costs_keeps_every_mark():
    total = 0 + Cost(5) + Cost(7, up_to=True) + Cost(1, estimated=True)
    assert total == 13 and (total.up_to, total.estimated) == (True, True)
    assert sum([Cost(1), Cost(2, up_to=True)]).up_to is True
    assert cost_fields("round_cost", total) == {
        "round_cost_micro_usd": 13, "round_cost_up_to": True, "round_cost_estimated": True}
    assert cost_fields("cost", 0) == {"cost_micro_usd": 0, "cost_up_to": False, "cost_estimated": False}


SCHEMA = {"type": "object", "required": ["items"], "additionalProperties": False, "properties": {
    "items": {"type": "array", "items": {"type": "object", "required": ["k", "n"], "additionalProperties": False,
                                         "properties": {"k": {"type": "string", "enum": ["a"]}, "n": {"type": "integer"}}}}}}


@pytest.mark.parametrize("data, problem", [
    ({"items": [{"k": "a", "n": 1}]}, None), ({}, "items"), ([], "object"), ({"items": {}}, "list"),
    ({"items": [{"k": "b", "n": 1}]}, "items[0].k"), ({"items": [{"k": "a", "n": True}]}, "items[0].n"),
    ({"items": [{"k": "a"}]}, "items[0]"), ({"items": [], "extra": 1}, "extra")])
def test_structure_problems(data, problem):
    found = structure_problems(data, SCHEMA)
    assert (found == []) if problem is None else (problem in found[0])


@pytest.mark.parametrize("text, data", [('{"a": 1}', {"a": 1}), ('```json\n{"a": 1}\n```', {"a": 1}), ("", None), ("hi", None), ("[1]", None)])
def test_parse_answer(text, data):
    assert parse_answer(text) == data
