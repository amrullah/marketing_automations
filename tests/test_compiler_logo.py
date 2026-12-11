from marketing_automations.builder.compiler import CompileInput, compile_document
from marketing_automations.builder.models import TemplateSettings
from marketing_automations.builder.seed import load_seed_parts


def _compile(corner, brand):
    seed = load_seed_parts()
    st = TemplateSettings.model_validate(seed["settings"])
    st.logo.corner = corner
    return compile_document(CompileInput(
        html=seed["html"], css=seed["css"], settings=st, values={"headline": "H", "cta": "C"},
        colors=brand.color_set(), logo=brand.logo_path))


def test_logo_slot_gets_corner_css_without_a_catalog_entry(pinespin):
    out = _compile("bottom_right", pinespin)
    assert 'data-slot="logo"' in out and pinespin.logo_path.name in out
    assert '[data-slot="logo"]{position:absolute;bottom:72px;right:72px;top:auto;left:auto;' in out
