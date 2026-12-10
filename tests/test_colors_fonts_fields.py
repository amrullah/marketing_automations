import pytest

from marketing_automations.builder import colors, fields, fonts


def test_contrast_known_values():
    assert colors.contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert colors.contrast_ratio("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.02)


def test_required_ratio_threshold():
    assert colors.required_ratio(24) == 3.0
    assert colors.required_ratio(23.9) == 4.5


def test_mix_endpoints():
    assert colors.mix("#000000", "#FFFFFF", 0) == "#000000"
    assert colors.mix("#000000", "#FFFFFF", 1) == "#FFFFFF"
    assert colors.mix("#000000", "#FFFFFF", 0.5) == "#808080"


def test_derivation_picks_readable_on_colours():
    cs = colors.resolve(colors.PRESET_PALETTES["light"]).colors
    assert colors.contrast_ratio(cs["primary"], cs["on_primary"]) >= 4.5
    assert cs["on_primary"] in {"#FFFFFF", cs["background"], cs["text"], "#000000"}
    assert cs["surface"] == colors.mix(cs["background"], cs["text"], colors.SURFACE_MIX)


def test_override_wins_and_only_derived_allowed():
    cs = colors.resolve(colors.PRESET_PALETTES["light"], {"surface": "#123456"})
    assert cs.colors["surface"] == "#123456"
    with pytest.raises(ValueError):
        colors.resolve(colors.PRESET_PALETTES["light"], {"primary": "#123456"})


def test_missing_core_role_and_bad_hex():
    with pytest.raises(ValueError):
        colors.resolve({"primary": "#000000"})
    with pytest.raises(ValueError):
        colors.parse_hex("red")


def test_all_presets_resolve_and_css_vars():
    assert set(colors.PRESET_PALETTES) == {"light", "dark", "saturated", "pastel", "monochrome"}
    for name in colors.PRESET_PALETTES:
        css = colors.preset(name).css_vars()
        assert "--color-on-primary:" in css and "--color-muted-text:" in css


def test_font_resolution_order():
    assert fonts.resolve_font_id("lora", True, "inter") == "lora"
    assert fonts.resolve_font_id("lora", False, "inter") == "inter"
    assert fonts.resolve_font_id("lora", False, None) == "lora"


def test_font_catalog_files_exist_and_size():
    cat = fonts.catalog()
    assert 30 <= len(cat) <= 50
    assert {f.category for f in cat.values()} == {"serif", "sans", "script", "display"}
    for f in cat.values():
        assert f.file(400).is_file() and f.file(700).is_file()
    assert fonts.get("anton").closest_weight(700) == 400
    with pytest.raises(KeyError):
        fonts.get("comic-sans")


def test_field_catalog():
    assert "product_image" in fields.CATALOG and len(fields.CATALOG) == 13
    assert fields.star_glyphs(4) == "★★★★☆"
    assert fields.clamp_max_chars("cta", 999) == 24
    assert fields.clamp_max_chars("cta", None) == 20


@pytest.mark.parametrize("key", [k for k in fields.CATALOG if fields.CATALOG[k].kind == "text"])
def test_sample_text_respects_max(key):
    for mode in ("short", "long", "max"):
        assert len(fields.sample_text(key, mode, 30)) <= 30
    assert len(fields.sample_text(key, "max", 30)) == 30
