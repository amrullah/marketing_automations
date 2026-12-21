from marketing_automations.builder import colors
from marketing_automations.builder.compiler import CompileInput, compile_document
from marketing_automations.builder.models import TemplateSettings
from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.rendering.renderer import Renderer


def _doc(mode, tmp_path):
    seed = load_seed_parts()
    return compile_document(CompileInput(
        html=seed["html"], css=seed["css"], settings=TemplateSettings.model_validate(seed["settings"]),
        values={"headline": "Hello there", "cta": "Go"}, colors=colors.preset("light"), asset_mode=mode))


def test_data_mode_fits_its_own_text_but_file_mode_leaves_it_to_the_renderer(tmp_path):
    assert "window.fitText();" in _doc("data", tmp_path)
    assert "fonts.ready.then" not in _doc("file", tmp_path)


def test_browser_preview_text_is_sized_without_playwright_calling_fit(tmp_path):
    p = tmp_path / "p.html"
    p.write_text(_doc("data", tmp_path), encoding="utf-8")
    with Renderer() as r:
        page = r._browser.new_page(viewport={"width": 1080, "height": 1350})
        page.goto(p.as_uri())
        page.wait_for_function("document.querySelector('[data-fit=headline]').style.fontSize !== ''")
        size = float(page.evaluate("getComputedStyle(document.querySelector('[data-fit=headline]')).fontSize")[:-2])
        page.close()
    assert size > 60  # sized by the page itself, not the 16px browser default
