"""Acceptance tests: "up to" and "estimated" beside every cost (ADR 0011 #11)."""

from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, FakePriceLists, good_answer, review_answer
from tests.test_catalogue_api import MANUAL, new_template

COSTS = ("cost_micro_usd", "round_cost_micro_usd", "total_cost_micro_usd", "review_costs_micro_usd")


def cost_objects(value, path=""):
    """Every (path, object, cost field) in a JSON answer."""
    if isinstance(value, dict):
        for k in COSTS:
            if k in value:
                yield f"{path}.{k}", value, k
        for k, v in value.items():
            yield from cost_objects(v, f"{path}.{k}")
    elif isinstance(value, list):
        for v in value:
            yield from cost_objects(v, path + "[]")


def labels(value):
    found = {}
    for path, obj, key in cost_objects(value):
        stem = key.removesuffix("_micro_usd")
        found[path] = (obj[f"{stem}_up_to"], obj[f"{stem}_estimated"])
    assert found
    return found


def make_client(settings, *answers):
    return TestClient(create_app(settings, backend=FakeBackend(*answers), price_lists=FakePriceLists()))


def peak(c):
    r = c.post("/api/ai/prices", json=[{**MANUAL, "peak_rate": True, "model_id": "claude-opus-5-5"}])
    assert r.status_code == 200


def draft(c):
    values = {"headline": "Warm wallet", "cta": "Shop now"}
    return c.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": values}).json()["id"]


def test_cost_labels_reach_every_cost_field(settings):
    c = make_client(settings, good_answer(), good_answer(), review_answer())
    plain = new_template(c).json()
    assert set(labels(plain).values()) == {(False, False)}
    peak(c)
    out = new_template(c).json()
    assert set(labels(out).values()) == {(True, False)}
    tid = out["template"]["id"]
    assert set(labels(c.get(f"/api/builder/templates/{tid}").json()).values()) == {(True, False)}
    by_id = {t["id"]: t["cost_up_to"] for t in c.get("/api/builder/templates").json()}
    assert by_id[tid] is True and by_id[plain["template"]["id"]] is False  # past costs keep their label
    costs = c.get("/api/builder/costs").json()
    assert costs["per_month"][0]["cost_up_to"] is True  # a total is marked if any call in it is
    labels(c.get("/api/brands/all").json()); labels(c.get("/api/brands/pinespin").json())

    cid = draft(c)
    assert labels(c.post(f"/api/creatives/{cid}/review").json()) == {".cost_micro_usd": (True, False)}
    assert set(labels(c.get(f"/api/creatives/{cid}").json()).values()) == {(True, False)}


def test_an_unknown_name_marks_the_total_as_estimated(settings):
    c = make_client(settings, good_answer(), good_answer())
    tid = new_template(c).json()["template"]["id"]
    c.app.state.builder.backend.model = "claude-surprise"
    assert c.post(f"/api/builder/templates/{tid}/chat", json={"message": "bigger"}).status_code == 502
    state = c.get(f"/api/builder/templates/{tid}").json()
    assert state["template"]["cost_estimated"] is True
    assert [x["cost_estimated"] for x in state["calls"]] == [False, True]


def test_reviews_saved_before_the_labels_count_as_unmarked(settings):
    import json
    c = make_client(settings, review_answer())
    cid = draft(c)
    c.post(f"/api/creatives/{cid}/review")
    with c.app.state.db.connect() as conn:
        rid, raw = conn.execute("SELECT id, result_json FROM creative_reviews").fetchone()
        old = {k: v for k, v in json.loads(raw).items() if k not in ("cost_up_to", "cost_estimated")}
        conn.execute("UPDATE creative_reviews SET result_json = ? WHERE id = ?", (json.dumps(old), rid))
    review = c.get(f"/api/creatives/{cid}").json()["review"]
    assert review["cost_up_to"] is False and review["cost_estimated"] is False
