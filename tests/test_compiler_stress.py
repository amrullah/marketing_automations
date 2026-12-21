import pytest
from PIL import Image

from marketing_automations.builder import colors
from marketing_automations.builder.compiler import CompileInput, compile_document
from marketing_automations.builder.models import Manifest, TemplateSettings
from marketing_automations.builder.samples import sample_product
from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.builder.stress import run_stress_test, sample_values


@pytest.fixture
def seed():
    p = load_seed_parts()
    return p["html"], p["css"], TemplateSettings.model_validate(p["settings"]), Manifest.model_validate(p["manifest"])


def compile_seed(seed, tmp_path, values=None, settings=None, css=None, mode="file"):
    html, scss, st, _ = seed
    return compile_document(CompileInput(
        html=html, css=css or scss, settings=settings or st,
        values=values if values is not None else {"headline": "Hello", "cta": "Go", "offer": "10% off"},
        colors=colors.preset("light"), product_image=sample_product("cutout", tmp_path), asset_mode=mode,
    ))


def test_slots_filled_and_escaped(seed, tmp_path):
    out = compile_seed(seed, tmp_path, {"headline": "<script>alert(1)</script> & {{ 7*7 }}", "cta": "Go"})
    assert "<script>alert(1)</script>" not in out.split("</style>")[1].split("<script>")[0]
    assert "&lt;script&gt;" in out and "{{ 7*7 }}" in out
    assert 'data-fit="headline"' in out and 'data-max-size="104"' in out


def test_empty_optional_removed_and_hidden_removed(seed, tmp_path):
    assert 'data-slot="offer"' not in compile_seed(seed, tmp_path, {"headline": "H", "cta": "C", "offer": ""})
    st = seed[2].model_copy(update={"hidden": ["offer"]})
    assert 'data-slot="offer"' not in compile_seed(seed, tmp_path, {"headline": "H", "cta": "C", "offer": "x"}, settings=st)
    assert 'data-slot="offer"' in compile_seed(seed, tmp_path, {"headline": "H", "cta": "C", "offer": "x"})


def test_ai_css_is_layered_and_controls_are_not(seed, tmp_path):
    out = compile_seed(seed, tmp_path)
    assert "@layer base, ai;" in out and "@layer ai{" in out
    assert out.index("@layer ai{") < out.index('[data-slot="headline"]{font-family')


def test_data_mode_embeds_assets(seed, tmp_path):
    out = compile_seed(seed, tmp_path, mode="data")
    assert "file://" not in out and "data:font/woff2;base64" in out and "data:image/png;base64" in out


def test_logo_removed_without_brand_logo(seed, tmp_path):
    assert 'data-slot="logo"' not in compile_seed(seed, tmp_path)


def test_locked_font_ignores_brand(seed, tmp_path):
    from marketing_automations.builder.compiler import curated
    st = TemplateSettings.model_validate({**seed[2].model_dump(), "slots": {
        **seed[2].model_dump()["slots"],
        "headline": {**seed[2].model_dump()["slots"]["headline"], "font_locked": True, "locked_font_id": "anton"}}})
    html, css, _, _ = seed
    out = compile_document(CompileInput(
        html=html, css=css, settings=st, values={"headline": "x", "cta": "y"}, colors=colors.preset("light"),
        brand_fonts={"heading": curated("lora")}))
    assert '[data-slot="headline"]{font-family:"Anton"' in out
    assert '[data-slot="cta"]{font-family:var(--font-body)' in out
    assert '--font-heading:"Lora"' in out


def test_stress_test_passes_for_seed(seed, tmp_path):
    html, css, st, mf = seed
    res = run_stress_test(html=html, css=css, settings=st, manifest=mf, work_dir=tmp_path)
    assert res.passed, res.fit_issues
    assert len(res.shots) == 7
    for s in res.shots:
        assert Image.open(s.png).size == (1080, 1350)


def test_stress_test_detects_overflow(seed, tmp_path):
    html, css, st, mf = seed
    # Raise the minimum text size so long headlines cannot shrink enough to fit.
    bad = st.model_copy(deep=True)
    bad.slots["headline"].min_size = bad.slots["headline"].max_size = 300
    res = run_stress_test(html=html, css=css, settings=bad, manifest=mf, work_dir=tmp_path)
    assert not res.passed
    assert any("headline" in i for i in res.fit_issues)


def test_contrast_warning_does_not_block(seed, tmp_path):
    html, css, st, mf = seed
    bad_css = css + "\n.cta{background:var(--color-background);color:var(--color-background)}"
    res = run_stress_test(html=html, css=bad_css, settings=st, manifest=mf, work_dir=tmp_path)
    assert res.contrast_warnings and res.passed


def test_sample_values_respect_max_and_hidden(seed):
    _, _, st, mf = seed
    v = sample_values(mf, st, "max")
    assert len(v["headline"]) == 80 and len(v["cta"]) == 24
    st2 = st.model_copy(update={"hidden": ["offer"]})
    assert "offer" not in sample_values(mf, st2, "max")


def test_network_requests_are_blocked(seed, tmp_path):
    from marketing_automations.rendering.renderer import Renderer
    html, css, st, _ = seed
    doc = compile_seed(seed, tmp_path, css=css).replace(
        "</body>", '<img id="x" src="http://example.invalid/a.png"></body>')
    p = tmp_path / "n.html"
    p.write_text(doc)
    with Renderer() as r:
        rep = r.render(p, tmp_path / "n.png", (1080, 1350))
    assert any(not i["ok"] and "example.invalid" in i["src"] for i in rep.images)
