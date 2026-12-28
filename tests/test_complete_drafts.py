"""Unit tests: what a first draft must contain, how the retry asks for it, and what the notice covers."""

from marketing_automations.ai import prompts
from marketing_automations.design.completeness import add_message, missing_fields, still_missing

HTML = ('<div class="canvas"><img data-slot="logo"><div data-slot="offer"></div>'
        '<div data-slot="promo_code"></div><div data-optional="photo"><div><img data-slot="product_image"></div></div>'
        '<div data-slot="cta" data-optional></div></div>')


def test_all_of_the_styles_fields_present_and_visible():
    assert missing_fields(HTML, {"hidden": []}, "offer_sale") == []


def test_absent_fields_are_listed_in_the_styles_order():
    assert missing_fields('<div class="canvas"><div data-slot="offer"></div></div>', {}, "offer_sale") == [
        "product_image", "promo_code", "cta"]


def test_a_hidden_wrapper_or_slot_counts_as_missing():
    assert missing_fields(HTML, {"hidden": ["photo", "cta"]}, "offer_sale") == ["product_image", "cta"]


def test_an_unknown_style_requires_nothing():
    assert missing_fields("h", {}, "sty") == []


def test_still_missing_drops_a_field_that_any_later_version_had():
    assert still_missing(["cta", "offer"], [["cta", "offer"], ["offer"]]) == ["offer"]
    assert still_missing(["cta"], []) == ["cta"]
    assert still_missing([], [["cta"]]) == []


def test_suggested_message_names_every_missing_field():
    assert add_message(["product_image"]) == (
        "Add a product image in the open space. Keep the background and make sure it doesn't cover any text.")
    assert add_message(["offer", "benefit_1", "cta"]) == (
        "Add an offer, benefit 1 and a call to action in the open space. Keep the background and make sure "
        "nothing covers any text.")


def test_retry_text_asks_for_the_missing_fields():
    text = prompts.round_request_text(style="offer_sale", request="calm", current=None, missing=["product_image", "cta"])
    assert "left out or hid" in text and "Product image (product_image)" in text and "Call to action (cta)" in text
    assert "broke the contract" not in text


def test_system_prompt_requires_the_styles_fields_on_a_first_draft():
    text = prompts.system_prompt()
    assert "Typical fields" not in text and "Required fields: product_image, headline, offer, cta" in text
    assert "For a first draft, the request describes the look and mood; the style decides the content." in text
