"""Loading a brand for generation (was clients/<id>/brand.json; now the current revision in the database)."""

import pytest

from marketing_automations.brand.models import BrandFonts
from marketing_automations.brand.resolve import BrandError, BrandNotAvailable, load_brand, resolve_values
from marketing_automations.storage.brand_io import BrandImportError, _validate


def test_loads_pinespin(pinespin):
    assert pinespin.name == "Pinespin"
    assert pinespin.logo_uri.startswith("file://")
    assert pinespin.template_context()["colors"]["background"] == "#F4EBDD"
    assert pinespin.revision_id


@pytest.mark.parametrize("bad_id", ["../pinespin", "Wine Skin", "", "a/b"])
def test_rejects_unsafe_brand_ids(brand_repo, settings, bad_id):
    with pytest.raises(BrandNotAvailable):
        load_brand(brand_repo, settings, bad_id)


def test_unknown_brand(brand_repo, settings):
    with pytest.raises(BrandNotAvailable):
        load_brand(brand_repo, settings, "nope")


def _values(pinespin, **over):
    rev = {"colors": pinespin.colors.model_dump(), "fonts": {}, "logo_uri": "brands/pinespin/logo-x.svg"}
    rev.update(over)
    return rev


def test_missing_logo_fails_clearly(settings, pinespin):
    with pytest.raises(BrandError, match="logo"):
        resolve_values(settings, brand_id="acme", name="Acme", **_values(pinespin, logo_uri="brands/acme/missing.svg"))


def test_logo_path_cannot_escape_media_root(settings, pinespin):
    with pytest.raises(BrandError, match="logo"):
        resolve_values(settings, brand_id="acme", name="Acme", **_values(pinespin, logo_uri="../runs.db"))


def test_invalid_hex_colour(settings, pinespin):
    colors = {**pinespin.colors.model_dump(), "accent": "red"}
    with pytest.raises(BrandError, match="hex"):
        resolve_values(settings, brand_id="acme", name="Acme", **_values(pinespin, colors=colors))


def test_brand_font_files_are_rejected_not_dropped():
    """Replaces test_missing_font_file_fails: font-file upload is gone (ADR 0003 #5)."""
    with pytest.raises(ValueError, match="font files are not supported"):
        BrandFonts.model_validate({"heading": {"family": "X", "file": "nope.ttf"}})
    with pytest.raises(BrandImportError, match="font files are not supported"):
        _validate({"format": 1, "name": "Acme", "colors": {
            "primary": "#111111", "secondary": "#222222", "accent": "#333333", "background": "#FFFFFF",
            "text": "#000000"}, "fonts": {"heading": {"family": "X", "file": "x.ttf"}}})


def test_unknown_curated_font_is_named():
    with pytest.raises(ValueError, match="not-a-font"):
        BrandFonts.model_validate({"body": "not-a-font"})
    assert BrandFonts.model_validate({"heading": {"font_id": "inter"}}).heading == "inter"


def test_retired_and_draft_brands_are_not_used_for_generation(brand_repo, settings):
    draft = brand_repo.create_draft("Unfinished Co")
    with pytest.raises(BrandNotAvailable, match="not finished"):
        load_brand(brand_repo, settings, draft.id)
    brand_repo.retire("pinespin")
    with pytest.raises(BrandNotAvailable, match="retired"):
        load_brand(brand_repo, settings, "pinespin")
