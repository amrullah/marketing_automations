"""Acceptance tests (API): saved drafts, undo and redo, and the Continue list.

The app is rebuilt between steps to prove a draft survives a reload.
"""

import pytest
from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, review_answer

VALUES = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}


def _fresh(settings, *answers):
    return TestClient(create_app(settings, backend=FakeBackend(*answers)))


def _draft(client):
    r = client.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": VALUES})
    assert r.status_code == 201, r.text
    return r.json()


# Criterion 6: apply changes the copy; one undo restores it; redo reapplies; all survive a reload.
def test_apply_then_undo_then_redo_survives_reload(settings):
    c = _fresh(settings, review_answer(hook=[("headline", "Roast, reborn")], cta=[("cta", "Get yours")]))
    draft = _draft(c)
    review = c.post(f"/api/creatives/{draft['id']}/review")
    assert review.status_code == 200, review.text
    ids = [s["id"] for item in review.json()["items"] for s in item["suggestions"]]
    assert ids == ["hook.0", "cta.0"]

    applied = c.post(f"/api/creatives/{draft['id']}/apply", json={"review_id": review.json()["id"], "suggestion_ids": ids})
    assert applied.status_code == 200, applied.text
    assert applied.json()["head"]["values"]["headline"] == "Roast, reborn"
    assert applied.json()["head"]["values"]["cta"] == "Get yours"

    c = _fresh(settings)  # reload
    undone = c.post(f"/api/creatives/{draft['id']}/undo")
    assert undone.json()["head"]["values"] == VALUES  # one undo reverses both fields

    c = _fresh(settings)  # reload again
    redone = c.post(f"/api/creatives/{draft['id']}/redo")
    assert redone.json()["head"]["values"]["headline"] == "Roast, reborn"


# Criterion 7: reloading mid-edit loses nothing, and the draft is in the Continue list.
def test_draft_survives_reload_and_is_in_continue_list(settings):
    c = _fresh(settings)
    draft = _draft(c)
    c.post(f"/api/creatives/{draft['id']}/revisions", json={"values": {**VALUES, "headline": "Typed"}})

    c = _fresh(settings)
    assert c.get(f"/api/creatives/{draft['id']}").json()["head"]["values"]["headline"] == "Typed"
    listed = c.get("/api/creatives?status=open&limit=10").json()
    assert [d["id"] for d in listed] == [draft["id"]]
    assert listed[0]["brand"] == "pinespin" and listed[0]["template_id"] == "minimal_product"
    assert listed[0]["updated_at"]


# Criterion 7 (Continue list rules): newest edit first, capped, and archived drafts can be reopened.
def test_continue_list_is_newest_first_capped_and_archivable(settings):
    c = _fresh(settings)
    ids = [_draft(c)["id"] for _ in range(12)]
    listed = c.get("/api/creatives?status=open&limit=10").json()
    assert len(listed) == 10
    assert listed[0]["id"] == ids[-1]

    assert c.post(f"/api/creatives/{ids[-1]}/archive").status_code == 200
    assert ids[-1] not in [d["id"] for d in c.get("/api/creatives?status=open&limit=10").json()]
    assert ids[-1] in [d["id"] for d in c.get("/api/creatives?status=archived").json()]
    assert c.post(f"/api/creatives/{ids[-1]}/unarchive").status_code == 200
    assert ids[-1] in [d["id"] for d in c.get("/api/creatives?status=open&limit=10").json()]


def test_undo_with_nothing_to_undo_is_an_error_not_a_crash(settings):
    c = _fresh(settings)
    draft = _draft(c)
    r = c.post(f"/api/creatives/{draft['id']}/undo")
    assert r.status_code == 409


# Spec: if a template is republished while a draft is open, nothing is silently dropped.
def test_republished_template_shows_a_mismatch_report_and_keeps_the_value(settings, product_png):
    c = _fresh(settings)
    draft = _draft(c)
    c.post(f"/api/creatives/{draft['id']}/product-image", files={"product_image": ("p.png", product_png, "image/png")})
    assert c.get(f"/api/creatives/{draft['id']}").json()["mismatch"]["removed"] == []

    templates = c.app.state.templates  # the owner hides "offer" in Template Builder and saves
    head = templates.head("minimal_product")
    templates.add_revision("minimal_product", source="controls", html=head.html, css=head.css,
                           settings={**head.settings, "hidden": ["offer"]}, manifest=head.manifest)
    templates.publish("minimal_product")

    after = c.get(f"/api/creatives/{draft['id']}").json()
    assert after["mismatch"]["removed"] == ["offer"]
    assert after["head"]["values"]["offer"] == "20% off"  # kept in the revision, not dropped
    assert "20% off" not in c.post(f"/api/creatives/{draft['id']}/preview", json={"values": after["head"]["values"]}).text
    assert c.post(f"/api/creatives/{draft['id']}/generate").status_code == 201  # a removed field never blocks
