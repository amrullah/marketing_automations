"""Buttons and badges are the text slot itself, so they move as one.

Improvement: docs/improvements/2026-12-29-buttons-move-as-one.md. The drag itself is in test_decorated_slots_page.py.
"""

import json

from marketing_automations.ai import prompts
from marketing_automations.builder import contract
from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.rendering.renderer import Renderer
from tests.fakes import good_answer
from tests.test_builder_api import make_client, new_template

URL = "/api/builder/templates"
PROMO_MAX, PROMO_MIN = 64, 20

# A promo code badge built as the rule asks: the slot has the fill and draws its own "CODE" label.
BADGE_CSS = """
.hero { flex: none; height: 440px; }
.promo {
  position: absolute; left: 80px; top: 1080px; width: 440px; height: 110px; padding: 0 20px 0 140px;
  display: flex; align-items: center; white-space: nowrap;
  background: var(--color-primary); color: var(--color-on-primary);
}
.promo::before {
  content: "CODE"; position: absolute; left: 0; top: 0; width: 120px; height: 110px; line-height: 110px;
  font-size: 26px; text-align: center; background: var(--color-accent); color: var(--color-on-accent);
}
"""


def badge_answer(badge='<div class="promo" data-slot="promo_code"></div>', css=BADGE_CSS) -> dict:
    """The seed design plus a promo code badge."""
    seed = load_seed_parts()
    end = seed["html"].rindex("</div>")
    patch = {**seed["settings"], "slots": {
        **seed["settings"]["slots"],
        "promo_code": {"font_role": "body", "max_size": PROMO_MAX, "min_size": PROMO_MIN, "weight": 700}}}
    return good_answer(
        html=seed["html"][:end] + badge + seed["html"][end:], css=seed["css"] + css, settings_patch=json.dumps(patch),
        fields=[*good_answer()["fields"], {"key": "promo_code", "max_chars": 20}])


def rule_in(prompt: str) -> str:
    """The section about buttons and badges."""
    heading = "# Buttons and badges"
    assert heading in prompt
    return " ".join(prompt.split(heading, 1)[1].split("\n# ", 1)[0].split())


# AC1: the rule reaches the model for first drafts and for chat changes.
def test_first_draft_and_chat_are_told_to_build_a_badge_as_the_slot(settings):
    c, backend = make_client(settings, good_answer(), good_answer())
    tid = new_template(c)["template"]["id"]
    assert c.post(f"{URL}/{tid}/chat", json={"message": "add a promo code", "history": []}).status_code == 200
    assert len(backend.requests) == 2
    for request in backend.requests:
        rule = rule_in(request.system)
        assert "is the text slot itself" in rule
        assert "fill, border, shadow and padding on the data-slot element, never on a wrapper" in rule
        assert "::before or ::after" in rule


# Task 1: what the rule covers, and what it leaves alone.
def test_the_rule_leaves_other_elements_and_shared_panels_alone():
    rule = rule_in(prompts.system_prompt())
    assert "first draft" in rule and "add or re-lay out" in rule
    assert "Do not rebuild other elements" in rule
    assert "panel that groups several slots is still allowed" in rule


# Approved with the test plan: dragging replaces a slot's transform (ADR 0006 #1), so a tilt would be lost.
def test_the_rule_forbids_transform_on_a_text_slot():
    assert "Never use transform on a text slot" in rule_in(prompts.system_prompt())


# AC2
def test_a_badge_slot_with_its_own_fill_and_label_passes_the_contract(settings):
    answer = badge_answer()
    assert contract.validate(answer["html"], answer["css"]) == []
    c, backend = make_client(settings, answer)
    head = new_template(c)["revision"]
    assert len(backend.requests) == 1  # accepted without a retry
    assert 'data-slot="promo_code"' in head["html"] and ".promo::before" in head["css"]


# AC4
def test_a_long_code_still_shrinks_to_fit_in_the_badge(settings, tmp_path):
    c, _ = make_client(settings, badge_answer())
    tid = new_template(c)["template"]["id"]
    sizes = {}
    with Renderer() as r:
        for mode in ("short", "max"):
            doc = tmp_path / f"{mode}.html"
            doc.write_text(c.post(f"{URL}/{tid}/preview", json={"mode": mode}).text, encoding="utf-8")
            fit = next(f for f in r.render(doc, tmp_path / f"{mode}.png", (1080, 1350)).fit if f.name == "promo_code")
            assert fit.fits
            sizes[mode] = fit.font_size
    assert PROMO_MIN <= sizes["max"] < sizes["short"] <= PROMO_MAX
    saved = c.post(f"{URL}/{tid}/save", json={"name": "Badge"})
    assert saved.status_code == 200 and saved.json()["stress"]["passed"], saved.text
