"""Brand-specific template copies: acceptance tests through the HTTP API (spec brand-template-copies, ADR 0008).

Fake AI only. The seed template `minimal_product` is the base; `pinespin` is the seeded brand and a second
brand is created through the brand API. Saving a copy runs the real stress test (Chromium), as in other tests.
"""

import io
import json
import zipfile

from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, good_answer
from tests.test_brands_api import finish, new_brand

BASE = "minimal_product"


def make_client(settings, *answers):
    return TestClient(create_app(settings, backend=FakeBackend(*answers)))


def second_brand(c, name="Acme Coffee") -> str:
    out = new_brand(c, name)
    finish(c, out["brand"]["id"], out["reference"])
    return out["brand"]["id"]


def make_copy(c, brand, name="Wallet – client", base=BASE, expect=201):
    r = c.post(f"/api/builder/templates/{base}/copy", json={"brand_id": brand, "name": name})
    assert r.status_code == expect, r.text
    return r.json()["template"] if expect == 201 else r.json()


def save(c, tid, name=None):
    r = c.post(f"/api/builder/templates/{tid}/save", json={"name": name} if name else {})
    assert r.status_code == 200, r.text
    return r.json()


def published_copy(c, brand, name="Wallet – client", base=BASE):
    t = make_copy(c, brand, name, base)
    save(c, t["id"])
    return t["id"]


def bump_base(c, base=BASE):
    """Publish a new version of the base, as the owner would after improving it."""
    repo = c.app.state.templates
    head = repo.head(base)
    repo.add_revision(base, source="controls", html=head.html, css=head.css + "/*v2*/",
                      settings=head.settings, manifest=head.manifest)
    repo.publish(base)


def generate_list(c, brand=None):
    r = c.get("/api/templates", params={"brand_id": brand} if brand else {})
    assert r.status_code == 200, r.text
    return r.json()


def builder_row(c, tid):
    return next(t for t in c.get("/api/builder/templates").json() if t["id"] == tid)


# A1
def test_make_copy_then_edit_leaves_base_unchanged(settings):
    c = make_client(settings)
    brand = second_brand(c)
    base_head = c.app.state.templates.head(BASE).id
    t = make_copy(c, brand)
    assert t["brand_id"] == brand and t["base_template_id"] == BASE and t["status"] == "draft"
    assert t["base_revision_id"] == t["base_seen_revision_id"] == c.app.state.templates.get(BASE).published_revision_id
    first = c.get(f"/api/builder/templates/{t['id']}").json()["history"][-1]
    assert first["source"] == "copy"
    st = c.get(f"/api/builder/templates/{t['id']}").json()
    c.put(f"/api/builder/templates/{t['id']}/controls",
          json={"settings": st["head"]["settings"], "max_chars": None, "product_image_mode": None, "source": "controls"})
    assert c.app.state.templates.head(BASE).id == base_head
    assert builder_row(c, BASE)["brand_id"] is None


# A3
def test_generate_list_brand_copies_first_and_marked(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand, "Wallet – Acme")
    ids = [t["id"] for t in generate_list(c, brand)]
    assert ids[0] == tid and BASE in ids[1:]
    first = generate_list(c, brand)[0]
    assert first["kind"] == "copy" and first["brand_id"] == brand and first["base_name"]
    assert all(t["kind"] == "base" for t in generate_list(c, brand)[1:])


def test_draft_copy_is_not_on_generate_until_saved(settings):
    c = make_client(settings)
    brand = second_brand(c)
    t = make_copy(c, brand)
    assert t["id"] not in [x["id"] for x in generate_list(c, brand)]
    save(c, t["id"])
    assert t["id"] in [x["id"] for x in generate_list(c, brand)]


def test_other_brands_copies_hidden_and_none_without_brand(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    assert tid not in [t["id"] for t in generate_list(c, "pinespin")]
    assert tid not in [t["id"] for t in generate_list(c)]
    assert generate_list(c)[0]["kind"] == "base"
    assert c.get("/api/templates", params={"brand_id": "nope"}).status_code == 404


# A4
def test_several_copies_allowed_and_a_copy_cannot_be_copied(settings):
    c = make_client(settings)
    brand = second_brand(c)
    a, b = make_copy(c, brand, "Same name"), make_copy(c, brand, "Same name")
    assert a["id"] != b["id"]
    assert c.post(f"/api/builder/templates/{a['id']}/copy",
                  json={"brand_id": brand, "name": "again"}).status_code == 409
    assert c.post("/api/builder/templates", data={"style": "minimal_product", "from_template_id": a["id"]}
                  ).status_code == 409  # Duplicate is not offered on a copy


def test_copy_rules_unknown_retired_or_empty(settings):
    c = make_client(settings)
    brand = second_brand(c)
    assert c.post(f"/api/builder/templates/{BASE}/copy", json={"brand_id": "nope", "name": "x"}).status_code in (404, 409)
    assert c.post(f"/api/builder/templates/{BASE}/copy", json={"brand_id": brand, "name": "  "}).status_code in (409, 422)
    c.post(f"/api/brands/{brand}/retire")
    assert c.post(f"/api/builder/templates/{BASE}/copy", json={"brand_id": brand, "name": "x"}).status_code == 409


# A5, A6
def test_base_publish_sets_note_without_touching_copy_and_dismiss_clears_it(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    assert builder_row(c, tid)["base_changed"] is False
    copy_head = c.app.state.templates.head(tid).id
    bump_base(c)
    assert builder_row(c, tid)["base_changed"] is True
    assert generate_list(c, brand)[0]["base_changed"] is True
    assert c.app.state.templates.head(tid).id == copy_head  # not altered

    updated = builder_row(c, tid)["updated_at"]
    assert c.post(f"/api/builder/templates/{tid}/dismiss-base-note").status_code == 200
    row = builder_row(c, tid)
    assert row["base_changed"] is False and row["updated_at"] == updated
    assert len(c.get(f"/api/builder/templates/{tid}").json()["history"]) == 1  # dismissing is not a revision
    bump_base(c)
    assert builder_row(c, tid)["base_changed"] is True
    assert c.post(f"/api/builder/templates/{BASE}/dismiss-base-note").status_code == 409


# A7
def test_copy_with_retired_base_still_generates_and_is_flagged(settings, product_png):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    c.post(f"/api/builder/templates/{BASE}/retire")
    item = next(t for t in generate_list(c, brand) if t["id"] == tid)
    assert item["base_retired"] is True
    r = c.post("/api/runs", data={
        "brand": brand, "template_id": tid,
        "variations": json.dumps([{"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}]),
    }, files={"product_image": ("p.png", product_png, "image/png")})
    assert r.status_code == 201, r.text
    assert r.json()["template_id"] == tid


# A8
def test_retiring_the_brand_hides_its_copies_and_restoring_brings_them_back(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    c.post(f"/api/brands/{brand}/retire")
    assert tid not in [t["id"] for t in generate_list(c, brand)]
    assert builder_row(c, tid)["status"] == "active"  # untouched, only hidden
    c.post(f"/api/brands/{brand}/unretire")
    assert generate_list(c, brand)[0]["id"] == tid


# A9
def test_promote_makes_a_brand_neutral_base_and_keeps_the_copy(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    r = c.post(f"/api/builder/templates/{tid}/promote", json={"name": "Shared wallet"})
    assert r.status_code == 201, r.text
    new = r.json()["template"]
    assert new["brand_id"] is None and new["base_template_id"] is None and new["status"] == "draft"
    first = c.get(f"/api/builder/templates/{new['id']}").json()["history"][-1]
    assert first["source"] == "promote"
    save(c, new["id"])
    for b in (brand, "pinespin"):
        assert new["id"] in [t["id"] for t in generate_list(c, b)]
    assert builder_row(c, tid)["brand_id"] == brand  # the copy remains
    assert c.post(f"/api/builder/templates/{BASE}/promote", json={"name": "x"}).status_code == 409


# A10
def test_copy_has_its_own_history_and_undo(settings):
    c = make_client(settings)
    brand = second_brand(c)
    t = make_copy(c, brand)
    st = c.get(f"/api/builder/templates/{t['id']}").json()
    c.put(f"/api/builder/templates/{t['id']}/controls",
          json={"settings": st["head"]["settings"], "max_chars": None, "product_image_mode": None, "source": "controls"})
    assert len(c.get(f"/api/builder/templates/{t['id']}").json()["history"]) >= 1
    c.post(f"/api/builder/templates/{t['id']}/undo")
    undone = c.get(f"/api/builder/templates/{t['id']}").json()
    assert undone["can_redo"] is True and undone["head"]["source"] == "copy"
    assert len(c.app.state.templates.history(BASE)) == 1  # the base's history is separate


# A11
def test_existing_templates_are_base_templates(settings):
    c = make_client(settings)
    rows = c.get("/api/builder/templates").json()
    assert rows and all(r["brand_id"] is None and r["kind"] == "base" for r in rows)
    assert all(t["kind"] == "base" and t["base_changed"] is False for t in generate_list(c))


# A12
def test_run_and_creative_must_use_the_copys_own_brand(settings, product_png):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    run = c.post("/api/runs", data={
        "brand": "pinespin", "template_id": tid,
        "variations": json.dumps([{"headline": "x", "offer": "y", "cta": "z"}]),
    }, files={"product_image": ("p.png", product_png, "image/png")})
    assert run.status_code == 409
    cr = c.post("/api/creatives", json={"brand": "pinespin", "template_id": tid, "values": {}})
    assert cr.status_code == 409
    ok = c.post("/api/creatives", json={"brand": brand, "template_id": tid, "values": {}})
    assert ok.status_code == 201, ok.text


# A13
def test_export_import_roundtrip_keeps_brand_and_base(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    data = c.get(f"/api/builder/templates/{tid}/export").content
    meta = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("meta.json"))
    assert meta["brand_id"] == brand and meta["base_template_id"] == BASE and meta["format"] == 1
    r = c.post("/api/builder/import", files={"file": ("t.zip", data, "application/zip")})
    assert r.status_code == 201, r.text
    imp = r.json()
    assert imp["brand_id"] == brand and imp["base_template_id"] == BASE and imp["status"] == "draft"
    assert imp["base_revision_id"] == imp["base_seen_revision_id"]


def test_import_falls_back_to_a_base_template_with_a_message(settings):
    c = make_client(settings)
    brand = second_brand(c)
    tid = published_copy(c, brand)
    data = c.get(f"/api/builder/templates/{tid}/export").content
    c.post(f"/api/brands/{brand}/retire")
    r = c.post("/api/builder/import", files={"file": ("t.zip", data, "application/zip")})
    assert r.status_code == 201, r.text
    assert r.json()["brand_id"] is None and r.json()["base_template_id"] is None
    assert "base template" in r.json()["message"].lower()


# A14
def test_copy_inherits_reference_and_counts_in_made_from_list(settings):
    import io as _io
    from PIL import Image
    buf = _io.BytesIO()
    Image.new("RGB", (800, 600), "#0F7C80").save(buf, "PNG")
    c = make_client(settings, good_answer())
    brand = second_brand(c)
    ref = c.post("/api/references", files={"file": ("a.png", buf.getvalue(), "image/png")}).json()
    base = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "ad",
                                                  "reference_id": ref["id"]}).json()["template"]["id"]
    save(c, base, "Referenced base")
    copy = make_copy(c, brand, base=base)
    assert copy["reference_id"] == ref["id"]
    save(c, copy["id"])
    made = c.get(f"/api/references/{ref['id']}").json()["templates"]
    assert {copy["id"], base} <= {t["id"] for t in made}
