"""Request validation paths. None of these reach the browser."""

import json

GOOD = [{"headline": "Hello", "offer": "", "cta": "Shop Now"}]


def _post(client, png, variations=GOOD, client_id="wineskin", filename="p.png", data=None):
    return client.post(
        "/api/runs",
        data={"client": client_id, "variations": json.dumps(variations)},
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
