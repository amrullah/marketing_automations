"""Unit tests: guided inputs, tag matching, the request text and the tone swap (ADR 0013 #1, #2, #4, #5)."""

from collections import Counter

import pytest

from marketing_automations.builder.request import build_request, round_changes
from marketing_automations.design.colors import MUTED_MIX, SURFACE_MIX, mix, preset, resolve
from marketing_automations.design.fields import CATALOG, STYLES
from marketing_automations.design.guided import INPUTS, InvalidInput, check_inputs, match_tag, normalise, theme_hints
from marketing_automations.design.models import TemplateSettings
from marketing_automations.storage.references import normalise_tag

LIGHT = {"primary": "#1F3A5F", "secondary": "#E4ECF5", "accent": "#E4572E", "background": "#FFFFFF", "text": "#1B1B1F"}


# ---- the tone swap

def test_dark_uses_the_darker_of_background_and_text():
    colors = resolve(LIGHT, {"surface": "#EEEEEE", "muted_text": "#777777", "on_primary": "#FAFAFA"})
    dark = colors.with_tone("dark").colors
    assert (dark["background"], dark["text"]) == ("#1B1B1F", "#FFFFFF")
    assert dark["surface"] == mix("#1B1B1F", "#FFFFFF", SURFACE_MIX)  # the brand's overrides are for the other tone
    assert dark["muted_text"] == mix("#FFFFFF", "#1B1B1F", MUTED_MIX)
    assert all(dark[r] == colors.colors[r] for r in ("primary", "secondary", "accent", "on_primary", "on_accent"))


@pytest.mark.parametrize("palette, tone", [("light", "light"), ("dark", "dark"), ("light", "follow"), ("dark", "follow")])
def test_a_brand_that_already_has_the_tone_is_unchanged(palette, tone):
    assert preset(palette).with_tone(tone) == preset(palette)


def test_own_overrides_stay_when_nothing_is_swapped():
    assert resolve(LIGHT, {"surface": "#EEEEEE"}).with_tone("light").colors["surface"] == "#EEEEEE"


def test_tone_setting_defaults_to_the_brand():
    assert TemplateSettings().tone == "follow"
    with pytest.raises(ValueError):
        TemplateSettings(tone="sepia")


# ---- the registry

def test_registry_ids_and_fields_are_valid():
    assert [i.id for i in INPUTS] == ["mood", "look", "background", "light", "tone", "focus", "placement"]
    for i in INPUTS:
        assert len({o.id for o in i.options}) == len(i.options)
        assert all(o.label and o.wording for o in i.options)
    assert all(o.field in CATALOG for i in INPUTS if i.id == "focus" for o in i.options)
    assert all(check_inputs({"focus": "product"}, style) for style in STYLES)


def test_a_tag_word_belongs_to_one_option():
    words = Counter(w for i in INPUTS for o in i.options for w in o.tags)
    assert [w for w, n in words.items() if n > 1] == []
    assert all(w == normalise_tag(w) for w in words)


@pytest.mark.parametrize("tag, expected", [
    ("calm", ("mood", "calm")), ("  CALM ", ("mood", "calm")), ("podium", ("background", "podium")),
    ("stage", ("background", "podium")), ("Podium or stage", ("background", "podium")), ("3d-like", ("look", "3d")),
    ("dark", ("tone", "dark")), ("leather", None), ("", None)])
def test_match_tag(tag, expected):
    assert match_tag(tag) == expected


def test_every_option_matches_its_own_label():
    for i in INPUTS:
        for o in i.options:
            assert match_tag(o.label) == (i.id, o.id)


def test_theme_hints_leave_out_the_tag_of_a_chosen_option():
    assert theme_hints(["calm", "leather"], {"mood": "calm"}) == ["leather"]
    assert theme_hints(["calm", "leather"], {"mood": "warm"}) == ["calm", "leather"]
    assert theme_hints(["calm"], {}) == ["calm"]


def test_inputs_are_checked():
    assert normalise({"mood": "calm", "light": None, "tone": ""}) == {"mood": "calm"}
    with pytest.raises(InvalidInput):
        check_inputs({"smell": "calm"}, "offer_sale")
    with pytest.raises(InvalidInput):
        check_inputs({"mood": "angry"}, "offer_sale")
    with pytest.raises(InvalidInput, match="Quote"):
        check_inputs({"focus": "quote"}, "offer_sale")
    assert check_inputs({"focus": "quote", "mood": None}, "social_proof") == {"focus": "quote"}


# ---- the request

def _request(**over):
    return build_request(**{"style": "offer_sale", "inputs": {}, "tags": [], "free_text": "", "has_reference": False,
                            **over})


def _sections(text):
    names = ("CONTENT", "LAYOUT", "LOOK")
    at = [text.index(n) for n in names] + [len(text)]
    assert at == sorted(at)
    return {n: text[a:b] for n, a, b in zip(names, at, at[1:])}


def test_request_has_three_sections_and_names_the_fields():
    s = _sections(_request())
    assert "Offer / sale (offer_sale)" in s["CONTENT"]
    for field in ("Product image", "Offer", "Promo code", "Call to action"):
        assert field in s["CONTENT"]


def test_each_input_lands_in_its_section():
    s = _sections(_request(inputs={"focus": "offer", "placement": "left", "mood": "calm", "tone": "dark"}))
    assert "Main focus: offer" in s["CONTENT"]
    assert "Text placement: left" in s["LAYOUT"]
    assert "Mood: calm" in s["LOOK"] and "Tone: always dark" in s["LOOK"]


def test_priority_line_names_only_what_is_there():
    line = lambda **o: next((x for x in _request(**o).splitlines() if "priority" in x), "")  # noqa: E731
    assert line(free_text="x", tags=["leather"], has_reference=True) == ""
    assert line(inputs={"mood": "calm"}) == ""  # nothing it could conflict with
    only_text = line(inputs={"mood": "calm"}, free_text="x")
    assert "notes" in only_text and "reference" not in only_text and "theme" not in only_text
    full = line(inputs={"mood": "calm", "light": "even"}, free_text="x", tags=["leather"], has_reference=True)
    assert all(w in full for w in ("mood", "light", "notes", "themes", "reference image"))


def test_free_text_is_kept_as_written():
    assert "“Quiet  luxury”, please" in _request(free_text=" “Quiet  luxury”, please ")


# ---- what changed between rounds

def _round(**over):
    return {"inputs": {}, "tags_used": [], "tags_removed": [], "free_text": "", **over}


@pytest.mark.parametrize("before, after, expected", [
    (_round(tags_used=["leather"]), _round(tags_removed=["leather"], inputs={"light": "spotlight"}),
     ["Removed: leather", "Light: spotlight"]),
    (_round(tags_removed=["leather"]), _round(tags_used=["leather"]), ["Put back: leather"]),
    (_round(inputs={"mood": "calm"}), _round(), ["Mood: let the AI decide"]),
    (_round(inputs={"mood": "calm"}), _round(inputs={"mood": "warm"}), ["Mood: warm"]),
    (_round(free_text="a"), _round(free_text="b"), ["Description changed"]),
    (_round(), _round(), ["Same request"]),
])
def test_round_changes(before, after, expected):
    assert round_changes(before, after) == expected
