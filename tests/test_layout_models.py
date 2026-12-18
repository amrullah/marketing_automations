"""Unit tests: layout and fit settings (ADR 0006 #1-#3)."""

import pytest
from pydantic import ValidationError

from marketing_automations.builder.models import ElementLayout, SlotSettings, TemplateSettings


def test_layout_defaults_empty_and_keys_must_be_text_slots():
    assert TemplateSettings().layout == {}
    assert TemplateSettings(layout={"headline": {"dx": 5, "dy": -3}}).layout["headline"] == ElementLayout(dx=5, dy=-3)
    with pytest.raises(ValidationError):
        TemplateSettings(layout={"product_image": {"dx": 1, "dy": 1}})


def test_layout_box_is_optional_and_positive():
    assert ElementLayout(dx=0, dy=0).w is None
    with pytest.raises(ValidationError):
        ElementLayout(dx=0, dy=0, w=0)


def test_fit_defaults_to_shrink_and_fixed_needs_one_size():
    assert SlotSettings().fit == "shrink"
    SlotSettings(fit="fixed", max_size=60, min_size=60)
    with pytest.raises(ValidationError):
        SlotSettings(fit="fixed", max_size=60, min_size=30)


def test_logo_offsets_default_zero():
    st = TemplateSettings()
    assert (st.logo.offset_x, st.logo.offset_y) == (0, 0)
