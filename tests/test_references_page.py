"""Acceptance tests (Playwright): the References page and the Template Builder picker (ADR 0007).

Elements are found by data-testid:
  ref-upload-input · ref-upload-results · ref-card · ref-panel · ref-name-input · ref-templates
  ref-picker · ref-new-file · ref-new-name · ref-new-add · ref-chosen
"""

import io

import httpx
from PIL import Image
from playwright.sync_api import sync_playwright

from tests.fakes import good_answer


def img(color, name):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "PNG")
    return {"name": name, "mimeType": "image/png", "buffer": buf.getvalue()}


def test_batch_upload_shows_a_result_per_file_and_a_bad_one_does_not_stop_the_rest(live_server):
    base = live_server()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()
        page.goto(base + "/references")
        bad = {"name": "broken.png", "mimeType": "image/png", "buffer": b"not an image"}
        page.get_by_test_id("ref-upload-input").set_input_files([img("#aa0000", "red.png"), bad, img("#0000aa", "blue.png")])
        page.get_by_test_id("cleanup-skip-all").click()
        results = page.get_by_test_id("ref-upload-results")
        results.get_by_text("red.png — Added").wait_for()
        results.get_by_text("blue.png — Added").wait_for()
        assert "broken.png" in results.inner_text() and "not a readable image" in results.inner_text()
        assert page.get_by_test_id("ref-card").count() == 2
        browser.close()


def test_rename_a_reference_and_pick_it_in_the_builder(live_server):
    base = live_server(good_answer())
    httpx.post(base + "/api/references", files={"file": ("tech.png", img("#223344", "x")["buffer"], "image/png")})
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1400, "height": 1000}).new_page()
        page.goto(base + "/references")
        page.get_by_test_id("ref-card").click()
        page.get_by_test_id("ref-name-input").fill("Tech ad")
        page.get_by_role("button", name="Save details").click()
        page.get_by_text("Saved", exact=True).wait_for()
        page.goto(base + "/builder")
        page.get_by_role("button", name="From a reference ad").click()
        page.get_by_test_id("ref-card").get_by_text("Tech ad").click()
        page.get_by_test_id("ref-chosen").get_by_text("Using “Tech ad”").wait_for()
        page.get_by_role("button", name="Create first draft").click()
        page.get_by_role("button", name="Keep this one").click()
        page.wait_for_url("**/builder#/t/*", timeout=60000)
        tid = page.url.rsplit("/", 1)[-1]
        ref = httpx.get(base + "/api/references").json()[0]
        assert httpx.get(f"{base}/api/builder/templates/{tid}").json()["template"]["reference_id"] == ref["id"]
        browser.close()


def test_uploading_in_the_builder_requires_a_name_and_adds_to_the_library(live_server):
    base = live_server(good_answer())
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()
        page.goto(base + "/builder")
        page.get_by_role("button", name="From a reference ad").click()
        page.get_by_test_id("ref-new-file").set_input_files(img("#445566", "found-it.png"))
        page.get_by_test_id("cleanup-use").click()
        page.get_by_test_id("ref-new-name").fill("")
        page.get_by_test_id("ref-new-add").click()
        page.get_by_text("Give the reference a name.").wait_for()
        page.get_by_test_id("ref-new-name").fill("Found it")
        page.get_by_test_id("ref-new-add").click()
        page.get_by_test_id("ref-chosen").get_by_text("Using “Found it”").wait_for()
        assert [r["name"] for r in httpx.get(base + "/api/references").json()] == ["Found it"]
        browser.close()
