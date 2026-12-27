"""Brand kit API (ADR 0003 #8-#12) with the fake AI client. No live AI calls."""

import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from marketing_automations.ai.backend import AIResult, UsagePart
from marketing_automations.api.app import create_app
from marketing_automations.costs.pricing import Usage
from tests.fakes import FakeBackend

LOGO = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 20"><script>alert(1)</script>'
        b'<text x="0" y="16">ACME</text></svg>')


def reference_png() -> bytes:
    im = Image.new("RGB", (1200, 900), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1200, 150), fill="#0F7C80")
    d.rectangle((100, 600, 500, 700), fill="#F2C14E")
    for y in range(250, 500, 40):
        d.rectangle((100, y, 1000, y + 16), fill="#1B1B1F")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def fonts_answer(heading=("playfair-display",), body=("inter",)) -> dict:
    return {"heading": [{"font_id": f, "why": "High-contrast serif."} for f in heading],
            "body": [{"font_id": f, "why": "Clean sans."} for f in body], "notes": "Elegant serif headlines."}


def make_client(settings, *answers, **kw):
    backend = FakeBackend(*answers, model="claude-sonnet-5-5", **kw)
    return TestClient(create_app(settings, backend=backend)), backend


def new_brand(c, name="Acme Coffee", image=True) -> dict:
    files = {"reference": ("ref.png", reference_png(), "image/png")} if image else None
    r = c.post("/api/brands", data={"name": name}, files=files)
    assert r.status_code == 201, r.text
    return r.json()


def finish(c, bid, ref, **over) -> dict:
    logo = c.post(f"/api/brands/{bid}/logo", files={"file": ("logo.svg", LOGO, "image/svg+xml")}).json()
    colors = {k: v["hex"] for k, v in ref["extraction"]["roles"].items()} if ref else {
        "primary": "#0F7C80", "secondary": "#E4ECF5", "accent": "#F2C14E", "background": "#FFFFFF", "text": "#1B1B1F"}
    body = {"colors": {**colors, "overrides": {}}, "fonts": {"heading": None, "body": None}, "logo_uri": logo["uri"],
            "reference_uri": ref["uri"] if ref else None, **over}
    r = c.post(f"/api/brands/{bid}/save", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_full_flow_create_extract_save_preview_restore(settings):
    c, _ = make_client(settings)
    out = new_brand(c)
    bid, ref = out["brand"]["id"], out["reference"]
    assert bid == "acme-coffee" and out["brand"]["status"] == "draft"
    assert ref["uri"].startswith("brands/acme-coffee/reference-") and c.get(ref["url"]).status_code == 200
    roles = ref["extraction"]["roles"]
    assert roles["primary"]["hex"] == "#0F7C80" and roles["background"]["hex"] == "#FFFFFF"

    # drafts are hidden from generation and the builder preview, listed as unfinished
    assert bid not in [b["id"] for b in c.get("/api/brands").json()]
    assert bid not in [b["id"] for b in c.get("/api/builder/meta").json()["brands"]]
    assert {b["id"]: b["status"] for b in c.get("/api/brands/all").json()}[bid] == "draft"

    # crop re-runs extraction on that region only
    ex = c.post(f"/api/brands/{bid}/extract", json={"reference_uri": ref["uri"], "crop": [0, 0.6, 1, 0.8]}).json()
    assert ex["crop"] == [0, 0.6, 1, 0.8] and ex["roles"]["primary"]["hex"] == "#F2C14E"

    # the logo is sanitised, and the user is told what was removed
    logo = c.post(f"/api/brands/{bid}/logo", files={"file": ("logo.svg", LOGO, "image/svg+xml")}).json()
    assert logo["removed"] == ["script"]
    served = c.get(logo["url"])
    assert b"script" not in served.content and "default-src 'none'" in served.headers["content-security-policy"]

    colors = {k: v["hex"] for k, v in roles.items()}
    # derived colours are worked out by the server; overriding one turns "auto" off
    rc = c.post("/api/brands/resolve-colors", json={"colors": {**colors, "overrides": {"surface": "#EEEEEE"}}}).json()
    assert rc["colors"]["surface"] == "#EEEEEE" and rc["auto"]["surface"] is False and rc["auto"]["on_primary"] is True

    # live preview of a saved template with the unsaved values
    prev = c.post("/api/brands/preview", json={"template_id": "minimal_product", "brand": {
        "colors": {**colors, "overrides": {}}, "fonts": {"heading": "playfair-display"}, "logo_uri": logo["uri"]}})
    assert prev.status_code == 200 and "#0F7C80" in prev.text and "Playfair Display" in prev.text
    assert 'data-slot="logo"' in prev.text and "data:image/svg+xml" in prev.text

    # saving needs a logo
    r = c.post(f"/api/brands/{bid}/save", json={"colors": {**colors, "overrides": {}}})
    assert r.status_code == 422 and "logo" in r.json()["detail"]

    st = c.post(f"/api/brands/{bid}/save", json={
        "colors": {**colors, "overrides": {}}, "fonts": {"heading": "playfair-display", "body": None},
        "logo_uri": logo["uri"], "reference_uri": ref["uri"], "crop": [0, 0, 1, 0.5], "font_crop": [0, 0.2, 1, 0.6],
        "note": "first version"}).json()
    cur = st["current"]
    assert st["brand"]["status"] == "active" and cur["source"] == "create" and cur["note"] == "first version"
    assert cur["extraction"]["extractor_version"] == 1 and cur["crop"] == [0, 0, 1, 0.5]
    assert cur["font_crop"] == [0, 0.2, 1, 0.6] and cur["fonts"]["heading"] == "playfair-display"
    assert bid in [b["id"] for b in c.get("/api/brands").json()]
    assert bid in [b["id"] for b in c.get("/api/builder/meta").json()["brands"]]

    # the builder preview uses the current revision
    builder_prev = c.post("/api/builder/templates/minimal_product/preview", json={"brand": bid})
    assert builder_prev.status_code == 200 and "#0F7C80" in builder_prev.text

    # edit then restore: history is never rewritten
    first = cur["id"]
    st = c.post(f"/api/brands/{bid}/save", json={**{
        "colors": {**colors, "primary": "#000000", "overrides": {}}, "logo_uri": logo["uri"]}}).json()
    assert st["current"]["source"] == "edit" and st["current"]["reference_uri"] is None
    st = c.post(f"/api/brands/{bid}/restore", json={"revision_id": first}).json()
    assert st["current"]["source"] == "restore" and st["current"]["colors"]["primary"] == "#0F7C80"
    assert [h["source"] for h in st["history"]] == ["restore", "edit", "create"]

    # rename keeps the id; export contains the current revision
    assert c.post(f"/api/brands/{bid}/rename", json={"name": "Acme Coffee Co"}).json()["id"] == bid
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/brands/{bid}/export").content))
    assert json.loads(z.read("brand.json"))["name"] == "Acme Coffee Co" and "logo.svg" in z.namelist()
    assert any(n.startswith("reference.") for n in z.namelist())

    # retire hides it from generation; nothing is deleted
    c.post(f"/api/brands/{bid}/retire")
    assert bid not in [b["id"] for b in c.get("/api/brands").json()]
    assert c.get(f"/api/brands/{bid}").json()["current"]["id"]


def test_new_reference_on_saved_brand_does_not_change_values(settings):
    c, _ = make_client(settings)
    st = c.get("/api/brands/pinespin").json()
    r = c.post("/api/brands/pinespin/reference", files={"file": ("r.png", reference_png(), "image/png")})
    assert r.status_code == 200 and r.json()["extraction"]["roles"]["primary"]["hex"] == "#0F7C80"
    assert c.get("/api/brands/pinespin").json()["current"] == st["current"]  # nothing saved until the user saves


@pytest.mark.parametrize("body,match", [
    ({"colors": {"primary": "#0F7C80"}}, "colours"),
    ({"colors": {"primary": "red", "secondary": "#000000", "accent": "#000000", "background": "#FFFFFF",
                 "text": "#000000"}}, "hex"),
    ({"fonts": {"heading": "comic-sans"}}, "comic-sans"),
    ({"logo_uri": "brands/pinespin/logo-0000.svg"}, "Unknown logo"),
    ({"reference_uri": "brands/other/reference-1.png"}, "Unknown reference"),
    ({"crop": [0, 0, 5, 5]}, "selected area"),
])
def test_save_validates_everything(settings, body, match):
    c, _ = make_client(settings)
    out = new_brand(c)
    bid, ref = out["brand"]["id"], out["reference"]
    logo = c.post(f"/api/brands/{bid}/logo", files={"file": ("l.svg", LOGO, "image/svg+xml")}).json()
    base = {"colors": {k: v["hex"] for k, v in ref["extraction"]["roles"].items()}, "logo_uri": logo["uri"],
            "reference_uri": ref["uri"]}
    r = c.post(f"/api/brands/{bid}/save", json={**base, **body})
    assert r.status_code == 422 and match in r.json()["detail"], r.text


@pytest.mark.parametrize("data,status", [
    ((b"\x89PNG not really", "l.png"), 422),
    ((b'<!DOCTYPE x [<!ENTITY a "b">]><svg/>', "l.svg"), 422),
])
def test_bad_logos_are_rejected(settings, data, status):
    c, _ = make_client(settings)
    r = c.post("/api/brands/pinespin/logo", files={"file": (data[1], data[0], "application/octet-stream")})
    assert r.status_code == status


def test_bad_reference_image_creates_no_brand(settings):
    c, _ = make_client(settings)
    r = c.post("/api/brands", data={"name": "Bad"}, files={"reference": ("x.png", b"nope", "image/png")})
    assert r.status_code == 422 and "bad" not in [b["id"] for b in c.get("/api/brands/all").json()]


# ---------------------------------------------------------------- "Suggest a font" (fake AI)

def _suggest(c, bid, ref, crop=None):
    return c.post(f"/api/brands/{bid}/suggest-fonts", json={"reference_uri": ref["uri"], "crop": crop})


def test_font_suggestion_is_costed_against_a_draft_and_never_applied(settings):
    c, backend = make_client(settings, fonts_answer(heading=("playfair-display", "lora", "dm-serif-display", "eb-garamond")))
    out = new_brand(c)
    bid, ref = out["brand"]["id"], out["reference"]
    r = _suggest(c, bid, ref, crop=[0, 0.25, 1, 0.6])
    assert r.status_code == 200, r.text
    s = r.json()
    assert [x["font_id"] for x in s["suggestions"]["heading"]] == ["playfair-display", "lora", "dm-serif-display"]
    assert s["suggestions"]["heading"][0]["family"] == "Playfair Display"
    # 1000 in x $2 + 500 out x $10 per MTok (Sonnet, from prices.toml) = 7000 micro-$
    assert s["round_cost_micro_usd"] == 7000 == s["total_cost_micro_usd"]

    req = backend.requests[0]
    assert req.model == "claude-sonnet-5-5" and req.effort == "low"
    assert "playfair-display" in req.system and "inter" in req.system
    assert req.schema["properties"]["heading"]["items"]["properties"]["font_id"]["enum"][0] == "abril-fatface"
    img = next(b for b in req.messages[0]["content"] if b["type"] == "image")
    with Image.open(io.BytesIO(base64.b64decode(img["data"]))) as sent:
        assert sent.size == (1024, 269)  # the 1024 px copy (1024 x 768), cropped to the text area

    st = c.get(f"/api/brands/{bid}").json()
    assert st["brand"]["status"] == "draft" and st["current"] is None  # nothing applied
    assert [x["feature"] for x in st["calls"]] == ["brand_font_suggest"]
    per_brand = c.get("/api/builder/costs").json()["per_brand"]
    assert per_brand == [{"brand_id": bid, "calls": 1, "cost_micro_usd": 7000, "cost_up_to": False, "cost_estimated": False,
                          "name": "Acme Coffee"}]


def test_invalid_font_id_gets_one_retry_and_both_calls_are_costed(settings):
    bad = fonts_answer(heading=("comic-sans",))
    c, backend = make_client(settings, bad, fonts_answer())
    out = new_brand(c)
    r = _suggest(c, out["brand"]["id"], out["reference"])
    assert r.status_code == 200 and r.json()["round_cost_micro_usd"] == 14000
    assert "comic-sans" in backend.requests[1].messages[0]["content"][1]["text"]
    statuses = [x["status"] for x in c.get(f"/api/brands/{out['brand']['id']}").json()["calls"]]
    assert statuses == ["invalid_output", "ok"]


def test_invalid_twice_changes_nothing(settings):
    bad = fonts_answer(heading=("comic-sans",))
    c, _ = make_client(settings, bad, bad)
    out = new_brand(c)
    r = _suggest(c, out["brand"]["id"], out["reference"])
    assert r.status_code == 422 and "even after a retry" in r.json()["detail"]
    assert len(c.get(f"/api/brands/{out['brand']['id']}").json()["calls"]) == 2


def test_refusal_is_reported_and_costed(settings):
    refused = AIResult(None, [UsagePart("claude-sonnet-5-5", Usage(800, 10))], "req_r", "refusal",
                       "The AI declined this request.")
    c, _ = make_client(settings, refused)
    out = new_brand(c)
    r = _suggest(c, out["brand"]["id"], out["reference"])
    assert r.status_code == 422 and "declined" in r.json()["detail"]
    assert [x["status"] for x in c.get(f"/api/brands/{out['brand']['id']}").json()["calls"]] == ["refused"]


def test_suggestion_needs_ai_and_prices(settings, tmp_path):
    c = TestClient(create_app(settings, use_default_backend=False))
    out = new_brand(c)
    assert c.get("/api/brands/meta").json()["ai_configured"] is False
    r = _suggest(c, out["brand"]["id"], out["reference"])
    assert r.status_code == 422 and "ANTHROPIC_API_KEY" in r.json()["detail"]

    from marketing_automations.settings import Settings
    backend = FakeBackend(fonts_answer())
    c2 = TestClient(create_app(Settings(root=tmp_path, data_dir=tmp_path / "d"), backend=backend))  # no prices.toml
    out = new_brand(c2)
    r = _suggest(c2, out["brand"]["id"], out["reference"])
    assert r.status_code == 409 and "Models and prices" in r.json()["detail"] and backend.requests == []


def test_suggestion_only_uses_this_brands_image(settings):
    c, backend = make_client(settings, fonts_answer())
    a, b = new_brand(c, "A"), new_brand(c, "B")
    r = _suggest(c, b["brand"]["id"], a["reference"])
    assert r.status_code == 422 and backend.requests == []


# ---------------------------------------------------------------- misc routes

def test_meta_lists_fonts_and_saved_templates_and_fonts_are_served(settings):
    c, _ = make_client(settings)
    m = c.get("/api/brands/meta").json()
    assert len(m["fonts"]) == 34 and m["core_roles"][0] == "primary" and m["font_roles"] == ["heading", "body"]
    assert {"id": "minimal_product", "name": m["templates"][0]["name"]} in m["templates"]
    f = c.get("/fonts/inter-400.woff2")
    assert f.status_code == 200 and len(f.content) > 1000
    assert c.get("/brands").status_code == 200


def test_unknown_brand_and_template(settings):
    c, _ = make_client(settings)
    assert c.get("/api/brands/nope").status_code == 404
    r = c.post("/api/brands/preview", json={"template_id": "nope", "brand": {"colors": {}}})
    assert r.status_code == 404


def test_import_endpoint(settings):
    c, _ = make_client(settings)
    data = c.get("/api/brands/pinespin/export").content
    r = c.post("/api/brands/import", files={"file": ("b.zip", data, "application/zip")})
    assert r.status_code == 201 and r.json()["id"] == "pinespin-2"
    assert c.post("/api/brands/import", files={"file": ("b.zip", b"junk", "application/zip")}).status_code == 422


# ---------------------------------------------------------------- end to end (real Chromium)

def test_generate_with_a_brand_created_through_the_api(settings, product_png):
    c, _ = make_client(settings)
    out = new_brand(c, "E2E Brand")
    st = finish(c, out["brand"]["id"], out["reference"])
    resp = c.post("/api/runs", data={
        "brand": "e2e-brand", "template_id": "minimal_product",
        "variations": json.dumps([{"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}]),
    }, files={"product_image": ("p.png", product_png, "image/png")})
    assert resp.status_code == 201, resp.text
    run = resp.json()
    assert run["status"] == "passed" and run["brand"] == "e2e-brand"
    assert run["brand_revision_id"] == st["current"]["id"]
    assert c.get(f"/api/runs/{run['id']}").json()["brand_revision_id"] == st["current"]["id"]

    # a later edit does not change what the old run points at
    finish(c, "e2e-brand", None)
    assert c.get(f"/api/runs/{run['id']}").json()["brand_revision_id"] == st["current"]["id"]
