"""Acceptance tests (API): guided template prompting (docs/specs/guided-template-prompting.md, ADR 0013)."""

import json
import re
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from marketing_automations.ai.backend import AIError
from marketing_automations.api.app import create_app
from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.design.colors import PRESET_PALETTES
from marketing_automations.storage.migrate import _scripts, migrate
from tests.fakes import DRAFTS, FakePriceLists, ModelBackend, good_answer, start_drafts, wait_drafts
from tests.test_catalogue_api import new_model

OPUS, SONNET, GPT = "claude-opus-5-5", "claude-sonnet-5-5", "gpt-x"
API = "/api/builder/templates"
ALL_LABELS = ("Mood", "Visual look", "Background", "Light", "Tone", "Main focus", "Text placement")


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "sk-test")


@pytest.fixture
def backend():
    return ModelBackend()


@pytest.fixture
def c(settings, backend):
    client = TestClient(create_app(settings, backend=backend, price_lists=FakePriceLists()))
    r = client.post("/api/ai/models", json=new_model(id=GPT, provider_id="openai", label="GPT X"))
    assert r.status_code == 201, r.text
    return client


def run(c, *choices, **body) -> dict:
    """A brief whose drafts are finished. Nothing is kept."""
    return wait_drafts(c, start_drafts(c, *choices, **body)["template_id"])


def new_round(c, tid, *choices, **body):
    body["choices"] = [{"model": m, "effort": e} for m, e in choices or ((OPUS, "high"),)]
    return c.post(f"{DRAFTS}/{tid}/rounds", json=body)


def keep(c, tid, draft):
    r = c.post(f"{DRAFTS}/{tid}/candidates/{draft['id']}/keep")
    assert r.status_code == 200, r.text
    return r.json()


def save(c, tid):
    r = c.post(f"{API}/{tid}/save", json={"force": True})
    assert r.status_code == 200, r.text


def check(c, **body) -> dict:
    r = c.post(f"{DRAFTS}/check", json={"style": "minimal_product", **body})
    assert r.status_code == 200, r.text
    return r.json()


def sent(backend, i=-1) -> str:
    """The text of a request, as the model got it."""
    return backend.requests[i].messages[-1]["content"][-1]["text"]


def reference(c, product_png, *tags) -> str:
    rid = c.post("/api/references", files={"file": ("a.png", product_png, "image/png")}).json()["id"]
    assert c.patch(f"/api/references/{rid}", json={"tags": list(tags)}).status_code == 200
    return rid


def background(html: str) -> str:
    return re.search(r"--color-background: (#\w{6})", html).group(1)


# ---- guided inputs

def test_text_start_with_only_inputs(c, backend):
    brief = run(c, prompt="", inputs={"mood": "calm", "light": "spotlight"})
    assert [d["status"] for d in brief["drafts"]] == ["ok"]
    assert "Mood: calm" in sent(backend) and "spotlight" in sent(backend)
    r = c.post(DRAFTS, json={"style": "minimal_product", "prompt": "  "})
    assert r.status_code == 422 and "choose" in r.json()["detail"].lower()


def test_reference_start_untouched(c, backend, product_png):
    rid = reference(c, product_png)
    brief = run(c, prompt="", reference_id=rid)
    assert [d["status"] for d in brief["drafts"]] == ["ok"] and brief["reference_id"] == rid
    assert backend.requests[0].messages[-1]["content"][0]["type"] == "image"
    assert "reference ad" in sent(backend)


def test_undecided_inputs_are_left_out(c, backend):
    run(c, prompt="wallet ad", inputs={"mood": None})
    text = sent(backend)
    assert not any(f"{label}:" in text for label in ALL_LABELS) and "priority" not in text
    positions = [text.index(section) for section in ("CONTENT", "LAYOUT", "LOOK")]
    assert positions == sorted(positions)


def test_chosen_input_has_priority_over_the_reference(c, backend, product_png):
    run(c, prompt="soft", inputs={"mood": "moody"}, reference_id=reference(c, product_png, "leather"),
        tags_used=["leather"])
    line = next(s for s in sent(backend).splitlines() if "priority" in s)
    assert "reference image" in line and "mood" in line.lower()
    assert "leather" in sent(backend)


def test_a_tag_is_a_hint_unless_its_option_is_chosen(c, product_png):
    rid = reference(c, product_png, "calm", "leather")
    text = lambda inputs: check(c, inputs=inputs, tags=["calm", "leather"], reference_id=rid)["request_text"]  # noqa: E731
    themes = lambda t: next(s for s in t.splitlines() if "heme" in s)  # noqa: E731
    assert "calm" not in themes(text({"mood": "calm"})) and "leather" in themes(text({"mood": "calm"}))
    assert "calm" in themes(text({"mood": "warm"}))


def test_quote_focus_needs_a_testimonial(c, backend):
    for style, status in (("social_proof", 202), ("offer_sale", 422)):
        r = c.post(DRAFTS, json={"style": style, "prompt": "", "inputs": {"focus": "quote"}})
        assert r.status_code == status, r.text
    assert c.post(DRAFTS, json={"style": "offer_sale", "inputs": {"mood": "angry"}}).status_code == 422
    assert c.post(DRAFTS, json={"style": "offer_sale", "inputs": {"smell": "calm"}}).status_code == 422
    inputs = {i["id"]: i for i in c.get("/api/builder/meta").json()["guided_inputs"]}
    assert list(inputs) == ["mood", "look", "background", "light", "tone", "focus", "placement"]
    quote = next(o for o in inputs["focus"]["options"] if o["id"] == "quote")
    assert quote["field"] == "testimonial"


# ---- the free-text check and the request

def test_two_findings_for_camera_and_absence(c, backend):
    out = check(c, prompt="85mm lens, no text")
    assert [f["wording"] for f in out["findings"]] == ["85mm lens", "no text"]
    assert all(f["reason"] and f["fix"]["label"] for f in out["findings"])
    assert out["findings"][0]["fix"]["text"] == "no text"
    assert run(c, prompt="85mm lens, no text")["drafts"][0]["status"] == "ok"  # it never blocks
    assert len(backend.requests) == 1  # the check itself called no AI


def test_shown_request_is_the_sent_request(c, backend, product_png):
    rid = reference(c, product_png, "leather")
    body = {"style": "offer_sale", "inputs": {"focus": "offer", "tone": "dark"}, "prompt": "bold and simple"}
    shown = check(c, **body, tags=["leather"], reference_id=rid)["request_text"]
    brief = run(c, (OPUS, "high"), (GPT, "low"), **body, tags_used=["leather"], reference_id=rid)
    assert {sent(backend, 0), sent(backend, 1)} == {shown}
    assert brief["rounds"][0]["request_text"] == shown


# ---- rounds

def test_single_draft_waits_for_the_owner(c):
    brief = run(c)
    assert brief["kept_candidate_id"] is None and brief["has_template"] is False
    assert [b["template_id"] for b in c.get(DRAFTS).json()] == [brief["template_id"]]
    st = keep(c, brief["template_id"], brief["drafts"][0])
    assert st["head"]["source"] == "ai_create" and st["drafts"][0]["kept"] is True


def test_second_round_says_what_changed_and_round_one_can_be_kept(c, backend, product_png):
    rid = reference(c, product_png, "leather", "wallet")
    brief = run(c, (OPUS, "high"), prompt="calm", reference_id=rid, tags_used=["leather", "wallet"])
    tid = brief["template_id"]
    r = new_round(c, tid, (OPUS, "high"), (GPT, "low"), prompt="calm", inputs={"light": "spotlight"},
                  tags_used=["wallet"], tags_removed=["leather"])
    assert r.status_code == 202, r.text
    brief = wait_drafts(c, tid)
    assert [(d["round"], d["model"]) for d in brief["drafts"]] == [(1, OPUS), (2, OPUS), (2, GPT)]
    assert [x["changes"] for x in brief["rounds"]] == [[], ["Removed: leather", "Light: spotlight"]]
    assert "leather" in sent(backend, 0) and "leather" not in sent(backend, -1)
    assert c.get(f"/api/references/{rid}").json()["tags"] == ["leather", "wallet"]
    st = keep(c, tid, brief["drafts"][0])
    assert [d["round"] for d in st["drafts"]] == [1, 2, 2]
    assert new_round(c, tid, prompt="more").status_code == 202  # still possible after a draft was kept


def test_limit_is_per_round_and_a_retry_sends_the_stored_request(c, backend):
    backend.answers[GPT] = AIError("boom")
    tid = run(c, (OPUS, "high"), (OPUS, "low"), (GPT, "high"), prompt="first")["template_id"]
    assert new_round(c, tid, (OPUS, "high"), (OPUS, "low"), (OPUS, "medium"), prompt="second").status_code == 202
    wait_drafts(c, tid)
    add = lambda n: c.post(f"{DRAFTS}/{tid}/candidates", json={"model": OPUS, "effort": "high", "round": n})  # noqa: E731
    assert add(2).status_code == 409
    assert add(1).json()["round"] == 1  # the failed draft does not count
    wait_drafts(c, tid)
    assert "first" in sent(backend) and "second" not in sent(backend)
    assert add(1).status_code == 409 and add(9).status_code == 404
    assert new_round(c, tid, *[(OPUS, "low")] * 4, prompt="x").status_code == 422
    assert c.post(f"{DRAFTS}/{tid}/rounds", json={"prompt": "x", "choices": []}).status_code == 422
    assert new_round(c, tid, prompt="", inputs={}).status_code == 422
    assert new_round(c, tid, prompt="", inputs={"focus": "quote"}).status_code == 422


def test_failed_or_running_rounds_leave_the_others_alone(c, backend):
    backend.hold[GPT] = threading.Event()
    tid = start_drafts(c, (GPT, "low"))["template_id"]
    backend.answers[OPUS] = AIError("boom")
    assert new_round(c, tid, prompt="again").status_code == 202
    for _ in range(500):
        drafts = c.get(f"{DRAFTS}/{tid}").json()["drafts"]
        if drafts[1]["status"] == "failed":
            break
        threading.Event().wait(0.02)
    assert [d["status"] for d in drafts] == ["running", "failed"]
    backend.hold[GPT].set()
    brief = wait_drafts(c, tid)
    assert [d["status"] for d in brief["drafts"]] == ["ok", "failed"]
    assert brief["rounds"][1]["prompt"] == "again"
    assert brief["total_cost_micro_usd"] == sum(d["cost_micro_usd"] for d in brief["drafts"])


def test_rounds_stay_recorded_after_the_first_save(c, product_png):
    rid = reference(c, product_png, "leather")
    brief = run(c, prompt="calm", inputs={"mood": "calm"}, reference_id=rid, tags_used=["leather"])
    tid = brief["template_id"]
    new_round(c, tid, prompt="bolder", inputs={"mood": "energetic"}, tags_removed=["leather"])
    brief = wait_drafts(c, tid)
    keep(c, tid, brief["drafts"][1])
    save(c, tid)
    assert c.get(f"{API}/{tid}").json()["drafts"] == []
    after = c.get(f"{DRAFTS}/{tid}").json()
    assert [(r["inputs"], r["tags_used"], r["tags_removed"], r["prompt"]) for r in after["rounds"]] == [
        ({"mood": "calm"}, ["leather"], [], "calm"), ({"mood": "energetic"}, [], ["leather"], "bolder")]
    assert not any(d["has_design"] for d in after["drafts"])
    assert after["kept_candidate_id"] == brief["drafts"][1]["id"]
    assert new_round(c, tid, prompt="x").status_code == 409


def test_results_count_only_the_kept_round(c):
    tid = run(c, (OPUS, "high"), (GPT, "high"))["template_id"]
    new_round(c, tid, (OPUS, "low"), (GPT, "low"), prompt="again")
    brief = wait_drafts(c, tid)
    keep(c, tid, brief["drafts"][2])
    save(c, tid)
    got = {(r["model"], r["effort"]): (r["compared"], r["kept"]) for r in c.get("/api/builder/model-results").json()}
    assert got == {(OPUS, "low"): (1, 1), (GPT, "low"): (1, 0)}


# ---- tone

@pytest.mark.parametrize("tone, dark", [("dark", True), ("light", False)])
def test_dark_tone_on_light_and_dark_brands(c, backend, tone, dark):
    settings = {**load_seed_parts()["settings"], "tone": "follow"}  # the AI ignores the chosen tone
    backend.answers[OPUS] = good_answer(settings_patch=json.dumps(settings))
    brief = run(c, inputs={"tone": tone})
    tid, d = brief["template_id"], brief["drafts"][0]
    pick = "background" if dark else "text"
    for url in (f"{DRAFTS}/{tid}/candidates/{d['id']}/preview", None):
        if url is None:
            assert keep(c, tid, d)["head"]["settings"]["tone"] == tone
            url = f"{API}/{tid}/preview"
        got = {p: background(c.post(url, json={"palette": p}).text) for p in ("light", "dark")}
        assert got["dark"] == PRESET_PALETTES["dark"][pick]
        assert got["light"] == PRESET_PALETTES["light"]["text" if dark else "background"]


def test_tone_control_makes_no_ai_call(c, backend):
    st = c.get(f"{API}/minimal_product").json()
    light = lambda: background(c.post(f"{API}/minimal_product/preview", json={"palette": "light"}).text)  # noqa: E731
    assert light() == PRESET_PALETTES["light"]["background"]  # an existing template follows the brand
    r = c.put(f"{API}/minimal_product/controls", json={"settings": {**st["head"]["settings"], "tone": "dark"}})
    assert r.status_code == 200 and light() == PRESET_PALETTES["light"]["text"]
    assert backend.requests == []


def test_undecided_tone_may_come_from_the_ai(c, backend):
    backend.answers[OPUS] = good_answer(
        settings_patch=json.dumps({**load_seed_parts()["settings"], "tone": "dark"}))
    brief = run(c)
    assert keep(c, brief["template_id"], brief["drafts"][0])["head"]["settings"]["tone"] == "dark"


# ---- rules for the AI, and old briefs

def test_three_rules_are_worded_for_first_drafts(c, backend):
    brief = run(c)
    system = backend.requests[0].system
    rules = next(p for p in system.split("\n\n") if "first draft only" in p.lower())
    for words in ("product_image", "never use the text colour", "abstract shapes"):
        assert words.lower() in rules.lower()
    assert '"tone"' in system
    keep(c, brief["template_id"], brief["drafts"][0])
    r = c.post(f"{API}/{brief['template_id']}/chat", json={"message": "warmer", "history": []})
    assert r.status_code == 200 and "abstract shapes" not in sent(backend)


def test_old_briefs_become_round_one(settings, backend):
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    migrate(conn, [s for s in _scripts() if s[0] <= 9])
    now = "2026-12-28T00:00:00+00:00"
    conn.execute("INSERT INTO template_draft_requests (template_id, style, prompt, created_at) VALUES"
                 " ('old', 'minimal_product', 'calm wallet', ?)", (now,))
    conn.execute("INSERT INTO template_draft_candidates (id, template_id, model_id, effort, status, error, created_at)"
                 " VALUES ('c1', 'old', ?, 'high', 'failed', 'boom', ?)", (OPUS, now))
    conn.commit()
    conn.close()
    c = TestClient(create_app(settings, backend=backend, price_lists=FakePriceLists()))
    brief = c.get(f"{DRAFTS}/old").json()
    [old] = brief["rounds"]
    assert (old["number"], old["inputs"], old["prompt"], old["request_text"]) == (1, {}, "calm wallet", None)
    assert brief["prompt"] == "calm wallet" and brief["drafts"][0]["round"] == 1
    assert c.post(f"{DRAFTS}/old/candidates", json={"model": OPUS, "effort": "high"}).status_code == 202
    brief = wait_drafts(c, "old")
    assert [(d["round"], d["status"]) for d in brief["drafts"]] == [(1, "failed"), (1, "ok")]
    assert brief["rounds"][0]["request_text"] == sent(backend) and "calm wallet" in sent(backend)
