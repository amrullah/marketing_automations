"""Acceptance tests (Playwright): the warning and the guided fix for an incomplete first draft."""

import pytest
from playwright.sync_api import expect, sync_playwright

from tests.fakes import FakePriceLists, ModelBackend
from tests.incomplete_answers import without

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"


@pytest.fixture
def backend():
    return ModelBackend({OPUS: without("cta"), SONNET: without("cta")})


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1400, "height": 1000}).new_page()
        page.set_default_timeout(15_000)
        yield page
        browser.close()


@pytest.fixture
def base(live_server, backend, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    return live_server(backend=backend, price_lists=FakePriceLists())


def start(page, base, *models):
    page.goto(base + "/builder")
    page.get_by_label("Describe the design").fill("wallet ad")
    for i, model in enumerate(models):
        if i:
            page.get_by_test_id("add-choice").click()
        page.get_by_test_id("choice-row").nth(i).get_by_test_id("choice-model").select_option(model)
    page.get_by_role("button", name="Create first draft").click()


def test_criterion_5_draft_cards_name_the_missing_fields(page, base):
    start(page, base, OPUS, SONNET)
    expect(page.get_by_test_id("draft-missing")).to_have_count(2)
    expect(page.get_by_test_id("draft-missing").first).to_contain_text("Missing: call to action")


def test_criteria_8_and_9_kept_draft_shows_notice_and_fills_the_chat(page, base, backend):
    start(page, base, OPUS)
    page.get_by_role("button", name="Keep this one").click()
    note = page.get_by_test_id("missing-note")
    expect(note).to_contain_text("This design has no call to action. Ask the AI to add it:")
    note.get_by_role("button", name="Use this message").click()
    box = page.get_by_placeholder("Describe a change…")
    expect(box).to_have_value("Add a call to action in the open space. Keep the background and make sure it "
                              "doesn't cover any text.")
    expect(box).to_be_focused()
    page.wait_for_timeout(500)
    assert len(backend.requests) == 2  # the draft and its retry; nothing was sent

    note.get_by_role("button", name="Dismiss").click()
    expect(note).to_have_count(0)
    page.reload()
    expect(page.get_by_placeholder("Describe a change…")).to_be_visible()
    expect(note).to_have_count(0)
