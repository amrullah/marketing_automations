"""Acceptance tests (API): drag/resize layout, history (drag source, redo, pruning), aids settings.

Spec: docs/specs/template-builder-drag-and-resize.md · ADR 0006.
"""

import json

from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from marketing_automations.builder.compiler import CompileInput, compile_document
from marketing_automations.builder.models import ElementLayout, TemplateSettings
from marketing_automations.builder.seed import load_seed_parts
from tests.fakes import FakeBackend, good_answer
from tests.test_builder_api import make_client, new_template

URL = "/api/builder/templates"


def _tpl(settings, *answers):
    c, backend = make_client(settings, good_answer(), *answers)
    return c, new_template(c)["template"]["id"], backend


def _settings(c, tid):
    return c.get(f"{URL}/{tid}").json()["head"]["settings"]


def _put(c, tid, st, **kw):
    r = c.put(f"{URL}/{tid}/controls", json={"settings": st, **kw})
    assert r.status_code == 200, r.text
    return r.json()


# Criteria: drag/resize/nudge are one undoable step each, covered by undo and redo, surviving reload.
def test_drag_revision_undo_redo_and_reload(settings):
    c, tid, _ = _tpl(settings)
    before = _settings(c, tid)
    moved = json.loads(json.dumps(before))
    moved["layout"] = {"headline": {"dx": 120, "dy": -40}}
    state = _put(c, tid, moved, source="drag")
    assert state["history"][0]["source"] == "drag" and len(state["history"]) == 2
    assert state["can_redo"] is False

    undone = c.post(f"{URL}/{tid}/undo").json()
    assert undone["head"]["settings"].get("layout", {}) == {} and undone["can_redo"] is True
    redone = c.post(f"{URL}/{tid}/redo")
    assert redone.status_code == 200
    assert redone.json()["head"]["settings"]["layout"]["headline"] == {"dx": 120, "dy": -40, "w": None, "h": None}
    assert c.post(f"{URL}/{tid}/redo").status_code == 409  # nothing to redo

    # still there after a reload (a fresh app on the same data dir)
    c2 = TestClient(create_app(settings, backend=FakeBackend()))
    assert c2.get(f"{URL}/{tid}").json()["head"]["settings"]["layout"]["headline"]["dx"] == 120
    assert c2.post(f"{URL}/{tid}/undo").status_code == 200


def test_controls_source_is_limited_to_controls_and_drag(settings):
    c, tid, _ = _tpl(settings)
    st = _settings(c, tid)
    for ok in ("controls", "drag"):
        assert c.put(f"{URL}/{tid}/controls", json={"settings": st, "source": ok}).status_code == 200
    assert c.put(f"{URL}/{tid}/controls", json={"settings": st, "source": "ai_edit"}).status_code == 422


# Criterion: an AI chat revision that moves elements is one undo step and the elements return.
def test_ai_relayout_is_one_undo_step(settings):
    patch = json.dumps({"layout": {"headline": {"dx": 200, "dy": 100}}})
    c, tid, backend = _tpl(settings, good_answer(settings_patch=patch))
    r = c.post(f"{URL}/{tid}/chat", json={"message": "move the headline", "history": []})
    assert r.status_code == 200, r.text
    assert _settings(c, tid)["layout"]["headline"]["dx"] == 200
    assert "layout" in json.dumps(backend.requests[-1].__dict__, default=str)  # AI is told the layout schema
    c.post(f"{URL}/{tid}/undo")
    assert _settings(c, tid).get("layout", {}) == {}


# Decision: resizing text makes a slot fixed-size; the font is one value; shrink-to-fit restores a range.
def test_fixed_slot_requires_one_font_size(settings):
    c, tid, _ = _tpl(settings)
    st = _settings(c, tid)
    st["slots"]["headline"].update(fit="fixed", max_size=80, min_size=80)
    assert c.put(f"{URL}/{tid}/controls", json={"settings": st}).status_code == 200
    st["slots"]["headline"].update(min_size=40)  # a fixed slot cannot carry a range
    assert c.put(f"{URL}/{tid}/controls", json={"settings": st}).status_code == 422


# Criterion: a box too small for its text fails the stress test, and save-anyway still works.
def test_small_box_fails_stress_but_save_anyway_works(settings):
    c, tid, _ = _tpl(settings)
    st = _settings(c, tid)
    st["slots"]["headline"].update(fit="fixed", max_size=100, min_size=100)
    st["layout"] = {"headline": {"dx": 0, "dy": 0, "w": 120, "h": 60}}
    _put(c, tid, st, source="drag")
    assert _settings(c, tid)["layout"]["headline"]["w"] == 120  # the box was stored, not ignored
    r = c.post(f"{URL}/{tid}/save", json={"name": "N"})
    assert r.status_code == 422 and r.json()["detail"]["stress"]["fit_issues"]
    ok = c.post(f"{URL}/{tid}/save", json={"name": "N", "force": True})
    assert ok.status_code == 200 and ok.json()["template"]["status"] == "active"


def test_history_is_pruned_to_100_revisions_and_redo_still_works(settings):
    c, tid, _ = _tpl(settings)
    st = _settings(c, tid)
    for i in range(110):
        st["layout"] = {"headline": {"dx": i, "dy": 0}}
        state = _put(c, tid, st, source="drag")
    assert len(state["history"]) <= 100
    assert state["head"]["settings"]["layout"]["headline"]["dx"] == 109
    c.post(f"{URL}/{tid}/undo")
    assert c.post(f"{URL}/{tid}/redo").json()["head"]["settings"]["layout"]["headline"]["dx"] == 109


# Criterion: templates saved before this change open and compile unchanged.
def test_old_templates_compile_without_layout_css(pinespin):
    seed = load_seed_parts()
    st = TemplateSettings.model_validate(seed["settings"])
    assert st.layout == {} and st.slots["headline"].fit == "shrink"
    base = dict(html=seed["html"], css=seed["css"], values={"headline": "H", "cta": "C"}, colors=pinespin.color_set())
    plain = compile_document(CompileInput(settings=st, **base))
    assert "translate(" not in plain.split('[data-slot="headline"]')[1].split("}")[0]
    st.layout = {"headline": ElementLayout(dx=30, dy=-10, w=400, h=200)}
    moved = compile_document(CompileInput(settings=st, **base))
    rule = moved.split('[data-slot="headline"]{')[-1].split("}")[0]
    assert "translate(30px,-10px)" in rule.replace(" ", "") and "width:400px" in rule and "height:200px" in rule


def test_logo_and_product_offsets_stack_on_existing_placement(pinespin):
    seed = load_seed_parts()
    st = TemplateSettings.model_validate(seed["settings"])
    st.logo.offset_x, st.logo.offset_y = 15, 25
    out = compile_document(CompileInput(html=seed["html"], css=seed["css"], settings=st,
                                        values={"headline": "H", "cta": "C"}, colors=pinespin.color_set(),
                                        logo=pinespin.logo_path))
    assert "15px" in out.split('[data-slot="logo"]{')[1].split("}")[0]


# Decision 5: global aid values, defaults until saved, integer ranges.
LAYOUT_DEFAULTS = {"snap_px": 8, "nudge_px": 1, "nudge_shift_px": 10, "min_box_px": 40, "safe_margin_px": 40}


def test_layout_aids_defaults_persist_and_validate(client):
    assert client.get("/api/settings/layout-aids").json() == LAYOUT_DEFAULTS
    new = {**LAYOUT_DEFAULTS, "snap_px": 12, "nudge_shift_px": 20}
    assert client.put("/api/settings/layout-aids", json=new).status_code == 200
    assert client.get("/api/settings/layout-aids").json() == new
    for bad in (-1, 2.5, "x", 100000):
        assert client.put("/api/settings/layout-aids", json={**LAYOUT_DEFAULTS, "snap_px": bad}).status_code == 422
    assert client.get("/api/settings/layout-aids").json() == new
