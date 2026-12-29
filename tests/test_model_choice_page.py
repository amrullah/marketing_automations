"""Acceptance tests (Playwright): choosing and comparing models in the Template Builder (ADR 0012)."""

import re
import threading

import pytest
from playwright.sync_api import expect, sync_playwright

from marketing_automations.ai.backend import AIError
from tests.fakes import FakePriceLists, ModelBackend
from tests.test_catalogue_api import new_model

OPUS, SONNET, GPT, DEEP = "claude-opus-5-5", "claude-sonnet-5-5", "gpt-x", "deepseek-flash"


@pytest.fixture
def backend():
    return ModelBackend()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1400, "height": 1000}).new_page()
        page.set_default_timeout(15_000)
        yield page
        browser.close()


@pytest.fixture
def base(live_server, page, backend, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "sk-test")
    url = live_server(backend=backend, price_lists=FakePriceLists())
    for over in ({"id": DEEP, "provider_id": "deepseek", "label": "DeepSeek Flash", "image_input": False,
                  "strict_output": False}, {"id": GPT, "provider_id": "openai", "label": "GPT X"}):
        assert page.request.post(url + "/api/ai/models", data=new_model(**over)).status == 201
    return url


def card(page, model):
    return page.locator(f'[data-testid="draft-card"][data-model="{model}"]')


def choose(page, index, model, effort):
    row = page.get_by_test_id("choice-row").nth(index)
    row.get_by_test_id("choice-model").select_option(model)
    row.get_by_test_id("choice-effort").select_option(effort)


def start(page, base, *choices):
    page.goto(base + "/builder")
    page.get_by_label("Describe the design").fill("wallet ad")
    for i, (model, effort) in enumerate(choices):
        if i:
            page.get_by_test_id("add-choice").click()
        choose(page, i, model, effort)
    page.get_by_role("button", name="Create first draft").click()


def test_compare_and_keep_in_builder(page, base):
    page.goto(base + "/builder")
    expect(page.get_by_test_id("choice-model")).to_have_value(OPUS)  # the Settings default, ready to use
    expect(page.get_by_test_id("choice-effort")).to_have_value("high")
    start(page, base, (OPUS, "high"), (GPT, "low"), (DEEP, "high"))
    expect(page.get_by_test_id("draft-card")).to_have_count(3)
    for model, label in ((OPUS, "Claude Opus 5.5"), (GPT, "GPT X"), (DEEP, "DeepSeek Flash")):
        expect(card(page, model)).to_contain_text(label)
        expect(card(page, model).get_by_test_id("draft-cost")).to_contain_text("$")
        expect(card(page, model).locator("iframe")).to_be_visible()
    card(page, GPT).get_by_role("button", name="Keep this one").click()
    page.wait_for_url("**/builder#/t/*")
    page.get_by_test_id("other-drafts").click()
    expect(card(page, GPT)).to_contain_text("Kept")
    card(page, OPUS).get_by_role("button", name="Keep this one").click()
    page.wait_for_url("**/builder#/t/*")
    page.get_by_test_id("save-button").click()
    expect(page.get_by_test_id("other-drafts")).to_have_count(0, timeout=60_000)


def test_unfinished_brief_reopens(page, base, backend):
    backend.hold[GPT] = threading.Event()
    backend.answers[DEEP] = AIError("The AI service returned an error (529): overloaded")
    start(page, base, (GPT, "low"), (DEEP, "low"))
    expect(card(page, DEEP)).to_contain_text("529")
    expect(card(page, GPT)).to_contain_text("Designing")
    page.goto(base + "/builder")
    backend.hold[GPT].set()
    page.get_by_test_id("unfinished-row").get_by_role("link").click()
    expect(card(page, GPT).get_by_role("button", name="Keep this one")).to_be_visible()
    page.goto(base + "/builder")
    page.once("dialog", lambda d: d.accept())
    page.get_by_test_id("unfinished-row").get_by_role("button", name="Discard").click()
    expect(page.get_by_test_id("unfinished-row")).to_have_count(0)


def test_editor_pickers_and_costs(page, base, backend):
    start(page, base, (OPUS, "high"))
    page.get_by_role("button", name="Keep this one").click()
    page.wait_for_url("**/builder#/t/*")
    expect(page.get_by_test_id("chat-model")).to_have_value(SONNET)
    expect(page.get_by_test_id("suggest-model")).to_have_value(OPUS)
    page.get_by_test_id("chat-model").select_option(GPT)
    page.get_by_test_id("chat-effort").select_option("high")
    expect(page.get_by_test_id("suggest-model")).to_have_value(OPUS)  # the other action keeps its own
    page.get_by_placeholder("Describe a change…").fill("warmer")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_test_id("last-cost")).to_contain_text("$0.0140")
    page.reload()
    expect(page.get_by_test_id("chat-model")).to_have_value(GPT)
    expect(page.get_by_test_id("chat-effort")).to_have_value("high")
    backend.answers[GPT] = AIError("The AI service returned an error (529): overloaded")
    page.get_by_placeholder("Describe a change…").fill("cooler")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_role("alert")).to_contain_text("GPT X")
    expect(page.get_by_test_id("last-cost")).to_contain_text("$0.0000")


def test_blocked_reason_and_results_table(page, base):
    page.goto(base + "/builder")
    page.get_by_role("button", name="From a reference ad").click()
    expect(page.get_by_test_id("choice-model").locator(f'option[value="{DEEP}"]')).to_be_disabled()
    expect(page.get_by_test_id("blocked-models")).to_contain_text("DeepSeek Flash")
    expect(page.get_by_test_id("blocked-models")).to_contain_text("image")
    start(page, base, (OPUS, "high"), (GPT, "low"))
    card(page, OPUS).get_by_role("button", name="Keep this one").click()
    page.wait_for_url("**/builder#/t/*")
    page.get_by_test_id("save-button").click()
    expect(page.get_by_test_id("other-drafts")).to_have_count(0, timeout=60_000)
    page.goto(base + "/builder")
    results = page.get_by_test_id("model-results")
    expect(results).to_contain_text("Claude Opus 5.5")
    expect(results).to_contain_text("GPT X")


def test_first_drafts_can_be_shown_in_brand_colours(page, base):
    start(page, base, (OPUS, "high"))
    iframe = card(page, OPUS).locator("iframe")
    expect(iframe).to_have_attribute("srcdoc", re.compile("<html"))
    preset = iframe.get_attribute("srcdoc")

    with page.expect_request(lambda r: r.url.endswith("/preview") and r.post_data_json.get("brand") == "pinespin") as sent:
        page.get_by_label("Colours").select_option("pinespin")
    assert sent.value.response().ok
    expect(iframe).not_to_have_attribute("srcdoc", preset)
    expect(page.get_by_role("button", name="dark", exact=True)).to_have_count(0)

    page.get_by_label("Colours").select_option("")
    expect(iframe).to_have_attribute("srcdoc", preset)
    expect(page.get_by_role("button", name="dark", exact=True)).to_be_visible()
