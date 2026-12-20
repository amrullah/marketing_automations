"""Brand copies on the Generate page (Playwright). Elements are found by data-testid."""

from playwright.sync_api import sync_playwright

BASE = "minimal_product"


def _brand_copy(base_url_client, brand="pinespin"):
    r = base_url_client.post(f"/api/builder/templates/{BASE}/copy", json={"brand_id": brand, "name": "Wallet – Pinespin"})
    assert r.status_code == 201, r.text
    tid = r.json()["template"]["id"]
    assert base_url_client.post(f"/api/builder/templates/{tid}/save", json={}).status_code == 200
    return tid


def test_generate_page_shows_copy_group_first_with_marker(live_server):
    import httpx
    base = live_server()
    with httpx.Client(base_url=base, timeout=120) as c:
        tid = _brand_copy(c)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()
        page.goto(base + "/")
        page.get_by_test_id("brand-select").select_option("pinespin")
        page.wait_for_function(f"document.querySelector('[data-testid=template-select] option[value=\"{tid}\"]')")
        values = page.get_by_test_id("template-select").locator("option").evaluate_all("o => o.map(x => x.value)")
        assert values.index(tid) < values.index(BASE)
        label = page.get_by_test_id("template-select").locator(f'option[value="{tid}"]').inner_text()
        assert "Copy" in label
        assert page.locator("optgroup").first.get_attribute("label").lower().endswith("copies")
        browser.close()


def test_generate_make_copy_opens_editor(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()
        page.goto(base + "/")
        page.get_by_test_id("brand-select").select_option("pinespin")
        page.get_by_test_id("template-select").select_option(BASE)
        page.get_by_test_id("make-copy").click()
        page.get_by_test_id("copy-name").fill("Wallet – Pinespin")
        page.get_by_test_id("copy-confirm").click()
        page.wait_for_url("**/builder#/t/*")
        assert BASE not in page.url.split("#/t/")[1]  # a new template, not the base
        browser.close()
