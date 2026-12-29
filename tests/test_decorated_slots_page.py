"""Acceptance test (Playwright): dragging a badge moves its fill and label with the text.

Improvement: docs/improvements/2026-12-29-buttons-move-as-one.md (AC3).
"""

import io

import httpx
from PIL import Image, ImageColor
from playwright.sync_api import sync_playwright

from marketing_automations.builder import colors
from tests.fakes import post_template
from tests.test_decorated_slots import badge_answer

HIDE_HANDLES = "[data-testid^=overlay-], [data-testid^=handle-], [data-testid=guide-line] { visibility: hidden !important }"


def _count(shot: Image.Image, box: dict, colour: str) -> int:
    """Pixels of this colour inside the box, give or take the preview's scaling."""
    want = ImageColor.getrgb(colour)
    area = shot.crop((round(box["x"]), round(box["y"]), round(box["x"] + box["width"]), round(box["y"] + box["height"])))
    return sum(n for n, px in area.getcolors(area.width * area.height) if all(abs(a - b) <= 3 for a, b in zip(px, want)))


def _shot(page) -> Image.Image:
    return Image.open(io.BytesIO(page.screenshot(style=HIDE_HANDLES))).convert("RGB")


def drag_the_badge(live_server, answer) -> dict:
    """Drag the promo code in the builder. Counts of fill and label pixels: before, left behind, and after."""
    base = live_server(answer)
    tid = post_template(httpx.Client(base_url=base, timeout=60), prompt="x").json()["template"]["id"]
    palette = colors.preset("light").colors
    paint = {"fill": palette["primary"], "label": palette["accent"]}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1500, "height": 1300}).new_page()
        page.goto(f"{base}/builder#/t/{tid}")
        overlay = page.get_by_test_id("overlay-promo_code")
        overlay.click()
        old, before = overlay.bounding_box(), _shot(page)
        x, y = old["x"] + old["width"] / 2, old["y"] + old["height"] / 2
        dx = old["width"] + 10  # clear of the old place
        page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + dx / 2, y); page.mouse.move(x + dx, y); page.mouse.up()
        page.wait_for_timeout(1300)  # the drag is committed and the preview reloaded
        new, after = overlay.bounding_box(), _shot(page)
        browser.close()
    assert new["x"] >= old["x"] + old["width"]
    return {part: (_count(before, old, c), _count(after, old, c), _count(after, new, c)) for part, c in paint.items()}


# AC3
def test_dragging_the_badge_moves_its_fill_and_label(live_server):
    for part, (before, left_behind, after) in drag_the_badge(live_server, badge_answer()).items():
        assert before > 500, part
        assert left_behind == 0, part
        assert abs(after - before) < 0.05 * before, part
