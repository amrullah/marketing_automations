import pytest

from marketing_automations.builder import contract
from marketing_automations.builder.seed import load_seed_parts

GOOD_HTML = '<div class="canvas"><div class="h" data-slot="headline"></div></div>'
GOOD_CSS = ".canvas{background:var(--color-background)} .h{height:100px;font-family:var(--font-heading);color:var(--color-text)}"


def rules(html=GOOD_HTML, css=GOOD_CSS):
    return {v.rule for v in contract.validate(html, css)}


def test_good_sample_passes():
    assert contract.validate(GOOD_HTML, GOOD_CSS) == []


def test_seed_template_passes_contract():
    parts = load_seed_parts()
    assert contract.validate(parts["html"], parts["css"]) == []


@pytest.mark.parametrize("html,rule", [
    ('<div class="x"></div>', "root"),
    ('<div class="canvas"></div><div class="canvas"></div>', "root"),
    ('<div class="canvas"><script>1</script></div>', "forbidden-tag"),
    ('<div class="canvas"><iframe></iframe></div>', "forbidden-tag"),
    ('<div class="canvas"><form></form></div>', "forbidden-tag"),
    ('<div class="canvas"><style>a{}</style></div>', "forbidden-tag"),
    ('<div class="canvas" onclick="x()"></div>', "forbidden-attr"),
    ('<div class="canvas" style="color:red"></div>', "forbidden-attr"),
    ('<div class="canvas"><img src="http://x/y.png" data-slot="product_image"></div>', "forbidden-attr"),
    ('<div class="canvas"><div data-slot="nonsense"></div></div>', "slot-unknown"),
    ('<div class="canvas"><div data-slot="headline"></div><div data-slot="headline"></div></div>', "slot-duplicate"),
    ('<div class="canvas"><div data-slot="product_image"></div></div>', "slot-type"),
    ('<div class="canvas"><img data-slot="headline"></div>', "slot-type"),
    ('<div class="canvas"><div data-slot="headline"><b>x</b></div></div>', "slot-type"),
    ('<div class="canvas"><div data-fit="a"></div></div>', "reserved-attr"),
    ('<div class="canvas"><div data-optional><i></i></div></div>', "optional-name"),
])
def test_html_violations(html, rule):
    assert rule in rules(html=html + "")


def test_jinja_is_just_text_not_executed():
    # No template engine touches AI output; braces are plain text and get replaced when slots are filled.
    assert contract.validate('<div class="canvas"><div class="h" data-slot="headline">{{ 7*7 }}</div></div>', GOOD_CSS) == []


@pytest.mark.parametrize("css,rule", [
    (".a{color:#fff}", "css-color"),
    (".a{color:red}", "css-color"),
    (".a{background:rgb(10,20,30)}", "css-color"),
    (".a{color:hsl(10,20%,30%)}", "css-color"),
    (".a{background:url(x.png)}", "css-url"),
    (".a{background:image-set(\"a.png\" 1x)}", "css-url"),
    ("@import 'x.css';", "css-at-rule"),
    ("@font-face{font-family:x}", "css-at-rule"),
    ("@layer foo{.a{}}", "css-at-rule"),
    (".a{color:var(--color-text)!important}", "css-important"),
    (".a{color:var(--color-bogus)}", "css-color-role"),
    (".a{font-family:Arial}", "css-font"),
    (".a{font-family:var(--font-fancy)}", "css-font"),
    (".a{font:12px Arial}", "css-font"),
    (":root{--color-primary:var(--color-text)}", "css-reserved-var"),
    (".a{ color red }", "css-syntax"),
])
def test_css_violations(css, rule):
    assert rule in rules(css=GOOD_CSS + css)


@pytest.mark.parametrize("css", [
    ".a{color:transparent;background:currentColor}",
    ".a{box-shadow:0 8px 20px rgba(0,0,0,0.3)}",
    ".a{box-shadow:0 8px 20px rgba(255,255,255,.5)}",
    ".a{background:color-mix(in srgb, var(--color-primary) 40%, transparent)}",
    ".a{--gap:12px;margin:var(--gap)}",
    "@media (max-width:100px){.a{color:var(--color-accent)}}",
    ".a{border:1px solid var(--color-muted-text)}",
])
def test_css_allowed(css):
    assert contract.validate(GOOD_HTML, GOOD_CSS + css) == []


def test_violation_inside_media_and_keyframes_is_found():
    assert "css-color" in rules(css=GOOD_CSS + "@media print{.a{color:#000}}")
    assert "css-color" in rules(css=GOOD_CSS + "@keyframes k{from{color:#000}to{color:red}}")


def test_rgba_nonblack_rejected():
    assert "css-color" in rules(css=GOOD_CSS + ".a{color:rgba(43,27,18,.25)}")


def test_logo_must_be_absolute():
    html = '<div class="canvas"><img class="l" data-slot="logo" alt=""></div>'
    assert "logo-position" in rules(html=html, css=".l{height:50px}")
    assert contract.validate(html, ".l{position:absolute;height:50px}") == []


def test_text_slot_needs_fixed_box():
    css = ".canvas{background:var(--color-background)}"
    assert "text-box" in rules(css=css)
    assert contract.validate(GOOD_HTML, ".h{max-height:80px}") == []


def test_optional_name_resolution():
    soup = contract.parse_html('<div class="canvas"><div data-optional><span data-slot="offer"></span></div></div>')
    assert contract.optional_name(soup.find(attrs={"data-optional": True})) == "offer"
