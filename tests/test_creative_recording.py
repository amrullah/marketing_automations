"""Acceptance test (API): whether applied suggestions were kept is recorded at generate."""

from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from marketing_automations.storage.database import Database
from tests.fakes import FakeBackend, review_answer

VALUES = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}


def test_outcomes_are_kept_undone_or_edited_after_applying(settings, product_png):
    answer = review_answer(
        hook=[("headline", "Roast, reborn")], cta=[("cta", "Get yours")], text_amount=[("offer", "Save 20%")],
    )
    c = TestClient(create_app(settings, backend=FakeBackend(answer)))
    draft = c.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": VALUES}).json()
    c.post(f"/api/creatives/{draft['id']}/product-image", files={"product_image": ("p.png", product_png, "image/png")})
    review = c.post(f"/api/creatives/{draft['id']}/review").json()

    # apply each suggestion as its own revision so it can be undone separately
    for sid in ("text_amount.0", "cta.0", "hook.0"):
        assert c.post(f"/api/creatives/{draft['id']}/apply", json={"review_id": review["id"], "suggestion_ids": [sid]}).status_code == 200
    c.post(f"/api/creatives/{draft['id']}/undo")  # undoes the hook suggestion
    c.post(f"/api/creatives/{draft['id']}/revisions", json={"values": {"headline": "Fresh roast", "offer": "Save 20% today", "cta": "Get yours"}})

    assert c.post(f"/api/creatives/{draft['id']}/generate").status_code == 201

    with Database(settings.db_path).connect() as conn:
        rows = {r["field"]: r["outcome"] for r in conn.execute("SELECT field, outcome FROM critique_suggestions")}
    assert rows == {"headline": "undone", "cta": "kept", "offer": "edited_after_apply"}
