"""Acceptance tests (Playwright): the Generate page in a real browser.

Elements are found by data-testid, so the page's look can change without breaking these.
"""

import io

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from marketing_automations.rendering.renderer import Renderer
from tests.fakes import review_answer

LONG_HOOK = "one two three four five six seven eight nine ten"


def _open(p, base, **ctx):
    browser = p.chromium.launch()
    page = browser.new_context(**ctx).new_page()
    page.goto(base + "/")
    page.get_by_test_id("brand-select").select_option("pinespin")
    page.get_by_test_id("template-select").select_option("minimal_product")
    return browser, page


def _preview_text(page):
    return page.frame_locator("[data-testid=preview-frame]").locator("body").inner_text()


# Criterion 1: the preview shows the creative and updates as the owner edits any field.
def test_preview_updates_as_the_owner_types(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser, page = _open(p, base)
        page.get_by_test_id("field-headline").fill("Warm wallet")
        page.wait_for_function(
            "document.querySelector('[data-testid=preview-frame]').srcdoc.includes('Warm wallet')")
        page.get_by_test_id("field-headline").fill("Cold wallet")
        page.wait_for_function(
            "document.querySelector('[data-testid=preview-frame]').srcdoc.includes('Cold wallet')")
        assert "Cold wallet" in _preview_text(page)
        browser.close()


# Criterion 2: outside Chrome/Edge the page notes that the preview may differ slightly.
def test_note_is_shown_outside_chromium_only(live_server):
    base = live_server()
    firefox = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.0; rv:130.0) Gecko/20100101 Firefox/130.0"
    with sync_playwright() as p:
        browser, page = _open(p, base, user_agent=firefox)
        assert page.get_by_test_id("browser-note").is_visible()
        browser.close()
        browser, page = _open(p, base)
        assert page.get_by_test_id("browser-note").count() == 0
        browser.close()


# Criterion 3: warnings name field, limit and excess, and generating is still possible.
def test_over_limit_warns_but_does_not_block(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser, page = _open(p, base)
        page.get_by_test_id("field-headline").fill(LONG_HOOK)
        warning = page.get_by_test_id("warning-headline")
        assert "10 words" in warning.inner_text() and "limit 7" in warning.inner_text() and "+3" in warning.inner_text()
        assert page.get_by_test_id("generate-button").is_enabled()
        browser.close()


# Criterion 4: changing a limit on the settings screen changes the warnings.
def test_settings_screen_changes_the_warnings(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser, page = _open(p, base)
        page.get_by_test_id("field-headline").fill("one two three four")
        assert page.get_by_test_id("warning-headline").count() == 0
        page.goto(base + "/settings")
        page.get_by_test_id("limit-hook_max_words").fill("3")
        page.get_by_test_id("save-limits").click()
        page.get_by_test_id("limits-saved").wait_for()
        page.goto(base + "/")
        page.get_by_test_id("brand-select").select_option("pinespin")
        page.get_by_test_id("template-select").select_option("minimal_product")
        page.get_by_test_id("field-headline").fill("one two three four")
        assert "+1" in page.get_by_test_id("warning-headline").inner_text()
        browser.close()


# Criteria 5 and 6: critique, apply, undo and redo (keyboard) and reload, all in the page.
def test_critique_apply_undo_redo_and_reload(live_server):
    base = live_server(review_answer(hook=[("headline", "Roast, reborn")]))
    with sync_playwright() as p:
        browser, page = _open(p, base)
        page.get_by_test_id("field-headline").fill("Fresh roast")
        page.get_by_test_id("field-cta").fill("Shop now")
        page.get_by_test_id("critique-button").click()
        page.get_by_test_id("critique-cost").wait_for()
        assert page.get_by_test_id("verdict").count() == 5

        page.get_by_test_id("apply-hook.0").click()
        page.wait_for_function("document.querySelector('[data-testid=field-headline]').value === 'Roast, reborn'")

        page.reload()
        page.get_by_test_id("undo-button").click()
        page.wait_for_function("document.querySelector('[data-testid=field-headline]').value === 'Fresh roast'")
        page.get_by_test_id("redo-button").click()
        page.wait_for_function("document.querySelector('[data-testid=field-headline]').value === 'Roast, reborn'")

        # shortcut with focus outside any text field
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("Control+z")
        page.wait_for_function("document.querySelector('[data-testid=field-headline]').value === 'Fresh roast'")
        browser.close()


# Criterion 7: reloading mid-edit loses nothing; the draft is in Continue.
def test_reload_mid_edit_keeps_the_draft_in_continue(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser, page = _open(p, base)
        page.get_by_test_id("field-headline").fill("Typed before reload")
        page.get_by_test_id("field-headline").blur()
        page.wait_for_timeout(1200)  # the 1 s typing save
        page.reload()
        page.get_by_test_id("continue-item").first.click()
        assert page.get_by_test_id("field-headline").input_value() == "Typed before reload"
        browser.close()


# Criterion 2: the generated image is identical to the last preview shown in Chrome or Edge.
def test_generated_image_matches_the_preview(client, settings, product_png, tmp_path):
    values = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}
    draft = client.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": values}).json()
    client.post(f"/api/creatives/{draft['id']}/product-image", files={"product_image": ("p.png", product_png, "image/png")})
    html = client.post(f"/api/creatives/{draft['id']}/preview", json={"values": values}).text
    run = client.post(f"/api/creatives/{draft['id']}/generate").json()

    page_file = tmp_path / "preview.html"
    page_file.write_text(html, encoding="utf-8")
    shot = tmp_path / "preview.png"
    with Renderer() as r:
        r.render(page_file, shot, (1080, 1350))
    generated = settings.runs_dir / run["id"] / "variation_1.png"
    a, b = Image.open(shot).convert("RGB"), Image.open(generated).convert("RGB")
    assert a.size == b.size
    assert ImageChops.difference(a, b).getbbox() is None  # exact; relax only with a recorded tolerance
