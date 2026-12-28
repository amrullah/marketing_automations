"""Acceptance tests: complete first drafts (docs/improvements/2026-12-28-complete-first-drafts.md)."""

import pytest
from fastapi.testclient import TestClient

from marketing_automations.ai.backend import AIError
from marketing_automations.api.app import create_app
from tests.fakes import ModelBackend, draft, good_answer
from tests.incomplete_answers import hidden_image, without

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"  # the first draft's default, and chat's
BAD = good_answer(html="<div class='canvas'><iframe></iframe></div>")
API = "/api/builder/templates"


@pytest.fixture
def backend():
    return ModelBackend()


@pytest.fixture
def c(settings, backend):
    return TestClient(create_app(settings, backend=backend))


def first(c, backend, *answers):
    """One first draft from these answers, in order. Returns (brief, draft)."""
    backend.answers[OPUS] = list(answers)
    brief = draft(c)
    return brief, brief["drafts"][0]


def state(c, tid):
    r = c.get(f"{API}/{tid}")
    assert r.status_code == 200, r.text
    return r.json()


def retry_text(backend) -> str:
    return backend.requests[1].messages[-1]["content"][-1]["text"]


def chat(c, backend, tid, answer):
    backend.answers[SONNET] = answer
    r = c.post(f"{API}/{tid}/chat", json={"message": "change it", "history": []})
    assert r.status_code == 200, r.text


def note_fields(c, tid) -> list[str]:
    note = state(c, tid)["missing_note"]
    return note["fields"] if note else []


# ---- the check and the retry

def test_criterion_1_missing_cta_is_retried_once_and_named(c, backend):
    first(c, backend, without("cta"), good_answer())
    assert len(backend.requests) == 2
    assert "Call to action" in retry_text(backend)


@pytest.mark.parametrize("wrapper", ["product_image", "photo"])
def test_criterion_2_hidden_product_image_is_retried(c, backend, wrapper):
    first(c, backend, hidden_image(wrapper), good_answer())
    assert len(backend.requests) == 2
    assert "Product image" in retry_text(backend)


def test_criterion_3_complete_draft_makes_one_call_and_logo_is_not_checked(c, backend):
    html = good_answer()["html"].replace('<img class="logo" data-slot="logo" alt="">', "")
    _, d = first(c, backend, good_answer(html=html))
    assert len(backend.requests) == 1
    assert d["status"] == "ok" and d["missing"] == []


def test_criterion_4_complete_retry_has_no_warning(c, backend):
    brief, d = first(c, backend, without("cta"), good_answer(notes="retry"))
    assert d["note"] == "retry" and d["missing"] == []
    assert state(c, brief["template_id"])["missing_note"] is None


def test_criterion_5_still_incomplete_draft_is_kept_and_named(c, backend):
    brief, d = first(c, backend, without("cta"))
    assert d["status"] == "ok" and d["missing"] == ["cta"]
    assert brief["kept_candidate_id"] == d["id"]
    note = state(c, brief["template_id"])["missing_note"]
    assert note["fields"] == ["cta"]
    assert note["message"] == ("Add a call to action in the open space. Keep the background and make sure it "
                               "doesn't cover any text.")


@pytest.mark.parametrize("second", [BAD, AIError("boom")], ids=["breaks_rules", "no_answer"])
def test_criterion_6_unusable_retry_keeps_the_first_answer(c, backend, second):
    brief, d = first(c, backend, without("cta", notes="first"), second)
    assert len(backend.requests) == 2
    assert d["status"] == "ok" and d["note"] == "first" and d["missing"] == ["cta"]
    assert brief["kept_candidate_id"] == d["id"]


@pytest.mark.parametrize("answers", [
    (without("cta"),), (without("cta"), BAD), (without("cta"), AIError("boom")), (BAD, without("cta")), (BAD,),
], ids=["twice_incomplete", "then_broken", "then_error", "broken_first", "broken_twice"])
def test_criterion_7_never_more_than_two_calls_and_both_are_costed(c, backend, answers):
    brief, d = first(c, backend, *answers)
    assert len(backend.requests) == 2
    calls = state(c, brief["template_id"])["calls"] if brief["has_template"] else None
    one = 14000 if calls is None else calls[0]["cost_micro_usd"]
    charged = sum(not isinstance(a, BaseException) for a in (answers * 2)[:2])
    assert d["cost_micro_usd"] == one * charged == brief["total_cost_micro_usd"]


def test_fewer_missing_fields_wins(c, backend):
    _, d = first(c, backend, without("cta", notes="first"), without("cta", "offer", notes="retry"))
    assert d["note"] == "first" and d["missing"] == ["cta"]


def test_fewer_missing_fields_in_the_retry_wins(c, backend):
    _, d = first(c, backend, without("cta", "offer", notes="first"), without("cta", notes="retry"))
    assert d["note"] == "retry" and d["missing"] == ["cta"]


def test_a_tie_goes_to_the_retry(c, backend):
    _, d = first(c, backend, without("cta", notes="first"), without("offer", notes="retry"))
    assert d["note"] == "retry" and d["missing"] == ["offer"]


def test_broken_first_answer_then_incomplete_is_shown_with_warning(c, backend):
    _, d = first(c, backend, BAD, without("cta"))
    assert d["status"] == "ok" and d["missing"] == ["cta"]


# ---- the notice on the template

def test_criterion_10_notice_goes_when_the_field_is_added(c, backend):
    brief, _ = first(c, backend, without("cta"))
    chat(c, backend, brief["template_id"], good_answer())
    assert note_fields(c, brief["template_id"]) == []


def test_criterion_10_no_notice_for_a_field_the_owner_hides(c, backend):
    brief, _ = first(c, backend, good_answer())
    tid = brief["template_id"]
    settings = state(c, tid)["head"]["settings"]
    r = c.put(f"{API}/{tid}/controls", json={"settings": {**settings, "hidden": ["offer"]}})
    assert r.status_code == 200, r.text
    assert state(c, tid)["missing_note"] is None


def test_added_then_removed_field_stays_quiet_but_undo_brings_it_back(c, backend):
    brief, _ = first(c, backend, without("cta"))
    tid = brief["template_id"]
    chat(c, backend, tid, good_answer())
    chat(c, backend, tid, without("cta"))
    assert note_fields(c, tid) == []
    for _i in range(2):
        assert c.post(f"{API}/{tid}/undo").status_code == 200
    assert note_fields(c, tid) == ["cta"]


def test_criterion_11_removing_a_field_through_chat_causes_no_retry_and_no_notice(c, backend):
    brief, _ = first(c, backend, good_answer())
    chat(c, backend, brief["template_id"], without("cta"))
    assert len(backend.requests) == 2  # the draft and the one chat call
    assert state(c, brief["template_id"])["missing_note"] is None


def test_criterion_12_complete_seeded_and_duplicated_templates_have_no_notice(c, backend):
    brief, _ = first(c, backend, good_answer())
    assert state(c, brief["template_id"])["missing_note"] is None
    for t in c.get(API).json():
        assert state(c, t["id"])["missing_note"] is None, t["name"]
    r = c.post(API, data={"from_template_id": brief["template_id"]})
    assert state(c, r.json()["template"]["id"])["missing_note"] is None


def test_dismiss_hides_the_notice_and_never_blocks_saving(c, backend):
    brief, _ = first(c, backend, without("cta"))
    tid = brief["template_id"]
    r = c.post(f"{API}/{tid}/dismiss-missing-note")
    assert r.status_code == 200, r.text
    assert r.json()["missing_note"] is None and state(c, tid)["missing_note"] is None
    assert c.post(f"{API}/{tid}/save", json={"force": True}).status_code == 200
