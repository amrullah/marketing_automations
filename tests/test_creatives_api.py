"""Acceptance tests (API): the Generate draft lifecycle, preview and generation.

Through TestClient with no real AI. Each test names the spec criterion it proves.
"""

from tests.fakes import FakeBackend

VALUES = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}


def _new_draft(client, values=VALUES):
    r = client.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": values})
    assert r.status_code == 201, r.text
    return r.json()


def _draft_with_image(client, png, values=VALUES):
    draft = _new_draft(client, values)
    r = client.post(
        f"/api/creatives/{draft['id']}/product-image",
        files={"product_image": ("p.png", png, "image/png")},
    )
    assert r.status_code == 200, r.text
    return r.json()


# Criterion 1: the preview shows the creative as typed.
def test_preview_shows_the_copy_as_typed(client):
    draft = _new_draft(client)
    r = client.post(f"/api/creatives/{draft['id']}/preview", json={"values": {**VALUES, "headline": "Warm wallet"}})
    assert r.status_code == 200, r.text
    assert "Warm wallet" in r.text
    assert "Fresh roast" not in r.text


# Criterion 1 (before any draft exists): the preview shows once a brand and a template are chosen.
def test_preview_works_before_a_draft_exists_and_with_nothing_typed(client):
    body = {"brand": "pinespin", "template_id": "minimal_product"}
    r = client.post("/api/creatives/preview", json={**body, "values": {"headline": "Warm wallet"}})
    assert r.status_code == 200 and "Warm wallet" in r.text
    assert client.post("/api/creatives/preview", json={**body, "values": {}}).status_code == 200
    assert client.post("/api/creatives/preview", json={**body, "template_id": "nope", "values": {}}).status_code == 404


# Criterion 3: over-limit copy is never blocked; only the owner's warning shows it.
def test_over_limit_copy_still_generates(client, product_png):
    values = {
        "headline": "Ten words in a headline that runs well over the limit",
        "cta": "Shop the new range",
        "offer": "",
    }
    draft = _draft_with_image(client, product_png, values)
    r = client.post(f"/api/creatives/{draft['id']}/generate")
    assert r.status_code == 201, r.text


# Criterion 8: a generated creative is read-only; Edit a copy starts a new draft with the same values.
def test_generated_draft_is_read_only_and_copy_keeps_the_values(client, product_png):
    draft = _draft_with_image(client, product_png)
    gen = client.post(f"/api/creatives/{draft['id']}/generate")
    assert gen.status_code == 201, gen.text

    assert client.get(f"/api/creatives/{draft['id']}").json()["status"] == "generated"
    edit = client.post(f"/api/creatives/{draft['id']}/revisions", json={"values": {**VALUES, "cta": "Buy"}})
    assert edit.status_code == 409

    copy = client.post(f"/api/creatives/{draft['id']}/copy")
    assert copy.status_code == 201, copy.text
    body = copy.json()
    assert body["status"] == "open"
    assert body["copied_from_id"] == draft["id"]
    assert body["head"]["values"] == VALUES


# Criterion 10: generating without ever using the review still works.
def test_generate_without_any_review_still_works(client, product_png):
    draft = _draft_with_image(client, product_png)
    r = client.post(f"/api/creatives/{draft['id']}/generate")
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["status"] == "passed"
    assert run["creative_revision_id"] == draft["head"]["id"]
    assert len(run["variations"]) == 1


def test_fake_backend_is_not_needed_without_a_review(settings):
    # Guard: the draft lifecycle makes no AI calls, so a backend with no answers is fine.
    from fastapi.testclient import TestClient

    from marketing_automations.api.app import create_app

    client = TestClient(create_app(settings, backend=FakeBackend()))
    assert _new_draft(client)["status"] == "open"
