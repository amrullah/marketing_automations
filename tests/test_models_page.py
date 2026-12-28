"""Acceptance tests (Playwright): the models and prices screen, and AI features on Settings (ADR 0011)."""

import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

from marketing_automations.storage.app_settings import AppSettingsRepository
from marketing_automations.storage.database import Database
from tests.fakes import FakePriceLists, good_answer, post_template


@pytest.fixture
def lists():
    return FakePriceLists()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()
        page.set_default_timeout(10_000)
        yield page
        browser.close()


def row(page, mid):
    return page.locator(f'[data-testid="model-row"][data-model="{mid}"]')


def test_prices_page_check_and_approve(live_server, page, lists):
    base = live_server(price_lists=lists)
    page.goto(base + "/settings")
    page.get_by_test_id("models-link").click()
    expect(row(page, "claude-opus-5-5")).to_contain_text("Original price file")
    page.get_by_test_id("check-prices").click()
    expect(page.get_by_test_id("no-changes")).to_be_visible()

    lists.add("claude-opus-5-5", input=3, second={"input": 4})
    lists.add("claude-sonnet-5", input=1)
    lists.add("claude-next")
    page.get_by_test_id("check-prices").click()
    change = page.locator('[data-testid="price-change"][data-model="claude-opus-5-5"]')
    expect(change).to_contain_text("$4"); expect(change).to_contain_text("$3")
    expect(change.get_by_role("link")).to_have_attribute("href", "https://anthropic.example/pricing")
    expect(change.get_by_test_id("disagreement")).to_be_visible()
    change.get_by_role("button", name="Approve").click()
    expect(change).to_have_count(0)
    expect(row(page, "claude-opus-5-5")).to_contain_text("$3")
    page.get_by_test_id("approve-all").click()
    expect(page.get_by_test_id("price-change")).to_have_count(0)
    expect(row(page, "claude-sonnet-5")).to_contain_text("$1")

    # The earlier price stays readable.
    row(page, "claude-opus-5-5").get_by_role("button", name="Earlier prices").click()
    expect(page.get_by_test_id("price-history")).to_contain_text("Original price file")

    # Add the suggested model: the form is filled in from the lists.
    page.locator('[data-testid="suggestion"]').get_by_role("button", name="Add").click()
    expect(page.get_by_test_id("model-id")).to_have_value("claude-next")
    expect(page.get_by_test_id("listed-price")).to_contain_text("$20")
    page.get_by_test_id("save-model").click()
    expect(row(page, "claude-next")).to_be_visible()
    expect(page.get_by_test_id("suggestion")).to_have_count(0)


def test_model_added_with_a_typed_price(live_server, page, lists):
    page.goto(live_server(price_lists=lists) + "/models")
    page.get_by_test_id("add-model").click()
    page.get_by_test_id("model-provider").select_option("deepseek")
    page.get_by_test_id("model-id").fill("deepseek-secret")
    page.get_by_test_id("look-up").click()
    for field, value in {"input": "0.3", "output": "1.2", "cache_write_5m": "0", "cache_write_1h": "0", "cache_read": "0.006"}.items():
        page.get_by_test_id(f"price-{field}").fill(value)
    page.get_by_test_id("price-peak").check()
    page.get_by_test_id("model-max-output").fill("8000")
    page.get_by_test_id("save-model").click()
    expect(row(page, "deepseek-secret")).to_contain_text("Typed by hand")
    expect(row(page, "deepseek-secret")).to_contain_text("up to")


@pytest.mark.parametrize("days, stale", [(29, False), (31, True)])
def test_old_check_is_highlighted(live_server, page, settings, days, stale):
    when = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    AppSettingsRepository(Database(settings.db_path)).set("price_check", {"last_checked_at": when})
    page.goto(live_server() + "/models")
    expect(page.get_by_test_id("last-checked")).to_have_class(re.compile("warn") if stale else re.compile("^hint$"))


def test_settings_page_shows_blocked_models(live_server, page, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test"); monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    base = live_server()
    from tests.test_catalogue_api import new_model
    assert page.request.post(base + "/api/ai/models", data=new_model(id="gpt-x", provider_id="openai", label="GPT X")).status == 201
    assert page.request.post(base + "/api/ai/models", data=new_model(id="deep-x", provider_id="deepseek", label="Deep X")).status == 201
    page.goto(base + "/settings")
    select = page.get_by_test_id("feature-model-template_edit")
    expect(select.locator('option[value="gpt-x"]')).to_be_enabled()  # unlocked (ADR 0012 #4)
    expect(select.locator('option[value="deep-x"]')).to_be_disabled()
    expect(page.get_by_test_id("blocked-models")).to_contain_text("Deep X")
    expect(page.get_by_test_id("blocked-models")).to_contain_text("DEEPSEEK_API_KEY")
    select.select_option("claude-opus-5-5")
    page.get_by_test_id("feature-effort-template_edit").select_option("max")
    page.get_by_test_id("save-features").click()
    expect(page.get_by_test_id("features-saved")).to_be_visible()
    page.reload()
    expect(page.get_by_test_id("feature-model-template_edit")).to_have_value("claude-opus-5-5")
    expect(page.get_by_test_id("feature-effort-template_edit")).to_have_value("max")


def test_costs_read_up_to_in_the_builder(live_server, page):
    from tests.test_catalogue_api import MANUAL
    base = live_server(good_answer())
    page.request.post(base + "/api/ai/prices", data=[{**MANUAL, "peak_rate": True, "model_id": "claude-opus-5-5"}])
    post_template(httpx.Client(base_url=base), prompt="x")
    page.goto(base + "/builder")
    expect(page.get_by_text("up to $0.0140").first).to_be_visible()
