from pathlib import Path

from PIL import Image

from marketing_automations.rendering.renderer import FitResult, RenderReport
from marketing_automations.rendering.validation import validate_render

SIZE = (1080, 1350)


def _png(tmp_path: Path, size) -> Path:
    path = tmp_path / "out.png"
    Image.new("RGB", size, "white").save(path)
    return path


def _report(fit=None, images=None, fonts=None) -> RenderReport:
    return RenderReport(
        fit=fit if fit is not None else [FitResult("headline", True, 80)],
        images=images if images is not None else [{"src": "a.png", "ok": True}],
        fonts=fonts if fonts is not None else [],
    )


def test_clean_render_has_no_issues(tmp_path):
    assert validate_render(_report(), _png(tmp_path, SIZE), SIZE) == []


def test_wrong_dimensions(tmp_path):
    issues = validate_render(_report(), _png(tmp_path, (1080, 1080)), SIZE)
    assert any("1080x1080" in i for i in issues)


def test_text_overflow(tmp_path):
    report = _report(fit=[FitResult("headline", False, 48)])
    issues = validate_render(report, _png(tmp_path, SIZE), SIZE)
    assert any("headline" in i and "does not fit" in i for i in issues)


def test_broken_image_and_font(tmp_path):
    report = _report(
        images=[{"src": "logo.svg", "ok": False}],
        fonts=[{"family": "Brand", "status": "error"}],
    )
    issues = validate_render(report, _png(tmp_path, SIZE), SIZE)
    assert any("logo.svg" in i for i in issues)
    assert any("Brand" in i for i in issues)
