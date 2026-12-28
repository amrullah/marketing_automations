"""Unit tests: wording that gives poor results (ADR 0013 #3). The prompts are the 20 of the sample prompt analysis."""

import re
from pathlib import Path

import pytest

from marketing_automations.builder.wording import check_wording
from marketing_automations.design.guided import check_inputs
from tests.conftest import REPO_ROOT

DOC = REPO_ROOT / "docs/research/2026-12-28-sample-prompt-analysis.md"
PROMPTS = dict(re.findall(r"^(\d+)\. (.+)$", Path(DOC).read_text().split("## Appendix")[1], re.M))

# Prompt number -> {kind: wordings}. A kind that is left out must not be found.
EXPECTED = {
    1: {"camera": ["editorial product photography style", "85mm lens", "shallow depth of field"],
        "absence": ["no text, no logos, no watermarks"], "colour": ["black", "gold"],
        "area": ["vast negative space in the upper right"]},
    2: {"camera": ["shot on medium format film", "fine grain"], "absence": ["no text, no logos"],
        "colour": ["champagne-colored"], "area": ["empty space in the center"]},
    3: {"camera": ["8k render"], "absence": ["no objects, no text"], "colour": ["obsidian-to-charcoal", "faint amber"]},
    4: {"camera": ["soft bokeh", "35mm lens"], "absence": ["no people, no text, no logos"], "colour": ["amber"],
        "place": ["empty luxury terrace", "blurred city skyline"]},
    5: {"absence": ["no text, no logos"], "colour": ["deep emerald"], "area": ["empty space on the left third"]},
    6: {"camera": ["3D render", "octane"], "absence": ["no text, no logos"], "colour": ["grey"],
        "area": ["ample empty space above"]},
    7: {"camera": ["3D render"], "absence": ["no text, no logos"], "colour": ["blue-white"],
        "area": ["large empty area in the center"]},
    8: {"camera": ["wide-angle"], "absence": ["no people, no text, no logos"], "colour": ["deep plum and burnt orange"],
        "place": ["empty desert"], "area": ["vast negative space in the upper half"]},
    9: {"camera": ["macro lens"], "absence": ["no text, no logos"], "colour": ["black"],
        "area": ["empty space in the upper right"]},
    10: {"camera": ["editorial interior photography"], "absence": ["no text, no logos"], "colour": ["ivory"]},
    11: {"absence": ["no objects, no text, no logos"], "colour": ["deep midnight blue", "faint silver"],
         "area": ["centered empty space"]},
    12: {"camera": ["50mm lens"], "absence": ["no text, no logos"], "area": ["empty space in the lower half"]},
    13: {"camera": ["3D render"], "absence": ["no text, no logos"], "colour": ["gold"],
         "area": ["clean empty space in the upper third"]},
    14: {"camera": ["architectural photography"], "absence": ["no people, no text, no logos"],
         "place": ["empty penthouse", "blurred dusk skyline"]},
    15: {"camera": ["85mm lens"], "absence": ["no text, no logos"], "colour": ["charcoal"]},
    16: {"absence": ["no text, no logos"], "colour": ["pearl-white"], "area": ["clean empty center"]},
    17: {"camera": ["wide-angle"], "absence": ["no people, no text, no logos"], "colour": ["deep emerald"],
         "place": ["empty infinity pool"], "area": ["negative space in the upper sky area"]},
    18: {"camera": ["macro photography"], "absence": ["no text, no logos"], "colour": ["bronze"],
         "area": ["empty space in the center"]},
    19: {"absence": ["no people, no text, no logos"], "colour": ["muted sage and grey"], "place": ["soft-focus misty forest"],
         "area": ["vast negative space in the upper half"]},
    20: {"absence": ["no text, no logos"], "area": ["empty space in the upper right"]},
}

HARMLESS = [
    "The gold standard in wallets", "Fresh orange juice for summer", "A Black Friday sale", "Plenty of white space",
    "A silver lining for travellers", "Champagne brunch offer", "Rose's bakery, calm and friendly", "A golden rule",
    "Green energy for your home", "Red carpet event", "Kitchen knives, clean and simple", "Beach towels for the family",
    "An office chair that lasts", "A calm, premium look with the product centred and a soft shadow", "wallet ad",
    "8k customers trust us", "Contact lens subscription", "A photography course", "No text over the product",
    "There is no better wallet", "Our city tour", "Leave some room around the headline", "Forest honey",
    "A mint tea launch", "Wine tasting", "Warm and inviting", "Bold headline at the top", "",
]


def wordings(text):
    out = {}
    for f in check_wording(text):
        out.setdefault(f["kind"], []).append(f["wording"])
    return out


@pytest.mark.parametrize("number", range(1, 21))
def test_sample_prompts(number):
    assert wordings(PROMPTS[str(number)]) == EXPECTED[number]


@pytest.mark.parametrize("text", HARMLESS)
def test_harmless_phrases_are_not_flagged(text):
    assert check_wording(text) == []


@pytest.mark.parametrize("text, kind, wording", [
    ("85MM LENS", "camera", "85MM LENS"), ("octane", "camera", "octane"), ("in 8K, please", "camera", "8K"),
    ("without any logos", "absence", "without any logos"), ("no objects", "absence", "no objects"),
    ("a navy card", "colour", "navy"), ("rose background", "colour", "rose"), ("colour it #FF8800", "colour", "#FF8800"),
    ("luxury terrace", "place", "luxury terrace"), ("a kitchen background", "place", "kitchen"),
    ("empty left third", "area", "empty left third"), ("keep the top half empty", "area", "top half empty")])
def test_single_findings(text, kind, wording):
    assert wordings(text) == {kind: [wording]}


def test_findings_give_place_reason_and_fix():
    text = "calm, deep emerald velvet, 8k"
    found = check_wording(text)
    assert [text[f["start"]:f["end"]] for f in found] == ["deep emerald", "8k"] == [f["wording"] for f in found]
    assert all(f["reason"] and f["fix"]["label"] and f["fix"]["sets"] == {} for f in found)
    assert [f["fix"]["text"] for f in found] == ["calm, velvet, 8k", "calm, deep emerald velvet"]


@pytest.mark.parametrize("text, fixed, sets", [
    ("85mm lens, no text", "no text", {}),
    ("empty left third", "", {"placement": "left"}),
    ("Velvet, empty space on the left third for copy, calm", "Velvet, calm", {"placement": "left"}),
    ("calm, negative space in the upper half", "calm", {"placement": "top"}),
    ("clean empty center", "", {"placement": "centre"}),
    ("An empty luxury terrace, calm", "An abstract background, calm", {"background": "landscape"}),
    ("A luxury terrace at dusk", "An abstract background at dusk", {"background": "landscape"})])
def test_what_a_fix_does(text, fixed, sets):
    fix = check_wording(text)[0]["fix"]
    assert (fix["text"], fix["sets"]) == (fixed, sets)
    assert check_inputs(sets, "offer_sale") == sets


def test_fixing_everything_leaves_nothing_to_find():
    for prompt in PROMPTS.values():
        for _ in range(20):
            found = check_wording(prompt)
            if not found:
                break
            prompt = found[0]["fix"]["text"]
        assert check_wording(prompt) == [], prompt
