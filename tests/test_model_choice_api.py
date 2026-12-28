"""Acceptance tests: choosing a model for template layouts, and comparing first drafts (ADR 0012)."""

import threading

import pytest
from fastapi.testclient import TestClient

from marketing_automations.ai.backend import AIError
from marketing_automations.api.app import create_app
from tests.fakes import (DRAFTS, FakePriceLists, ModelBackend, draft, good_answer, start_drafts, wait_drafts)
from tests.test_catalogue_api import MANUAL, ai_calls, new_model

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"
DEEP, GPT = "deepseek-flash", "gpt-x"
THREE = ((OPUS, "high"), (DEEP, "low"), (GPT, "high"))
BAD = good_answer(html="<div class='canvas'><iframe></iframe></div>")


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "sk-test")


@pytest.fixture
def backend():
    return ModelBackend()


def add_models(c):
    for over in ({"id": DEEP, "provider_id": "deepseek", "label": "DeepSeek Flash", "strict_output": False,
                  "image_input": False},
                 {"id": GPT, "provider_id": "openai", "label": "GPT X"}):
        r = c.post("/api/ai/models", json=new_model(**over))
        assert r.status_code == 201, r.text


@pytest.fixture
def c(settings, backend):
    client = TestClient(create_app(settings, backend=backend, price_lists=FakePriceLists()))
    add_models(client)
    return client


def state(c, tid):
    r = c.get(f"/api/builder/templates/{tid}")
    assert r.status_code == 200, r.text
    return r.json()


def keep(c, tid, cid):
    return c.post(f"{DRAFTS}/{tid}/candidates/{cid}/keep")


def save(c, tid):
    r = c.post(f"/api/builder/templates/{tid}/save", json={"force": True})
    assert r.status_code == 200, r.text


def by_model(brief):
    return {d["model"]: d for d in brief["drafts"]}


def options(c, feature):
    return {o["model"]: o for o in c.get("/api/builder/meta").json()["ai_options"][feature]["models"]}


def reference(c, product_png):
    r = c.post("/api/references", files={"file": ("a.png", product_png, "image/png")})
    assert r.status_code in (200, 201), r.text
    return r.json().get("id") or r.json()["reference"]["id"]


def chat(c, tid, **choice):
    return c.post(f"/api/builder/templates/{tid}/chat", json={"message": "warmer", "history": [], **choice})


@pytest.mark.parametrize("model, effort", THREE)
def test_draft_from_each_provider_is_editable(c, model, effort):
    brief = draft(c, (model, effort))
    tid = brief["template_id"]
    assert [d["status"] for d in brief["drafts"]] == ["ok"], brief
    st = state(c, tid)
    r = c.put(f"/api/builder/templates/{tid}/controls", json={"settings": st["head"]["settings"]})
    assert r.status_code == 200, r.text
    assert chat(c, tid).status_code == 200


def test_three_choices_give_three_drafts_with_cost(c, backend):
    brief = draft(c, *THREE)
    assert [(d["model"], d["effort"], d["status"]) for d in brief["drafts"]] == [(m, e, "ok") for m, e in THREE]
    assert all(d["cost_micro_usd"] > 0 and d["model_label"] and d["duration_ms"] is not None for d in brief["drafts"])
    assert brief["kept_candidate_id"] is None
    assert c.get(f"/api/builder/templates/{brief['template_id']}").status_code == 404  # nothing kept yet
    assert len({r.messages[-1]["content"][-1]["text"] for r in backend.requests}) == 1  # the same brief
    for d in brief["drafts"]:
        r = c.post(f"{DRAFTS}/{brief['template_id']}/candidates/{d['id']}/preview", json={"palette": "dark"})
        assert r.status_code == 200 and "<html" in r.text.lower()
    twice = draft(c, (OPUS, "high"), (OPUS, "low"))
    assert [d["effort"] for d in twice["drafts"]] == ["high", "low"]
    r = c.post(DRAFTS, json={"style": "minimal_product", "prompt": "x",
                             "choices": [{"model": OPUS, "effort": "low"}] * 4})
    assert r.status_code == 422


def test_one_failed_draft_leaves_the_others_and_explains(c, backend):
    backend.answers[DEEP] = BAD
    brief = draft(c, *THREE)
    d = by_model(brief)
    assert (d[OPUS]["status"], d[GPT]["status"], d[DEEP]["status"]) == ("ok", "ok", "failed")
    assert "DeepSeek Flash" in d[DEEP]["error"] and "iframe" in d[DEEP]["error"]
    assert d[DEEP]["cost_micro_usd"] > 0  # two paid attempts
    backend.answers[GPT] = AIError("The AI service returned an error (529): overloaded")
    d = by_model(draft(c, *THREE))
    assert "GPT X" in d[GPT]["error"] and "529" in d[GPT]["error"]


def test_ready_draft_is_readable_while_another_runs(c, backend):
    backend.hold[DEEP] = threading.Event()
    tid = start_drafts(c, (OPUS, "high"), (DEEP, "low"))["template_id"]
    for _ in range(500):
        d = by_model(c.get(f"{DRAFTS}/{tid}").json())
        if d[OPUS]["status"] == "ok":
            break
        threading.Event().wait(0.02)
    assert (d[OPUS]["status"], d[DEEP]["status"]) == ("ok", "running")
    assert keep(c, tid, d[OPUS]["id"]).status_code == 200
    backend.hold[DEEP].set()
    assert by_model(wait_drafts(c, tid))[DEEP]["status"] == "ok"


def test_single_draft_is_kept_only_by_the_owner(c):
    brief = wait_drafts(c, start_drafts(c)["template_id"])  # no choice: the Settings default
    assert [(d["model"], d["effort"]) for d in brief["drafts"]] == [(OPUS, "high")]
    assert brief["kept_candidate_id"] is None  # ADR 0013 #7 changed ADR 0012 #2
    assert keep(c, brief["template_id"], brief["drafts"][0]["id"]).status_code == 200
    st = state(c, brief["template_id"])
    assert st["template"]["status"] == "draft" and st["head"]["source"] == "ai_create"
    assert c.get(DRAFTS).json() == []  # no longer unfinished


def test_switch_kept_draft_until_save(c, backend):
    backend.answers[GPT] = good_answer(css=good_answer()["css"] + "\n.hero{opacity:0.9}")
    brief = draft(c, (OPUS, "high"), (GPT, "high"))
    tid, d = brief["template_id"], by_model(brief)
    assert keep(c, tid, d[OPUS]["id"]).status_code == 200
    assert chat(c, tid).status_code == 200
    changed = state(c, tid)["head"]["id"]
    st = keep(c, tid, d[GPT]["id"]).json()
    assert "opacity:0.9" in st["head"]["css"] and changed in [r["id"] for r in st["history"]]
    assert [x["model"] for x in state(c, tid)["drafts"]] == [OPUS, GPT]
    save(c, tid)
    assert state(c, tid)["drafts"] == []
    assert keep(c, tid, d[OPUS]["id"]).status_code == 409
    with c.app.state.db.connect() as conn:
        rows = conn.execute("SELECT html, css, settings, manifest FROM template_draft_candidates").fetchall()
    assert len(rows) == 2 and all(v is None for row in rows for v in row)


def test_failed_brief_can_be_retried_or_discarded(c, backend, product_png):
    backend.answers[OPUS] = backend.answers[GPT] = AIError("boom")
    rid = reference(c, product_png)
    brief = draft(c, (OPUS, "high"), (GPT, "high"), prompt="calm and premium", reference_id=rid)
    tid = brief["template_id"]
    assert [d["status"] for d in brief["drafts"]] == ["failed", "failed"]
    listed = c.get(DRAFTS).json()
    assert [(b["template_id"], b["prompt"]) for b in listed] == [(tid, "calm and premium")]
    assert listed[0]["reference_url"]
    r = c.post(f"{DRAFTS}/{tid}/candidates", json={"model": SONNET, "effort": "low"})
    assert r.status_code == 202, r.text
    retried = by_model(wait_drafts(c, tid))[SONNET]
    assert retried["status"] == "ok"
    assert keep(c, tid, retried["id"]).status_code == 200
    assert state(c, tid)["template"]["reference_id"] == rid  # the brief's reference was kept with it
    other = draft(c, (OPUS, "high"), (GPT, "high"))["template_id"]
    spent = c.get("/api/builder/costs").json()
    assert c.delete(f"{DRAFTS}/{other}").status_code == 204
    assert c.get(f"{DRAFTS}/{other}").status_code == 404
    assert c.get("/api/builder/costs").json() == spent  # costs stay logged
    assert c.delete(f"{DRAFTS}/{tid}").status_code == 409  # it is a template now


def test_retry_limits(c, backend):
    brief = draft(c, *THREE)
    tid = brief["template_id"]
    retry = lambda: c.post(f"{DRAFTS}/{tid}/candidates", json={"model": OPUS, "effort": "low"})  # noqa: E731
    assert retry().status_code == 409  # three successful drafts already
    backend.answers[DEEP] = AIError("boom")
    tid = draft(c, (OPUS, "high"), (DEEP, "low"), (GPT, "high"))["template_id"]
    assert retry().status_code == 202  # the failed one does not count
    wait_drafts(c, tid)
    assert retry().status_code == 409
    tid = draft(c, (OPUS, "high"), (DEEP, "low"))["template_id"]
    keep(c, tid, by_model(wait_drafts(c, tid))[OPUS]["id"])
    save(c, tid)
    assert retry().status_code == 409


def test_restart_marks_running_drafts_failed(c, backend, settings):
    backend.hold[GPT] = threading.Event()
    tid = start_drafts(c, (GPT, "high"))["template_id"]
    again = TestClient(create_app(settings, backend=ModelBackend(), price_lists=FakePriceLists()))
    d = again.get(f"{DRAFTS}/{tid}").json()["drafts"][0]
    assert d["status"] == "failed" and "restart" in d["error"].lower()
    r = again.post(f"{DRAFTS}/{tid}/candidates", json={"model": OPUS, "effort": "low"})
    assert r.status_code == 202, r.text
    assert [x["status"] for x in wait_drafts(again, tid)["drafts"]] == ["failed", "ok"]
    backend.hold[GPT].set()


def test_draft_model_does_not_carry_to_chat_or_suggest(c, backend):
    backend.answers[OPUS] = [good_answer(), {"suggestions": []}]
    tid = draft(c, (OPUS, "high"))["template_id"]
    assert chat(c, tid).status_code == 200
    assert (backend.requests[-1].model, backend.requests[-1].effort) == (SONNET, "medium")
    assert c.post(f"/api/builder/templates/{tid}/suggest").status_code == 200
    assert (backend.requests[-1].model, backend.requests[-1].effort) == (OPUS, "medium")


def test_choice_per_action_is_used_and_remembered(c, backend):
    backend.answers[GPT] = [{"suggestions": []}]
    tid = draft(c, (OPUS, "high"))["template_id"]
    before = state(c, tid)
    assert chat(c, tid, model=DEEP, effort="low").status_code == 200
    assert (backend.requests[-1].model, backend.requests[-1].effort) == (DEEP, "low")
    assert c.post(f"/api/builder/templates/{tid}/suggest", json={"model": GPT, "effort": "high"}).status_code == 200
    st = state(c, tid)
    got = {f: (v["model"], v["effort"]) for f, v in st["ai_choices"].items()}
    assert got == {"template_create": (OPUS, "high"), "template_edit": (DEEP, "low"), "template_suggest": (GPT, "high")}
    assert before["head"]["id"] in [r["id"] for r in st["history"]] and len(st["history"]) == 2
    r = c.post(f"/api/builder/templates/{tid}/accept", json={"change_request": "bigger"})
    assert r.status_code == 200 and backend.requests[-1].model == DEEP  # Accept uses the chat's choice
    assert chat(c, tid).status_code == 200 and backend.requests[-1].model == DEEP  # nothing sent: remembered
    sent = len(backend.requests)
    assert chat(c, tid, model=OPUS, effort="extreme").status_code == 422 and len(backend.requests) == sent


def test_choices_persist_copy_and_import(c, settings):
    brief = draft(c, (GPT, "high"))
    tid = brief["template_id"]
    assert chat(c, tid, model=DEEP, effort="low").status_code == 200
    again = TestClient(create_app(settings, backend=ModelBackend(), price_lists=FakePriceLists()))
    picked = lambda t: {f: (v["model"], v["effort"]) for f, v in state(again, t)["ai_choices"].items()}  # noqa: E731
    assert picked(tid)["template_create"] == (GPT, "high") and picked(tid)["template_edit"] == (DEEP, "low")
    save(again, tid)
    dup = again.post("/api/builder/templates", data={"from_template_id": tid})
    assert dup.status_code == 201 and picked(dup.json()["template"]["id"]) == picked(tid)
    brand = again.get("/api/builder/meta").json()["brands"][0]["id"]
    copy = again.post(f"/api/builder/templates/{tid}/copy", json={"brand_id": brand, "name": "For them"})
    assert copy.status_code == 201 and picked(copy.json()["template"]["id"]) == picked(tid)
    zipped = again.get(f"/api/builder/templates/{tid}/export").content
    imported = again.post("/api/builder/import", files={"file": ("t.zip", zipped, "application/zip")})
    assert imported.status_code == 201, imported.text
    assert picked(imported.json()["id"])["template_create"] == (OPUS, "high")


def test_unusable_remembered_model_falls_back_to_default(c, backend, monkeypatch):
    tid = draft(c, (OPUS, "high"))["template_id"]
    assert chat(c, tid, model=GPT, effort="high").status_code == 200
    monkeypatch.delenv("OPENAI_API_KEY")
    choice = state(c, tid)["ai_choices"]["template_edit"]
    assert (choice["model"], choice["effort"]) == (SONNET, "medium")
    assert "GPT X" in choice["note"] and "OPENAI_API_KEY" in choice["note"]
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert state(c, tid)["ai_choices"]["template_edit"]["note"] is None
    r = c.put(f"/api/ai/models/{GPT}", json=new_model(id=GPT, provider_id="openai", label="GPT X", enabled=False))
    assert r.status_code == 200, r.text  # a remembered choice does not stop a model being switched off
    assert "GPT X" in state(c, tid)["ai_choices"]["template_edit"]["note"]


def test_options_show_blocked_reason_and_image_rule(c, backend, product_png, monkeypatch):
    create = options(c, "template_create")
    assert create[DEEP]["blocked"] is None and "image" in create[DEEP]["blocked_with_image"]
    assert create[OPUS]["blocked"] is None and create[OPUS]["blocked_with_image"] is None
    assert "image" in options(c, "template_suggest")[DEEP]["blocked"]
    r = c.post(DRAFTS, json={"style": "minimal_product", "prompt": "x", "reference_id": reference(c, product_png),
                             "choices": [{"model": DEEP, "effort": "low"}]})
    assert r.status_code == 422 and "image" in r.json()["detail"] and backend.requests == []
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    assert "DEEPSEEK_API_KEY" in options(c, "template_edit")[DEEP]["blocked"]
    r = c.post(DRAFTS, json={"style": "minimal_product", "prompt": "x", "choices": [{"model": DEEP, "effort": "low"}]})
    assert r.status_code == 422 and "DEEPSEEK_API_KEY" in r.json()["detail"]
    assert c.get(DRAFTS).json() == []


def test_added_model_is_offered_on_templates(c):
    assert "claude-new-6" not in options(c, "template_edit")
    peak = {**MANUAL, "peak_rate": True}
    assert c.post("/api/ai/models", json=new_model(price=peak)).status_code == 201
    o = options(c, "template_edit")["claude-new-6"]
    assert o["effort_levels"] == ["low", "high"] and o["blocked"] is None and o["provider"] == "Claude (Anthropic)"
    assert o["price"] == {"input": 4.0, "output": 20.0, "up_to": True}
    assert [d["status"] for d in draft(c, ("claude-new-6", "low"))["drafts"]] == ["ok"]


def test_other_providers_can_be_defaults(c, backend):
    url = "/api/settings/ai-features"
    features = c.get(url).json()["features"]
    features |= {"template_create": {"model": DEEP, "effort": "low"}, "template_edit": {"model": GPT, "effort": "high"}}
    r = c.put(url, json=features)
    assert r.status_code == 200, r.text
    default = c.get("/api/builder/meta").json()["ai_options"]["template_create"]["default"]
    assert default == {"model": DEEP, "effort": "low"}
    assert [d["model"] for d in draft(c)["drafts"]] == [DEEP]


def test_template_total_equals_logged_calls(c, backend):
    backend.answers[DEEP] = BAD
    brief = draft(c, *THREE)
    tid = brief["template_id"]
    keep(c, tid, by_model(brief)[OPUS]["id"])
    backend.answers[SONNET] = AIError("boom")
    assert chat(c, tid).status_code == 502
    logged = sum(r["cost_micro_usd"] for r in ai_calls(c) if r["template_id"] == tid)
    assert logged > 0 and len(ai_calls(c)) == 5
    assert state(c, tid)["template"]["cost_micro_usd"] == logged
    assert c.get(f"{DRAFTS}/{tid}").json()["total_cost_micro_usd"] == logged


def test_model_results_summary(c, backend):
    results = lambda: {(r["model"], r["effort"]): r for r in c.get("/api/builder/model-results").json()}  # noqa: E731
    backend.answers[DEEP] = BAD
    brief = draft(c, *THREE)
    tid = brief["template_id"]
    keep(c, tid, by_model(brief)[GPT]["id"])
    keep(c, tid, by_model(brief)[OPUS]["id"])
    assert results().get((OPUS, "high"), {}).get("compared", 0) == 0  # not saved yet
    save(c, tid)
    single = draft(c, (SONNET, "low"))["template_id"]
    save(c, single)
    got = results()
    assert (got[(OPUS, "high")]["compared"], got[(OPUS, "high")]["kept"]) == (1, 1)
    assert (got[(GPT, "high")]["compared"], got[(GPT, "high")]["kept"]) == (1, 0)
    assert (got[(DEEP, "low")]["compared"], got[(DEEP, "low")]["failed"]) == (0, 1)
    assert got[(OPUS, "high")]["avg_cost_micro_usd"] == by_model(brief)[OPUS]["cost_micro_usd"]
    assert got[(OPUS, "high")]["avg_duration_ms"] == by_model(brief)[OPUS]["duration_ms"]
    assert (SONNET, "low") not in got  # a single draft is not a win


def test_template_without_choices_uses_defaults(c, backend):
    st = state(c, "minimal_product")
    assert st["drafts"] == []
    assert {f: (v["model"], v["effort"], v["note"]) for f, v in st["ai_choices"].items()} == {
        "template_create": (OPUS, "high", None), "template_edit": (SONNET, "medium", None),
        "template_suggest": (OPUS, "medium", None)}
    assert chat(c, "minimal_product").status_code == 200
    assert backend.requests[-1].model == SONNET


def test_a_failed_change_or_suggestion_names_the_model(c, backend):
    tid = draft(c, (OPUS, "high"))["template_id"]
    before = state(c, tid)["head"]["id"]
    backend.answers[GPT] = AIError("overloaded")
    r = chat(c, tid, model=GPT, effort="high")
    assert r.status_code == 502 and "GPT X" in r.json()["detail"] and "overloaded" in r.json()["detail"]
    r = c.post(f"/api/builder/templates/{tid}/suggest", json={"model": GPT, "effort": "high"})
    assert r.status_code == 502 and "GPT X" in r.json()["detail"]
    backend.answers[DEEP] = BAD
    r = chat(c, tid, model=DEEP, effort="low")
    assert r.status_code == 422 and "DeepSeek Flash" in r.json()["detail"]["message"]
    assert state(c, tid)["head"]["id"] == before


def test_a_discarded_brief_still_counts_its_failed_drafts(c, backend):
    backend.answers[GPT] = AIError("boom")
    backend.hold[DEEP] = threading.Event()
    tid = start_drafts(c, (GPT, "high"), (DEEP, "low"))["template_id"]
    for _ in range(500):
        if by_model(c.get(f"{DRAFTS}/{tid}").json())[GPT]["status"] == "failed":
            break
        threading.Event().wait(0.02)
    assert c.delete(f"{DRAFTS}/{tid}").status_code == 204
    backend.hold[DEEP].set()
    assert c.get(f"{DRAFTS}/{tid}").status_code == 404 and c.get(DRAFTS).json() == []
    got = {(r["model"], r["effort"]): r["failed"] for r in c.get("/api/builder/model-results").json()}
    assert got == {(GPT, "high"): 1}  # the one still running is nobody's failure
