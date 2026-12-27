import io
import json

import pytest
from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, good_answer


def make_client(settings, *answers, **kw):
    backend = FakeBackend(*answers, **kw)
    return TestClient(create_app(settings, backend=backend)), backend


def new_template(c, **data):
    r = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "wallet ad", **data})
    assert r.status_code == 201, r.text
    return r.json()


def test_meta_and_ai_flag(settings):
    c, _ = make_client(settings)
    m = c.get("/api/builder/meta").json()
    assert m["ai_configured"] is True and len(m["palettes"]) == 5 and len(m["fonts"]) >= 30
    assert {s["id"] for s in m["styles"]} == {"minimal_product", "product_benefits", "social_proof", "offer_sale", "bold_typography"}
    c2 = TestClient(create_app(settings, use_default_backend=False))
    assert c2.get("/api/builder/meta").json()["ai_configured"] is False
    r = c2.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x"})
    assert r.status_code == 422 and "ANTHROPIC_API_KEY" in r.json()["detail"]


def test_full_flow_create_edit_undo_save_generate(settings, product_png):
    c, backend = make_client(settings, good_answer(), good_answer(css=good_answer()["css"] + "\n.hero{opacity:1}"))
    out = new_template(c, name="Flow tpl")
    tid = out["template"]["id"]
    assert out["template"]["status"] == "draft" and out["round_cost_micro_usd"] > 0

    # a draft never reaches the generate form
    assert tid not in [t["id"] for t in c.get("/api/templates").json()]

    chat = c.post(f"/api/builder/templates/{tid}/chat", json={"message": "tweak", "history": []})
    assert chat.status_code == 200 and chat.json()["total_cost_micro_usd"] > chat.json()["round_cost_micro_usd"]
    state = c.get(f"/api/builder/templates/{tid}").json()
    assert len(state["history"]) == 2 and len(state["calls"]) == 2

    undone = c.post(f"/api/builder/templates/{tid}/undo").json()
    assert undone["head"]["id"] == state["history"][1]["id"]
    assert c.post(f"/api/builder/templates/{tid}/undo").status_code == 409  # nothing before first version

    saved = c.post(f"/api/builder/templates/{tid}/save", json={"name": "Saved name"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["template"]["status"] == "active" and saved.json()["stress"]["passed"]
    shot = saved.json()["stress"]["shots"][0]["url"]
    assert c.get(shot).status_code == 200

    # immediately in the generate form, with the manifest's fields and limits
    tpl = next(t for t in c.get("/api/templates").json() if t["id"] == tid)
    assert tpl["name"] == "Saved name" and {f["key"]: f["max_chars"] for f in tpl["fields"]}["headline"] == 70

    run = c.post("/api/runs", data={"brand": "pinespin", "template_id": tid,
                                     "variations": json.dumps([{"headline": "Hi", "cta": "Go"}])},
                 files={"product_image": ("p.png", product_png, "image/png")})
    assert run.status_code == 201 and run.json()["status"] == "passed"
    published = c.get(f"/api/builder/templates/{tid}").json()["published_revision_id"]
    assert run.json()["revision_id"] == published

    # a later unsaved edit does not change what generation uses
    c.put(f"/api/builder/templates/{tid}/controls", json={"max_chars": {"headline": 10}})
    over = c.post("/api/runs", data={"brand": "pinespin", "template_id": tid,
                                      "variations": json.dumps([{"headline": "x" * 40, "cta": "Go"}])},
                  files={"product_image": ("p.png", product_png, "image/png")})
    assert over.status_code == 201  # still the published version (limit 70)
    assert over.json()["revision_id"] == published

    costs = c.get("/api/builder/costs").json()
    assert costs["per_template"][0]["name"] == "Saved name" and costs["per_template"][0]["calls"] == 2
    assert costs["per_month"][0]["cost_micro_usd"] == costs["per_template"][0]["cost_micro_usd"]


def test_hidden_optional_field_is_not_asked_for(settings):
    c, _ = make_client(settings, good_answer())
    tid = new_template(c)["template"]["id"]
    head = c.get(f"/api/builder/templates/{tid}").json()["head"]
    s = head["settings"]; s["hidden"] = ["offer"]
    assert c.put(f"/api/builder/templates/{tid}/controls", json={"settings": s}).status_code == 200
    assert c.post(f"/api/builder/templates/{tid}/save", json={"name": "N"}).status_code == 200
    keys = [f["key"] for t in c.get("/api/templates").json() if t["id"] == tid for f in t["fields"]]
    assert "offer" not in keys and "headline" in keys


def test_save_blocked_when_text_overflows(settings):
    c, _ = make_client(settings, good_answer())
    tid = new_template(c)["template"]["id"]
    s = c.get(f"/api/builder/templates/{tid}").json()["head"]["settings"]
    s["slots"]["headline"].update(min_size=300, max_size=300)
    c.put(f"/api/builder/templates/{tid}/controls", json={"settings": s})
    r = c.post(f"/api/builder/templates/{tid}/save", json={"name": "N"})
    assert r.status_code == 422 and r.json()["detail"]["stress"]["fit_issues"]
    assert c.get(f"/api/builder/templates/{tid}").json()["template"]["status"] == "draft"


def test_rejected_round_message_and_cost_logged(settings):
    bad = good_answer(html="<div class='canvas'><iframe></iframe></div>")
    c, backend = make_client(settings, bad, bad)
    r = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x"})
    assert r.status_code == 422 and "iframe" in " ".join(r.json()["detail"]["violations"])
    assert len(backend.requests) == 2
    assert c.get("/api/builder/costs").json()["per_template"][0]["name"] == "(never created)"
    assert c.get("/api/builder/templates").json() != []  # only the seed template exists; nothing half-created
    assert [t["id"] for t in c.get("/api/builder/templates").json()] == ["minimal_product"]


def test_preview_checks_and_sample_upload(settings, product_png):
    c, _ = make_client(settings, good_answer())
    tid = new_template(c)["template"]["id"]
    html = c.post(f"/api/builder/templates/{tid}/preview", json={"palette": "pastel", "mode": "max"})
    assert html.status_code == 200 and "<!doctype html>" in html.text and "file://" not in html.text
    assert c.post(f"/api/builder/templates/{tid}/preview", json={"palette": "neon"}).status_code == 422
    up = c.post(f"/api/builder/templates/{tid}/sample-image", files={"file": ("s.png", product_png, "image/png")})
    assert up.status_code == 200
    html2 = c.post(f"/api/builder/templates/{tid}/preview", json={"product_uri": up.json()["uri"],
                                                                   "values": {"headline": "My own text"}})
    assert "My own text" in html2.text
    assert c.post(f"/api/builder/templates/{tid}/sample-image", files={"file": ("s.png", b"nope", "image/png")}).status_code == 422
    chk = c.post(f"/api/builder/templates/{tid}/checks").json()
    assert chk["passed"] and len(chk["shots"]) == 7


def test_suggest_then_accept(settings):
    c, _ = make_client(settings, good_answer())
    tid = new_template(c)["template"]["id"]
    c.app.state.builder.backend = FakeBackend(
        {"suggestions": [{"title": "T", "why": "W", "change_request": "Bigger CTA"}]},
        good_answer(notes="Bigger CTA done"), model="claude-sonnet-5-5")
    s = c.post(f"/api/builder/templates/{tid}/suggest").json()
    assert s["suggestions"][0]["change_request"] == "Bigger CTA"
    a = c.post(f"/api/builder/templates/{tid}/accept", json={"change_request": "Bigger CTA"})
    assert a.status_code == 200 and a.json()["revision"]["source"] == "ai_suggest"


def test_duplicate_rename_retire_export_import(settings):
    c, backend = make_client(settings, good_answer())
    tid = new_template(c)["template"]["id"]
    n = len(backend.requests)
    dup = c.post("/api/builder/templates", data={"from_template_id": tid, "name": "Copy"}).json()
    assert dup["template"]["name"] == "Copy" and len(backend.requests) == n and dup["round_cost_micro_usd"] == 0
    assert c.post(f"/api/builder/templates/{tid}/rename", json={"name": "  "}).status_code == 422
    assert c.post(f"/api/builder/templates/{tid}/rename", json={"name": "Renamed"}).json()["name"] == "Renamed"
    c.post(f"/api/builder/templates/{tid}/save", json={"name": "Renamed"})
    assert c.post(f"/api/builder/templates/{tid}/retire").json()["status"] == "retired"
    assert tid not in [t["id"] for t in c.get("/api/templates").json()]
    z = c.get(f"/api/builder/templates/{tid}/export")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    imp = c.post("/api/builder/import", files={"file": ("t.zip", io.BytesIO(z.content), "application/zip")})
    assert imp.status_code == 201 and imp.json()["status"] == "draft"
    assert c.post("/api/builder/import", files={"file": ("t.zip", b"junk", "application/zip")}).status_code == 422


def test_seed_template_editable_in_builder(settings):
    c, _ = make_client(settings)
    st = c.get("/api/builder/templates/minimal_product").json()
    assert st["head"]["manifest"]["name"] == "Minimal product showcase"
    s = st["head"]["settings"]; s["slots"]["cta"]["max_size"] = 30
    r = c.put("/api/builder/templates/minimal_product/controls", json={"settings": s})
    assert r.status_code == 200 and r.json()["template"]["has_unpublished_changes"] is True
    assert c.post("/api/builder/templates/minimal_product/save", json={}).status_code == 200


def test_missing_price_returns_409_without_calling_ai(settings, tmp_path):
    from marketing_automations.settings import Settings
    s2 = Settings(root=tmp_path, data_dir=tmp_path / "d")  # no prices.toml here
    backend = FakeBackend(good_answer())
    c = TestClient(create_app(s2, backend=backend))
    r = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x"})
    assert r.status_code == 409 and "Models and prices" in r.json()["detail"] and backend.requests == []


def test_save_anyway_when_text_overflows(settings):
    c, _ = make_client(settings, good_answer())
    tid = new_template(c)["template"]["id"]
    s = c.get(f"/api/builder/templates/{tid}").json()["head"]["settings"]
    s["slots"]["headline"].update(min_size=300, max_size=300)
    c.put(f"/api/builder/templates/{tid}/controls", json={"settings": s})
    r = c.post(f"/api/builder/templates/{tid}/save", json={"name": "N", "force": True})
    assert r.status_code == 200 and r.json()["template"]["status"] == "active"
    assert not r.json()["stress"]["passed"] and r.json()["stress"]["fit_issues"]
