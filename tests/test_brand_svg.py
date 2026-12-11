"""SVG logo sanitiser (ADR 0003 #7): one good and one bad sample per rule."""

import pytest

from marketing_automations.brand.svg import UnsafeSvg, sanitise_svg

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 100 40">'


def clean(body: str) -> tuple[str, list[str]]:
    out = sanitise_svg(f"{HEAD}{body}</svg>".encode())
    return out.data.decode(), out.removed


def test_plain_logo_survives_intact():
    svg, removed = clean('<g fill="#2B1B12"><path d="M0 0h10v10z"/><text x="0" y="30" font-size="20">ACME</text></g>'
                         '<defs><linearGradient id="g"><stop offset="0" stop-color="#fff"/></linearGradient></defs>'
                         '<rect width="10" height="10" fill="url(#g)"/><use href="#g"/>')
    assert removed == []
    for keep in ("<path", "ACME", "linearGradient", 'fill="url(#g)"', 'href="#g"', 'viewBox="0 0 100 40"'):
        assert keep in svg


def test_script_is_removed():
    svg, removed = clean('<script>alert(1)</script><rect width="1" height="1"/>')
    assert "script" not in svg and "alert" not in svg and "<rect" in svg and removed == ["script"]


def test_event_handlers_are_removed():
    svg, removed = clean('<rect width="1" height="1" onclick="alert(1)" onload="x()"/>')
    assert "onclick" not in svg and "onload" not in svg and "script handlers" in removed


def test_root_event_handler_is_removed():
    out = sanitise_svg(b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect/></svg>')
    assert b"onload" not in out.data


def test_foreign_object_and_embedded_images_are_removed_and_reported():
    svg, removed = clean('<foreignObject><div xmlns="http://www.w3.org/1999/xhtml">x</div></foreignObject>'
                         '<image href="data:image/png;base64,AAAA" width="10" height="10"/>')
    assert "foreignObject" not in svg and "<image" not in svg
    assert "embedded web content" in removed and "an embedded picture" in removed


def test_external_hrefs_are_dropped_internal_kept():
    svg, removed = clean('<use xlink:href="https://evil.example/x.svg#a"/><use xlink:href="#local"/>'
                         '<a href="javascript:alert(1)"><rect/></a>')
    assert "evil.example" not in svg and "javascript" not in svg and '"#local"' in svg
    assert "external links" in removed


def test_external_url_references_are_dropped():
    svg, _ = clean('<rect fill="url(https://evil.example/p)" stroke="url(#ok)"/>')
    assert "evil.example" not in svg and 'stroke="url(#ok)"' in svg


def test_style_element_kept_when_safe_dropped_when_not():
    svg, removed = clean('<style>.a{fill:#123456}</style><rect class="a"/>')
    assert ".a{fill:#123456}" in svg and removed == []
    svg, removed = clean('<style>@import url(https://evil.example/x.css);</style><rect/>')
    assert "evil.example" not in svg and "a stylesheet with external references" in removed
    svg, _ = clean('<rect style="fill:url(https://evil.example/x)"/><rect style="fill:red"/>')
    assert "evil.example" not in svg and 'style="fill:red"' in svg


def test_editor_metadata_is_dropped():
    svg, removed = clean('<metadata>x</metadata><sodipodi:namedview xmlns:sodipodi="http://sodipodi.sourceforge.net/x"/>'
                         '<rect/>')
    assert "metadata" not in svg and "namedview" not in svg and "<rect" in svg


@pytest.mark.parametrize("bad", [
    b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x "boom">]><svg xmlns="http://www.w3.org/2000/svg">&x;</svg>',
    b'<!DOCTYPE svg [ ]><svg xmlns="http://www.w3.org/2000/svg"/>',
    b'<svg xmlns="http://www.w3.org/2000/svg"><!ENTITY x "y"></svg>',
])
def test_entity_declarations_are_rejected(bad):
    with pytest.raises(UnsafeSvg, match="entity"):
        sanitise_svg(bad)


def test_plain_illustrator_doctype_is_removed_not_rejected():
    svg = (b'<?xml version="1.0" encoding="utf-8"?>\n<!-- Generator: Adobe Illustrator -->\n'
           b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
           b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>')
    out = sanitise_svg(svg)
    assert b"DOCTYPE" not in out.data and b"<rect" in out.data and out.removed == []


@pytest.mark.parametrize("bad,match", [
    (b"<html><body/></html>", "not an SVG"),
    (b"<svg", "not valid XML"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'>" + b" " * (512 * 1024) + b"</svg>", "512 KB"),
])
def test_not_an_svg_or_too_large(bad, match):
    with pytest.raises(UnsafeSvg, match=match):
        sanitise_svg(bad)
