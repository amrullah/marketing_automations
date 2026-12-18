"""Request validation paths. None of these reach the browser."""

import json

GOOD = [{"headline": "Hello", "offer": "", "cta": "Shop Now"}]


def _post(client, png, variations=GOOD, client_id="pinespin", filename="p.png", data=None, template_id="minimal_product"):
    return client.post(
        "/api/runs",
        data={"brand": client_id, "template_id": template_id, "variations": json.dumps(variations)},
        files={"product_image": (filename, data if data is not None else png, "image/png")},
    )


def test_empty_headline_rejected(client, product_png):
    r = _post(client, product_png, [{"headline": "  ", "cta": "Go"}])
    assert r.status_code == 422


def test_headline_too_long_rejected(client, product_png):
    r = _post(client, product_png, [{"headline": "x" * 81, "cta": "Go"}])
    assert r.status_code == 422


def test_too_many_variations(client, product_png):
    r = _post(client, product_png, GOOD * 4)
    assert r.status_code == 422


def test_two_variations_rejected_one_per_draft(client, product_png):
    # ADR 0005 #9: a run takes exactly one variation.
    r = _post(client, product_png, GOOD * 2)
    assert r.status_code == 422


def test_no_variations(client, product_png):
    assert _post(client, product_png, []).status_code == 422


def test_malformed_json(client, product_png):
    r = client.post(
        "/api/runs",
        data={"variations": "not json"},
        files={"product_image": ("p.png", product_png, "image/png")},
    )
    assert r.status_code == 422


def test_not_an_image(client, product_png):
    r = _post(client, product_png, data=b"definitely not an image")
    assert r.status_code == 422


def test_unknown_client(client, product_png):
    assert _post(client, product_png, client_id="nope").status_code == 404


def test_path_traversal_client_id(client, product_png):
    assert _post(client, product_png, client_id="../clients").status_code == 404


def test_get_missing_run(client):
    assert client.get("/api/runs/does-not-exist").status_code == 404


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Creative Generator" in r.text


def test_unknown_template(client, product_png):
    assert _post(client, product_png, template_id="nope").status_code == 404


def test_field_not_in_template_rejected(client, product_png):
    r = _post(client, product_png, [{"headline": "H", "cta": "Go", "testimonial": "x"}])
    assert r.status_code == 422


def test_missing_product_image_rejected(client):
    r = client.post("/api/runs", data={"variations": json.dumps(GOOD)})
    assert r.status_code == 422


def test_templates_and_brands_listed(client):
    tpls = client.get("/api/templates").json()
    assert [t["id"] for t in tpls] == ["minimal_product"]
    assert {f["key"]: f["max_chars"] for f in tpls[0]["fields"]}["cta"] == 24
    assert "pinespin" in [b["id"] for b in client.get("/api/brands").json()]


def test_media_never_exposes_database_or_traversal(client, settings):
    assert client.get("/media/runs.db").status_code == 404
    assert client.get("/media/runs/../runs.db").status_code == 404
    assert client.get("/media/%2e%2e/etc/passwd").status_code == 404
