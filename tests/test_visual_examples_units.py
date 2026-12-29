"""Unit tests: the examples only explain, so the request stays as it was."""

import itertools
import re
from pathlib import Path

import pytest

from marketing_automations.builder.request import build_request
from marketing_automations.design.colors import preset

# AC12: the request wording as it was before the examples.
LINES = {
    ("mood", "calm"): "Mood: calm. Quiet, balanced and uncluttered, with gentle transitions.",
    ("mood", "opulent"): "Mood: opulent. Rich and premium, with refined details and depth.",
    ("mood", "moody"): "Mood: moody. Deep shadows and strong light-dark contrast, a little mysterious.",
    ("mood", "futuristic"): "Mood: futuristic. Sleek, precise and technological.",
    ("mood", "warm"): "Mood: warm. Inviting and friendly, with soft shapes and light.",
    ("mood", "industrial"): "Mood: industrial. Raw, solid and functional, with sturdy shapes.",
    ("mood", "playful"): "Mood: playful. Light-hearted, with lively shapes and rhythm.",
    ("mood", "energetic"): "Mood: energetic. Dynamic, with diagonals, movement and strong scale.",
    ("look", "minimal"): "Visual look: minimal. Few elements, generous space, no decoration without a purpose.",
    ("look", "editorial"): "Visual look: editorial. Like a magazine page, with refined type and a clear grid.",
    ("look", "geometric"): "Visual look: geometric. Built from clear circles, lines and blocks.",
    ("look", "3d"): "Visual look: 3D-like. Layered shapes with highlights and shadows that suggest depth.",
    ("background", "plain"): "Background: plain. One flat colour.",
    ("background", "gradient"): "Background: gradient. A smooth blend between related tones.",
    ("background", "glass"): "Background: glass panels. Translucent, frosted panels layered behind the content.",
    ("background", "folds"): "Background: soft folds. Gentle, fabric-like folds drawn with gradients.",
    ("background", "metal"): "Background: brushed metal. A fine-lined metallic sheen drawn with gradients.",
    ("background", "podium"): "Background: podium or stage. A simple platform that the product stands on.",
    ("background", "landscape"): "Background: abstract landscape. Layered, abstract horizon shapes, not a real place.",
    ("light", "even"): "Light: even. Flat and uniform, without visible shadows.",
    ("light", "glow"): "Light: soft glow. A gentle halo of light behind the main element.",
    ("light", "side"): "Light: side light. Light from one side, with shadows falling to the other.",
    ("light", "spotlight"): "Light: spotlight. A focused pool of light on the main element.",
    ("light", "streak"): "Light: light streak. One narrow band of light across the background.",
    ("tone", "follow"): "Tone: follow the brand. Light or dark, whatever the brand's own background is.",
    ("tone", "light"): "Tone: always light. The background role is light and the text role dark, for every brand.",
    ("tone", "dark"): "Tone: always dark. The background role is dark and the text role light, for every brand.",
}


def _request(inputs):
    return build_request(style="minimal_product", inputs=inputs, tags=[], free_text="", has_reference=False)


@pytest.mark.parametrize("choice", LINES, ids="-".join)
def test_ac12_each_option_is_asked_for_as_before(choice):
    assert LINES[choice] in _request(dict([choice])).split("\n")


def test_ac12_the_whole_request_is_as_before():
    inputs = {"mood": "futuristic", "look": "3d", "background": "glass", "light": "side", "tone": "dark"}
    look = "\n".join(LINES[c] for c in inputs.items())
    before = _request({})
    assert before.endswith("LOOK\nYour choice, fitting the style.")
    assert _request(inputs) == before.replace("Your choice, fitting the style.", look)


def test_the_drawings_use_the_sample_palettes():
    """The drawings' colours are CSS variables; they must be the light and dark sample palettes, tone swaps included."""
    css = (Path(__file__).parents[1] / "src/marketing_automations/static/common/examples.css").read_text()
    for name, tone in itertools.product(("light", "dark"), ("follow", "light", "dark")):
        rule = re.search(r"\.ad\.%s-%s\b[^{]*\{([^}]*)\}" % (name, tone), css)
        assert rule, f"no colours for the {name} brand with tone {tone}"
        colors = preset(name).with_tone(tone).colors
        for role in ("background", "text", "surface", "primary", "secondary", "accent", "on_accent"):
            assert f"--color-{role.replace('_', '-')}: {colors[role]};" in rule.group(1), f"{name}-{tone} {role}"
