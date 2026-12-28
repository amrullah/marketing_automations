"""Fake first drafts that lack some of the Minimal product style's fields, built from the seed design."""

import json

from marketing_automations.builder.seed import load_seed_parts
from tests.fakes import good_answer

_SEED = load_seed_parts()


def without(*fields: str, **over) -> dict:
    """A rule-abiding design with these fields' elements left out."""
    lines = {
        "cta": '<div class="cta"><div class="cta-text" data-slot="cta"></div></div>',
        "offer": '<div class="offer" data-optional="offer"><div class="offer-text" data-slot="offer"></div></div>',
        "product_image": '<div class="hero"><img data-slot="product_image" alt="Product"></div>',
    }
    html = _SEED["html"]
    for field in fields:
        assert lines[field] in html
        html = html.replace(lines[field], "")
    return good_answer(html=html, **over)


def hidden_image(wrapper: str = "product_image", **over) -> dict:
    """The product image is in the design, inside an optional element that is switched off."""
    html = _SEED["html"].replace('<div class="hero">', f'<div class="hero" data-optional="{wrapper}">')
    assert html != _SEED["html"]
    return good_answer(html=html, settings_patch=json.dumps({**_SEED["settings"], "hidden": [wrapper]}), **over)
