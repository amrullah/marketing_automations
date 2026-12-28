"""Acceptance tests (Playwright): the guided form, the wording check and rounds (ADR 0013).

Elements are found by data-testid:
  input-<id> · input-<id>-source · input-<id>-remove · tag-chip · tag-removed · focus-reset · finding · finding-fix
  finding-dismiss · ai-request · style-fields · brief-form · round (data-round) · round-changes · use-inputs · ctl-tone
"""

import io

import httpx
import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from tests.fakes import FakePriceLists, ModelBackend

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"


@pytest.fixture
def backend():
    return ModelBackend()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1500, "height": 1000}).new_page()
        page.set_default_timeout(15_000)
        yield page
        browser.close()


@pytest.fixture
def base(live_server, backend, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    return live_server(backend=backend, price_lists=FakePriceLists())


def t(page, testid):
    return page.get_by_test_id(testid)


def add_reference(base, name, color, *tags):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "PNG")
    ref = httpx.post(base + "/api/references", files={"file": (f"{name}.png", buf.getvalue(), "image/png")}).json()
    httpx.patch(f"{base}/api/references/{ref['id']}", json={"name": name, "tags": list(tags)})
    return ref["id"]


def open_with_reference(page, base, name):
    page.goto(base + "/builder")
    page.get_by_role("button", name="From a reference ad").click()
    t(page, "ref-card").get_by_text(name).click()


def describe(page, text):
    page.get_by_label("Describe the design").fill(text)


def create(page):
    page.get_by_role("button", name="Create first draft").click()
    expect(t(page, "round")).to_have_count(1)


def round_(page, n):
    return page.locator(f'[data-testid="round"][data-round="{n}"]')


def sent(backend, i=-1):
    return backend.requests[i].messages[-1]["content"][-1]["text"]


def test_tags_preselect_and_become_chips(page, base):
    add_reference(base, "Tan", "#aa7744", "calm", "leather", "warm")
    add_reference(base, "Blue", "#112244", "spotlight")
    open_with_reference(page, base, "Tan")
    expect(t(page, "input-mood")).to_have_value("calm")
    expect(t(page, "input-mood-source")).to_contain_text("calm")
    expect(t(page, "tag-chip")).to_have_count(2)  # "warm" matches Mood too, but "calm" comes first
    expect(t(page, "tag-chip").first).to_contain_text("leather")
    t(page, "input-background").select_option("gradient")
    t(page, "ref-card").get_by_text("Blue").click()  # new tags, but what the owner set stays
    expect(t(page, "input-mood")).to_have_value("")
    expect(t(page, "input-light")).to_have_value("spotlight")
    expect(t(page, "input-background")).to_have_value("gradient")
    t(page, "input-light-remove").click()
    expect(t(page, "input-light")).to_have_value("")
    expect(t(page, "tag-removed")).to_contain_text("spotlight")


def test_a_tag_never_replaces_what_the_owner_set(page, base):
    add_reference(base, "Tan", "#aa7744", "calm")
    page.goto(base + "/builder")
    t(page, "input-mood").select_option("moody")
    page.get_by_role("button", name="From a reference ad").click()
    t(page, "ref-card").get_by_text("Tan").click()
    expect(t(page, "tag-chip")).to_contain_text("calm")
    expect(t(page, "input-mood")).to_have_value("moody")


def test_removed_tag_is_left_out_and_can_be_put_back(page, base, backend):
    rid = add_reference(base, "Tan", "#aa7744", "calm", "leather")
    open_with_reference(page, base, "Tan")
    t(page, "tag-chip").get_by_role("button").click()
    expect(t(page, "tag-chip")).to_have_count(0)
    expect(t(page, "tag-removed")).to_contain_text("leather")
    create(page)
    expect(page.get_by_role("button", name="Keep this one")).to_have_count(1)
    assert "leather" not in sent(backend)
    assert httpx.get(f"{base}/api/references/{rid}").json()["tags"] == ["calm", "leather"]
    t(page, "tag-removed").get_by_role("button").click()
    expect(t(page, "tag-chip")).to_contain_text("leather")
    page.get_by_role("button", name="Ask for another round").click()
    expect(round_(page, 2).get_by_test_id("round-changes")).to_contain_text("Put back: leather")
    expect(page.get_by_role("button", name="Keep this one")).to_have_count(2)
    assert "leather" in sent(backend)


def test_style_change_resets_focus_and_says_so(page, base):
    page.goto(base + "/builder")
    style = page.get_by_label("Style", exact=True)
    expect(t(page, "input-focus").locator("option[value=quote]")).to_have_count(0)
    style.select_option("social_proof")
    expect(t(page, "style-fields")).to_contain_text("Testimonial")
    t(page, "input-focus").select_option("quote")
    style.select_option("offer_sale")
    expect(t(page, "input-focus")).to_have_value("")
    expect(t(page, "focus-reset")).to_contain_text("Let the AI decide")
    expect(t(page, "style-fields")).to_contain_text("Promo code")


def test_fix_changes_text_and_ignoring_still_sends(page, base, backend):
    page.goto(base + "/builder")
    describe(page, "calm, 85mm lens, no text")
    expect(t(page, "finding")).to_have_count(2)
    t(page, "finding").filter(has_text="85mm lens").get_by_test_id("finding-fix").click()
    expect(page.get_by_label("Describe the design")).to_have_value("calm, no text")
    expect(t(page, "finding")).to_have_count(1)
    t(page, "finding-dismiss").click()
    expect(t(page, "finding")).to_have_count(0)
    describe(page, "calm and warm, no text")  # the same wording stays dismissed
    expect(t(page, "ai-request")).to_contain_text("calm and warm, no text")
    expect(t(page, "finding")).to_have_count(0)
    create(page)
    expect(page.get_by_role("button", name="Keep this one")).to_have_count(1)
    assert "calm and warm, no text" in sent(backend)
    expect(t(page, "finding")).to_have_count(0)  # also in this brief's form


def test_fix_asks_before_replacing_an_input(page, base):
    page.goto(base + "/builder")
    describe(page, "calm, empty left third")
    t(page, "finding-fix").click()
    expect(t(page, "input-placement")).to_have_value("left")
    t(page, "input-placement").select_option("right")
    describe(page, "calm, empty left third")
    page.once("dialog", lambda d: d.dismiss())
    t(page, "finding-fix").click()
    expect(t(page, "finding")).to_have_count(0)
    expect(t(page, "input-placement")).to_have_value("right")


def test_shown_request_is_the_sent_request(page, base, backend):
    page.goto(base + "/builder")
    describe(page, "wallet ad")
    t(page, "input-mood").select_option("opulent")
    page.get_by_text("See what the AI is asked").click()
    expect(t(page, "ai-request")).to_contain_text("Mood: opulent")
    expect(t(page, "ai-request")).to_contain_text("wallet ad")
    shown = t(page, "ai-request").text_content()
    create(page)
    expect(page.get_by_role("button", name="Keep this one")).to_have_count(1)
    assert sent(backend) == shown


def test_second_round_says_what_changed_and_round_one_can_be_kept(page, base):
    page.goto(base + "/builder")
    describe(page, "wallet ad")
    create(page)
    expect(page.get_by_role("button", name="Keep this one")).to_have_count(1)  # one model: beside the form
    expect(t(page, "brief-form")).to_be_visible()
    expect(page.get_by_label("Style", exact=True)).to_be_disabled()
    expect(page.get_by_label("Describe the design")).to_have_value("wallet ad")
    t(page, "input-light").select_option("spotlight")
    page.get_by_role("button", name="Ask for another round").click()
    expect(t(page, "round")).to_have_count(2)
    expect(t(page, "round").first).to_have_attribute("data-round", "2")  # newest first
    expect(round_(page, 2).get_by_test_id("round-changes")).to_contain_text("Light: spotlight")
    round_(page, 1).get_by_test_id("use-inputs").click()
    expect(t(page, "input-light")).to_have_value("")
    round_(page, 1).get_by_role("button", name="Keep this one").click()
    page.wait_for_url("**/builder#/t/*")
    t(page, "other-drafts").click()
    expect(round_(page, 1)).to_contain_text("Kept")


def test_rounds_and_unsent_inputs_survive_reopening(page, base):
    page.goto(base + "/builder")
    describe(page, "wallet ad")
    t(page, "input-mood").select_option("calm")
    page.reload()
    expect(page.get_by_label("Describe the design")).to_have_value("wallet ad")
    expect(t(page, "input-mood")).to_have_value("calm")
    create(page)
    t(page, "input-light").select_option("even")
    page.goto(base + "/builder")
    expect(page.get_by_label("Describe the design")).to_have_value("")  # that brief was sent
    t(page, "unfinished-row").get_by_role("link").click()
    expect(t(page, "round")).to_have_count(1)
    expect(t(page, "input-light")).to_have_value("even")
    page.evaluate("localStorage.clear()")
    page.reload()
    expect(t(page, "input-mood")).to_have_value("calm")  # from the latest round
    expect(t(page, "input-light")).to_have_value("")


def test_start_a_new_brief_fills_the_start_page(page, base):
    add_reference(base, "Tan", "#aa7744", "leather")
    open_with_reference(page, base, "Tan")
    t(page, "input-mood").select_option("warm")
    create(page)
    page.get_by_role("button", name="Start a new brief").click()
    expect(t(page, "ref-chosen")).to_contain_text("Tan")
    expect(t(page, "input-mood")).to_have_value("warm")
    expect(t(page, "tag-chip")).to_contain_text("leather")
    expect(page.get_by_label("Style", exact=True)).to_be_enabled()


def test_tone_control_makes_no_ai_call(page, base, backend):
    page.goto(base + "/builder#/t/minimal_product")
    canvas = page.frame_locator("[data-testid=preview-frame]").locator("html")
    expect(canvas).to_have_css("--color-background", "#FFFFFF")
    t(page, "ctl-tone").select_option("dark")
    expect(canvas).to_have_css("--color-background", "#1B1B1F")
    assert backend.requests == []
