"""Acceptance tests (Playwright): the drawings, "See examples" and the Style guide page.

Elements are found by data-testid:
  input-<id>-examples · examples-dialog · example (data-option) · example-name · example-help · example-decide
  examples-guide · style-guide-link · guide-section (id = input) · drawing · ad (data-brand) · headline
The current choice has aria-current="true".
"""

import io
import itertools

import httpx
import pytest
from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import expect, sync_playwright

from marketing_automations.design import guided
from tests.fakes import FakePriceLists, ModelBackend

SHOWN = ("mood", "look", "background", "light", "tone")
OPTIONS = {i["id"]: i["options"] for i in guided.for_form() if i["id"] in SHOWN}
MAY_DIFFER = "The AI may draw it differently"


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


def open_builder(page, base):
    page.goto(base + "/builder")
    expect(t(page, "input-mood")).to_be_visible()


def open_examples(page, input_id):
    t(page, f"input-{input_id}-examples").click()
    expect(t(page, "examples-dialog")).to_be_visible()


def example(page, option_id):
    return t(page, "examples-dialog").locator(f'[data-testid="example"][data-option="{option_id}"]')


def section(page, input_id):
    return page.locator(f'[data-testid="guide-section"]#{input_id}')


def guide_drawing(page, input_id, option_id):
    return section(page, input_id).locator(f'[data-option="{option_id}"]').get_by_test_id("drawing")


def open_guide(page, base):
    page.goto(base + "/style-guide")
    expect(t(page, "guide-section")).to_have_count(5)


def shot(locator):
    return Image.open(io.BytesIO(locator.screenshot(animations="disabled"))).convert("RGB")


def differing(a, b):
    """The share of pixels that visibly differ."""
    diff = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 12 else 0)
    return ImageStat.Stat(diff).mean[0] / 255


def is_light(locator):
    return ImageStat.Stat(shot(locator).convert("L")).median[0] > 128


def test_ac2_every_option_has_a_drawing(page, base):
    open_guide(page, base)
    for input_id, options in OPTIONS.items():
        for option in options:
            drawing = guide_drawing(page, input_id, option["id"])
            expect(drawing, f"{input_id}/{option['id']}").to_have_count(1)
            expect(drawing.get_by_test_id("ad").first).to_be_visible()


@pytest.mark.parametrize("input_id", SHOWN)
def test_ac3_no_two_drawings_of_an_input_look_the_same(page, base, input_id):
    open_guide(page, base)
    shots = {o["id"]: shot(guide_drawing(page, input_id, o["id"])) for o in OPTIONS[input_id]}
    assert len({s.size for s in shots.values()}) == 1, "drawings of one input have one size"
    for (a, left), (b, right) in itertools.combinations(shots.items(), 2):
        assert differing(left, right) >= 0.02, f"{a} and {b} look the same"


@pytest.mark.parametrize("option_id,light_brand,dark_brand",
                         [("follow", True, False), ("light", True, True), ("dark", False, False)])
def test_ac4_tone_shows_a_light_and_a_dark_brand(page, base, option_id, light_brand, dark_brand):
    open_guide(page, base)
    drawing = guide_drawing(page, "tone", option_id)
    expect(drawing).to_contain_text("Light brand")
    expect(drawing).to_contain_text("Dark brand")
    expect(drawing.get_by_test_id("ad")).to_have_count(2)
    assert is_light(drawing.locator('[data-testid="ad"][data-brand="light"]')) is light_brand
    assert is_light(drawing.locator('[data-testid="ad"][data-brand="dark"]')) is dark_brand


def test_task1_only_editorial_changes_the_font(page, base):
    open_guide(page, base)
    fonts = {(input_id, o["id"]): guide_drawing(page, input_id, o["id"]).get_by_test_id("headline").first.evaluate(
        "el => getComputedStyle(el).fontFamily") for input_id, options in OPTIONS.items() for o in options}
    editorial = fonts.pop(("look", "editorial"))
    assert len(set(fonts.values())) == 1
    assert editorial not in fonts.values()


def assert_links_on_five_inputs(page):
    for input_id in SHOWN:
        expect(t(page, f"input-{input_id}-examples")).to_have_text("See examples")
    expect(page.get_by_role("button", name="See examples")).to_have_count(5)


def test_ac5_see_examples_on_the_start_page_and_beside_the_rounds(page, base):
    open_builder(page, base)
    assert_links_on_five_inputs(page)
    t(page, "input-mood").select_option("calm")
    page.get_by_role("button", name="Create first draft").click()
    expect(t(page, "brief-form")).to_be_visible()
    assert_links_on_five_inputs(page)
    open_examples(page, "look")
    example(page, "geometric").click()
    expect(t(page, "input-look")).to_have_value("geometric")
    expect(t(page, "round")).to_have_count(1)  # choosing sends nothing


def test_ac6_choosing_in_the_popup_sets_the_input_and_the_request(page, base):
    open_builder(page, base)
    open_examples(page, "mood")
    expect(t(page, "examples-dialog").get_by_test_id("example")).to_have_count(8)
    expect(example(page, "futuristic")).to_contain_text("Futuristic")
    expect(example(page, "futuristic")).to_contain_text("Sleek and precise, like new technology")
    example(page, "futuristic").click()
    expect(t(page, "examples-dialog")).to_have_count(0)
    expect(t(page, "input-mood")).to_have_value("futuristic")
    page.get_by_text("See what the AI is asked").click()
    expect(t(page, "ai-request")).to_contain_text("Mood: futuristic")


def test_ac7_the_current_choice_is_marked_and_closing_changes_nothing(page, base):
    open_builder(page, base)
    open_examples(page, "mood")
    expect(t(page, "example-decide")).to_have_attribute("aria-current", "true")
    example(page, "warm").click()
    for close in (lambda: t(page, "examples-dialog").get_by_role("button", name="Close").click(),
                  lambda: page.keyboard.press("Escape"),
                  lambda: example(page, "warm").click()):
        open_examples(page, "mood")
        expect(t(page, "examples-dialog").locator('[aria-current="true"]')).to_have_count(1)
        expect(example(page, "warm")).to_have_attribute("aria-current", "true")
        close()
        expect(t(page, "examples-dialog")).to_have_count(0)
        expect(t(page, "input-mood")).to_have_value("warm")
    open_examples(page, "mood")
    t(page, "example-decide").click()
    expect(t(page, "input-mood")).to_have_value("")


def test_ac8_a_tag_stays_the_source_until_the_ai_decides(page, base):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "#aa7744").save(buf, "PNG")
    ref = httpx.post(base + "/api/references", files={"file": ("Tan.png", buf.getvalue(), "image/png")}).json()
    httpx.patch(f"{base}/api/references/{ref['id']}", json={"name": "Tan", "tags": ["calm"]})
    page.goto(base + "/builder")
    page.get_by_role("button", name="From a reference ad").click()
    t(page, "ref-card").get_by_text("Tan").click()
    expect(t(page, "input-mood-source")).to_contain_text("calm")
    open_examples(page, "mood")
    example(page, "calm").click()
    expect(t(page, "input-mood-source")).to_contain_text("calm")
    open_examples(page, "mood")
    t(page, "example-decide").click()
    expect(t(page, "input-mood")).to_have_value("")
    expect(t(page, "input-mood-source")).to_have_count(0)
    expect(t(page, "tag-removed")).to_contain_text("calm")


def test_task2_the_popup_works_with_the_keyboard(page, base):
    open_builder(page, base)
    link = t(page, "input-mood-examples")
    link.focus()
    page.keyboard.press("Enter")
    expect(t(page, "examples-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(t(page, "examples-dialog")).to_have_count(0)
    expect(link).to_be_focused()
    page.keyboard.press("Enter")
    expect(t(page, "examples-dialog")).to_be_visible()
    for _ in range(12):
        if page.evaluate("document.activeElement.dataset.option") == "moody":
            break
        page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(t(page, "input-mood")).to_have_value("moody")
    expect(link).to_be_focused()
    page.keyboard.press("Enter")
    t(page, "examples-dialog").get_by_role("button", name="Close").click()
    expect(link).to_be_focused()


def test_ac9_the_style_guide_shows_what_the_popups_show(page, base):
    open_builder(page, base)
    in_popup = {}
    for input_id in SHOWN:
        open_examples(page, input_id)
        in_popup[input_id] = t(page, "examples-dialog").get_by_test_id("example").evaluate_all(
            """els => els.map(e => [e.dataset.option, e.querySelector('[data-testid=example-name]').textContent,
                                   e.querySelector('[data-testid=example-help]').textContent,
                                   e.querySelector('[data-testid=drawing]').innerHTML])""")
        page.keyboard.press("Escape")
        expect(t(page, "examples-dialog")).to_have_count(0)
    open_guide(page, base)
    on_page = {input_id: section(page, input_id).get_by_test_id("example").evaluate_all(
        """els => els.map(e => [e.dataset.option, e.querySelector('[data-testid=example-name]').textContent,
                               e.querySelector('[data-testid=example-help]').textContent,
                               e.querySelector('[data-testid=drawing]').innerHTML])""") for input_id in SHOWN}
    assert on_page == in_popup
    assert sum(len(v) for v in on_page.values()) == 27
    for input_id, options in OPTIONS.items():
        assert [row[:3] for row in on_page[input_id]] == [[o["id"], o["label"], o["help"]] for o in options]


def test_ac10_the_popup_link_opens_the_matching_section_in_a_new_tab(page, base):
    open_builder(page, base)
    t(page, "input-mood").select_option("calm")
    page.get_by_label("Describe the design").fill("wallet ad")
    open_examples(page, "tone")
    with page.context.expect_page() as opened:
        t(page, "examples-guide").click()
    guide = opened.value
    expect(guide).to_have_url(base + "/style-guide#tone")
    expect(section(guide, "tone")).to_be_in_viewport()
    expect(t(page, "input-mood")).to_have_value("calm")
    expect(page.get_by_label("Describe the design")).to_have_value("wallet ad")


def test_task3_the_link_above_the_inputs_opens_a_new_tab(page, base):
    open_builder(page, base)
    with page.context.expect_page() as opened:
        t(page, "style-guide-link").click()
    expect(opened.value).to_have_url(base + "/style-guide")
    expect(t(page, "input-mood")).to_be_visible()


def test_ac11_both_say_the_ai_may_draw_it_differently(page, base):
    open_builder(page, base)
    open_examples(page, "light")
    expect(t(page, "examples-dialog")).to_contain_text(MAY_DIFFER)
    open_guide(page, base)
    expect(page.locator("main")).to_contain_text(MAY_DIFFER)


def test_task3_the_style_guide_is_read_only_and_says_choices_combine(page, base):
    open_guide(page, base)
    expect(page.locator("main")).to_contain_text("combine")
    expect(page.locator("main").locator("select, input, textarea, button")).to_have_count(0)
    assert [h.strip() for h in t(page, "guide-section").locator("h2").all_text_contents()] == [
        "Mood", "Look", "Background", "Light", "Tone"]
