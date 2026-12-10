from marketing_automations.brand.loader import load_brand
from marketing_automations.builder.compiler import CompileInput, compile_document
from marketing_automations.builder.models import TemplateSettings
from marketing_automations.builder.seed import load_seed_parts
from tests.conftest import REPO_ROOT


def _compile(corner):
    seed = load_seed_parts()
    st = TemplateSettings.model_validate(seed["settings"])
    st.logo.corner = corner
    brand = load_brand("wineskin", REPO_ROOT / "clients")
    return compile_document(CompileInput(
        html=seed["html"], css=seed["css"], settings=st, values={"headline": "H", "cta": "C"},
        colors=brand.color_set(), logo=brand.logo_path))


def test_logo_slot_gets_corner_css_without_a_catalog_entry():
    out = _compile("bottom_right")
    assert 'data-slot="logo"' in out and "logo.svg" in out
    assert '[data-slot="logo"]{position:absolute;bottom:72px;right:72px;top:auto;left:auto;' in out
