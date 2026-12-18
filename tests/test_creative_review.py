"""Acceptance tests (API): the AI critique, with the real AI replaced by FakeBackend."""

from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, review_answer

VALUES = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}


def _client(settings, *answers):
    backend = FakeBackend(*answers)
    return TestClient(create_app(settings, backend=backend)), backend


def _draft(c):
    return c.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": VALUES}).json()


# Criterion 5: one verdict per rubric item, the cost is shown, and the call is in the cost log.
def test_review_returns_five_verdicts_and_logs_its_cost(settings):
    c, backend = _client(settings, review_answer(hook=[("headline", "Roast, reborn")]))
    draft = _draft(c)
    r = c.post(f"/api/creatives/{draft['id']}/review")
    assert r.status_code == 200, r.text
    body = r.json()
    assert [i["key"] for i in body["items"]] == ["hook", "cta", "visual_style", "text_amount", "pushiness"]
    assert all(i["verdict"] in ("fine", "needs_work") and i["why"] for i in body["items"])
    assert body["cost_micro_usd"] > 0
    # the server, not the model, fills in what the current text is
    assert body["items"][0]["suggestions"][0]["current"] == "Fresh roast"

    costs = c.get(f"/api/creatives/{draft['id']}").json()["review_costs_micro_usd"]
    assert costs == body["cost_micro_usd"]
    assert len(backend.requests) == 1


# A suggestion that names a field not on the template is rejected and retried once.
def test_invalid_suggestion_is_retried_once(settings):
    bad = review_answer(hook=[("not_a_field", "x")])
    c, backend = _client(settings, bad, review_answer(hook=[("headline", "Roast, reborn")]))
    draft = _draft(c)
    r = c.post(f"/api/creatives/{draft['id']}/review")
    assert r.status_code == 200, r.text
    assert len(backend.requests) == 2


# Spec: if the review fails, the owner is told and the draft is unchanged.
def test_failed_review_leaves_the_draft_unchanged(settings):
    bad = review_answer(hook=[("not_a_field", "x")])
    c, _ = _client(settings, bad, bad)
    draft = _draft(c)
    r = c.post(f"/api/creatives/{draft['id']}/review")
    assert r.status_code == 502
    after = c.get(f"/api/creatives/{draft['id']}").json()
    assert after["head"]["id"] == draft["head"]["id"]
    assert after["head"]["values"] == VALUES


# ADR 0005 #6: a suggestion is stale once its field changed after the review.
def test_stale_suggestion_cannot_be_applied(settings):
    c, _ = _client(settings, review_answer(hook=[("headline", "Roast, reborn")], cta=[("cta", "Get yours")]))
    draft = _draft(c)
    review = c.post(f"/api/creatives/{draft['id']}/review").json()
    c.post(f"/api/creatives/{draft['id']}/revisions", json={"values": {**VALUES, "headline": "My own"}})

    stale = c.post(f"/api/creatives/{draft['id']}/apply", json={"review_id": review["id"], "suggestion_ids": ["hook.0"]})
    assert stale.status_code == 409
    fresh = c.post(f"/api/creatives/{draft['id']}/apply", json={"review_id": review["id"], "suggestion_ids": ["cta.0"]})
    assert fresh.status_code == 200
    assert fresh.json()["head"]["values"]["headline"] == "My own"
