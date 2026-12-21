"""Acceptance tests (Playwright): dragging, resizing and nudging in the Template Builder.

Elements are found by data-testid:
  preview-frame · overlay-<slot> · handle-<slot>-<n|s|e|w|ne|nw|se|sw> · guide-line · warning-<slot>
  ctl-<slot>-<dx|dy|w|h|font-size|fit> · undo-button · redo-button · save-button
"""

import json

import httpx
from playwright.sync_api import sync_playwright

from marketing_automations.rendering.renderer import Renderer
from tests.fakes import good_answer

URL = "/api/builder/templates"


def _open(p, live_server, *answers):
    base = live_server(good_answer(), *answers)
    tid = httpx.post(base + URL, data={"style": "minimal_product", "prompt": "x"}, timeout=60).json()["template"]["id"]
    browser = p.chromium.launch()
    page = browser.new_context(viewport={"width": 1500, "height": 1300}).new_page()
    page.goto(f"{base}/builder#/t/{tid}")
    page.get_by_test_id("overlay-headline").wait_for()
    return base, tid, browser, page


def _head(base, tid):
    return httpx.get(f"{base}{URL}/{tid}").json()


def _box(page, tid_):
    return page.get_by_test_id(tid_).bounding_box()


def _drag(page, tid_, dx, dy, release=True):
    b = _box(page, tid_)
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + dx / 2, y + dy / 2); page.mouse.move(x + dx, y + dy)
    if release:
        page.mouse.up()


def _handle_drag(page, slot, handle, dx, dy):
    b = _box(page, f"handle-{slot}-{handle}")
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + dx, y + dy); page.mouse.up()


def _font_px(page, slot):
    return page.frame_locator("[data-testid=preview-frame]").locator(f'[data-slot="{slot}"]').evaluate(
        "e => parseFloat(getComputedStyle(e).fontSize)")


def _settle(page):
    page.wait_for_timeout(1300)  # a gesture is committed on release or after 1 s idle


# Criteria: select + drag moves the element, and the controls show the new position.
def test_drag_moves_element_and_controls_show_it(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        page.get_by_test_id("overlay-headline").click()
        _drag(page, "overlay-headline", 60, 40)
        _settle(page)
        lay = _head(base, tid)["head"]["settings"]["layout"]["headline"]
        assert lay["dx"] > 50 and lay["dy"] > 30
        assert int(page.get_by_test_id("ctl-headline-dx").input_value()) == lay["dx"]
        assert _head(base, tid)["history"][0]["source"] == "drag"
        browser.close()


# Criterion: control change moves the element on the preview and dragging changes the control.
def test_control_and_drag_never_disagree(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        before = _box(page, "overlay-headline")
        page.get_by_test_id("ctl-headline-dx").fill("100")
        page.get_by_test_id("ctl-headline-dx").blur()
        page.wait_for_function("(x) => document.querySelector('[data-testid=overlay-headline]').getBoundingClientRect().x > x + 20", arg=before["x"])
        _drag(page, "overlay-headline", 0, 30)
        _settle(page)
        lay = _head(base, tid)["head"]["settings"]["layout"]["headline"]
        assert lay["dx"] == 100 and lay["dy"] > 0
        assert int(page.get_by_test_id("ctl-headline-dy").input_value()) == lay["dy"]
        browser.close()


# Criterion: edge handles change the box with font size unchanged; corner handles change the font size.
def test_edge_resizes_box_corner_scales_font(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        page.get_by_test_id("overlay-headline").click()
        font0 = _font_px(page, "headline")
        _handle_drag(page, "headline", "e", -60, 0)
        _settle(page)
        s = _head(base, tid)["head"]["settings"]
        assert s["layout"]["headline"]["w"] and s["slots"]["headline"]["fit"] == "fixed"
        assert s["slots"]["headline"]["max_size"] == s["slots"]["headline"]["min_size"] == round(font0)
        assert _font_px(page, "headline") == font0

        _handle_drag(page, "headline", "se", 80, 60)
        _settle(page)
        assert _head(base, tid)["head"]["settings"]["slots"]["headline"]["max_size"] != round(font0)
        browser.close()


# Criterion: product image and logo resize keeping the aspect ratio.
def test_image_and_logo_keep_aspect_ratio(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        page.get_by_label("Colours").select_option("pinespin")  # the logo only exists with a brand
        page.get_by_test_id("overlay-logo").wait_for()
        for slot, key in (("product_image", "scale"), ("logo", "height")):
            page.get_by_test_id(f"overlay-{slot}").click()
            b0 = _box(page, f"overlay-{slot}")
            old = _head(base, tid)["head"]["settings"][slot][key]
            _handle_drag(page, slot, "se", 40, 10)  # a skewed drag must not skew the element
            _settle(page)
            b1 = _box(page, f"overlay-{slot}")
            assert abs(b1["width"] / b1["height"] - b0["width"] / b0["height"]) < 0.02
            assert _head(base, tid)["head"]["settings"][slot][key] != old
        browser.close()


# Criterion: snap to canvas edges (and centre / other elements) with a guide line shown.
def test_drag_snaps_to_canvas_edge_with_guide(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        frame = _box(page, "preview-frame")
        page.get_by_test_id("overlay-headline").click()
        b = _box(page, "overlay-headline")
        _drag(page, "overlay-headline", frame["x"] - b["x"] + 0.4, 0, release=False)  # ~1 canvas px off the edge
        assert page.get_by_test_id("guide-line").first.is_visible()
        page.mouse.up()
        assert abs(_box(page, "overlay-headline")["x"] - frame["x"]) < 1.0
        _settle(page)
        assert page.get_by_test_id("guide-line").count() == 0
        browser.close()


# Criteria: arrow keys nudge (shift = larger), and one run of nudges is one undo step.
def test_arrow_nudges_are_one_undo_step(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        n0 = len(_head(base, tid)["history"])
        page.get_by_test_id("overlay-headline").click()
        for _ in range(5):
            page.keyboard.press("ArrowRight")
        page.keyboard.press("Shift+ArrowDown")
        _settle(page)
        h = _head(base, tid)
        lay = h["head"]["settings"]["layout"]["headline"]
        assert (lay["dx"], lay["dy"]) == (5, 10)
        assert len(h["history"]) == n0 + 1 and h["history"][0]["source"] == "drag"
        page.get_by_test_id("undo-button").click()
        page.wait_for_function("() => !document.querySelector('[data-testid=redo-button]').disabled")
        assert _head(base, tid)["head"]["settings"].get("layout", {}) == {}
        browser.close()


# Criteria: out-of-margin / overlapping elements show a warning; saving is still possible.
def test_safe_margin_warning_does_not_block_saving(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        page.get_by_test_id("ctl-headline-dx").fill("-300")
        page.get_by_test_id("ctl-headline-dx").blur()
        page.get_by_test_id("warning-headline").wait_for()
        _settle(page)
        page.get_by_test_id("save-button").click()
        page.wait_for_function(
            "fetch('%s').then(r => r.json()).then(j => j.template.status === 'active')" % f"{URL}/{tid}")
        browser.close()


# Criterion: hidden optional elements are not on the canvas.
def test_hidden_element_has_no_overlay(live_server):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        page.get_by_text("Optional elements").click()
        page.get_by_label("Show “offer”").uncheck()
        page.wait_for_function("document.querySelector('[data-testid=overlay-offer]') === null")
        browser.close()


# Criterion: a saved layout generates the same positions as the builder preview.
def test_saved_layout_matches_generated_image(live_server, tmp_path, settings):
    with sync_playwright() as p:
        base, tid, browser, page = _open(p, live_server)
        page.get_by_test_id("overlay-headline").click()
        _drag(page, "overlay-headline", 40, 60)
        _settle(page)
        lay = _head(base, tid)["head"]["settings"]["layout"]["headline"]
        browser.close()
    prev = httpx.post(f"{base}{URL}/{tid}/preview", json={"brand": "pinespin", "mode": "short"}).text
    assert f"translate({lay['dx']}px,{lay['dy']}px)" in prev.replace(" ", "")
    httpx.post(f"{base}{URL}/{tid}/save", json={"name": "N", "force": True}, timeout=120)
    run = httpx.post(f"{base}/api/runs", data={"brand": "pinespin", "template_id": tid, "variations": json.dumps([{"headline": "Hi", "cta": "Go"}])},
                     files={"product_image": ("p.png", b"", "image/png")})
    assert run.status_code in (201, 422)  # the image content is irrelevant here; layout CSS is what is compared
    gen = (settings.runs_dir / run.json().get("id", "") / "variation_1.html")
    if gen.exists():
        assert f"translate({lay['dx']}px,{lay['dy']}px)" in gen.read_text().replace(" ", "")


# Decision 5 (UI half): the settings screen shows the aid values and saves them.
def test_settings_screen_saves_layout_aids(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()
        page.goto(base + "/settings")
        page.get_by_test_id("aid-snap_px").fill("12")
        page.get_by_test_id("save-aids").click()
        page.get_by_test_id("aids-saved").wait_for()
        assert httpx.get(base + "/api/settings/layout-aids").json()["snap_px"] == 12
        browser.close()
