"""Contract validator (ADR 0002 #1). The AI is never trusted to follow the contract unchecked."""

import re
from dataclasses import dataclass

import tinycss2
from bs4 import BeautifulSoup, Tag
from tinycss2 import ast

from .colors import ALL_ROLES
from .fields import CATALOG, SLOT_NAMES

FORBIDDEN_TAGS = {
    "script", "link", "iframe", "object", "embed", "form", "style", "base", "meta", "frame",
    "frameset", "applet", "foreignobject", "use", "image", "audio", "video", "source", "input",
    "button", "textarea", "select",
}
FORBIDDEN_ATTRS = {"style", "src", "href", "srcset", "xlink:href", "action", "formaction", "poster", "srcdoc", "data"}
FORBIDDEN_AT_RULES = {"import", "font-face", "layer", "charset", "namespace", "property", "container", "page"}
BLOCK_AT_RULES = {"media", "supports"}
FORBIDDEN_FUNCTIONS = {"url", "image", "image-set", "cross-fade", "element", "paint", "src", "expression"}
COLOR_FUNCTIONS = {"rgb", "rgba", "hsl", "hsla", "hwb", "lab", "lch", "oklab", "oklch", "color", "light-dark"}
OK_KEYWORDS = {"transparent", "currentcolor", "inherit", "initial", "unset", "revert", "none"}
_COLOR_PROPS = ("border", "outline", "background", "box-shadow", "text-shadow", "fill", "stroke",
                "filter", "backdrop-filter", "text-decoration", "column-rule", "-webkit-text-stroke", "mask")
_ROLE_VARS = {f"--color-{r.replace('_', '-')}" for r in ALL_ROLES}
_FONT_VARS = {"--font-heading", "--font-body"}
_SLOT_KEY = re.compile(r"^[a-z_0-9]+$")

NAMED_COLORS = set(
    """aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown
    burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan
    darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
    darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
    deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro
    ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
    lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow
    lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray
    lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine
    mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise
    mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab
    orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru
    pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown
    seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan
    teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen""".split()
)


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str

    def __str__(self) -> str:
        return self.message


def validate(html: str, css: str) -> list[Violation]:
    out: list[Violation] = []
    soup = _validate_html(html, out)
    rules = _validate_css(css, out)
    if soup is not None:
        _validate_slots_against_css(soup, rules, out)
    return out


# ---------------------------------------------------------------- HTML

def parse_html(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def slots(soup: BeautifulSoup) -> list[Tag]:
    return soup.find_all(attrs={"data-slot": True})


def optional_name(el: Tag) -> str | None:
    """Name of a data-optional element: its value, or the single slot it contains / is."""
    value = (el.get("data-optional") or "").strip()
    if value:
        return value
    own = el.get("data-slot")
    if own:
        return own
    inner = [s.get("data-slot") for s in el.find_all(attrs={"data-slot": True})]
    return inner[0] if len(inner) == 1 else None


def _validate_html(html: str, out: list[Violation]) -> BeautifulSoup | None:
    soup = parse_html(html)
    roots = [c for c in soup.contents if isinstance(c, Tag) or (isinstance(c, str) and c.strip())]
    if len(roots) != 1 or not isinstance(roots[0], Tag) or "canvas" not in (roots[0].get("class") or []):
        out.append(Violation("root", "The markup must be exactly one root element with class 'canvas' (1080 x 1350)."))

    for el in soup.find_all(True):
        if el.name.lower() in FORBIDDEN_TAGS:
            out.append(Violation("forbidden-tag", f"<{el.name}> is not allowed."))
        for attr in el.attrs:
            a = attr.lower()
            if a.startswith("on"):
                out.append(Violation("forbidden-attr", f"Event attribute '{attr}' is not allowed."))
            elif a in FORBIDDEN_ATTRS:
                out.append(Violation("forbidden-attr", f"Attribute '{attr}' is not allowed on <{el.name}>."))
            elif a.startswith("data-") and a in ("data-fit", "data-max-size", "data-min-size"):
                out.append(Violation("reserved-attr", f"'{attr}' is set by the tool; remove it."))

    seen: set[str] = set()
    for el in slots(soup):
        key = el.get("data-slot")
        if key not in SLOT_NAMES or not _SLOT_KEY.match(key or ""):
            out.append(Violation("slot-unknown", f"data-slot=\"{key}\" is not in the field catalog."))
            continue
        if key in seen:
            out.append(Violation("slot-duplicate", f"data-slot=\"{key}\" is used more than once."))
        seen.add(key)
        is_image = key in ("product_image", "logo")
        if is_image and el.name != "img":
            out.append(Violation("slot-type", f"Slot '{key}' must be an <img> element."))
        if not is_image and el.name == "img":
            out.append(Violation("slot-type", f"Slot '{key}' is text and must not be an <img>."))
        if not is_image and el.find(True):
            out.append(Violation("slot-type", f"Text slot '{key}' must not contain child elements."))
    if "logo" not in seen:
        pass  # logo is optional in the markup; brands without one just omit it

    for el in soup.find_all(attrs={"data-optional": True}):
        if optional_name(el) is None:
            out.append(Violation("optional-name", "A data-optional element needs a name (data-optional=\"name\") "
                                                  "unless it contains exactly one slot."))
    return soup


# ---------------------------------------------------------------- CSS

@dataclass
class _Rule:
    selector: str
    decls: dict[str, str]


def _validate_css(css: str, out: list[Violation]) -> list[_Rule]:
    rules: list[_Rule] = []
    nodes = tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True)
    _walk_rules(nodes, out, rules)
    return rules


def _walk_rules(nodes, out: list[Violation], rules: list[_Rule]) -> None:
    for node in nodes:
        if node.type == "error":
            out.append(Violation("css-syntax", f"CSS syntax error: {node.message}"))
        elif node.type == "at-rule":
            name = node.lower_at_keyword
            if name in FORBIDDEN_AT_RULES:
                out.append(Violation("css-at-rule", f"@{name} is not allowed."))
            elif name in BLOCK_AT_RULES:
                _walk_rules(tinycss2.parse_rule_list(node.content or [], skip_comments=True, skip_whitespace=True), out, rules)
            elif name in ("keyframes", "-webkit-keyframes"):
                for kf in tinycss2.parse_rule_list(node.content or [], skip_comments=True, skip_whitespace=True):
                    if kf.type == "qualified-rule":
                        _check_decls(kf.content, out)
            else:
                out.append(Violation("css-at-rule", f"@{name} is not allowed."))
        elif node.type == "qualified-rule":
            selector = tinycss2.serialize(node.prelude).strip()
            decls = _check_decls(node.content, out)
            rules.append(_Rule(selector, decls))


def _check_decls(content, out: list[Violation]) -> dict[str, str]:
    seen: dict[str, str] = {}
    for d in tinycss2.parse_declaration_list(content, skip_comments=True, skip_whitespace=True):
        if d.type == "error":
            out.append(Violation("css-syntax", f"CSS syntax error: {d.message}"))
            continue
        if d.type != "declaration":
            continue
        name = d.lower_name
        value_text = tinycss2.serialize(d.value).strip()
        seen[name] = value_text
        if d.important:
            out.append(Violation("css-important", f"!important is not allowed (in '{name}')."))
        if name.startswith("--color-") or name.startswith("--font-"):
            out.append(Violation("css-reserved-var", f"'{name}' is set by the tool and must not be redefined."))
        if name == "font":
            out.append(Violation("css-font", "Use font-size/font-weight/line-height instead of the 'font' shorthand."))
        colour_prop = name.startswith(_COLOR_PROPS) or "color" in name
        _check_tokens(d.value, name, colour_prop, out)
        if name == "font-family" and not re.fullmatch(r"var\(\s*--font-(heading|body)\s*\)", value_text):
            out.append(Violation("css-font", "font-family must be exactly var(--font-heading) or var(--font-body)."))
    return seen


def _check_tokens(tokens, prop: str, colour_prop: bool, out: list[Violation]) -> None:
    for t in tokens:
        if t.type == "url":
            out.append(Violation("css-url", f"url() is not allowed (in '{prop}')."))
        elif t.type == "hash":
            out.append(Violation("css-color", f"Hex colours are not allowed (in '{prop}'); use var(--color-<role>)."))
        elif t.type == "ident" and colour_prop and t.lower_value in NAMED_COLORS:
            out.append(Violation("css-color", f"Named colour '{t.value}' is not allowed (in '{prop}'); use var(--color-<role>)."))
        elif t.type == "function":
            fn = t.lower_name
            if fn in FORBIDDEN_FUNCTIONS:
                out.append(Violation("css-url", f"{fn}() is not allowed (in '{prop}')."))
            elif fn in COLOR_FUNCTIONS:
                if not _is_black_white_alpha(t):
                    out.append(Violation("css-color", f"{fn}() colours are not allowed (in '{prop}') except black/white "
                                                      "with alpha, e.g. rgba(0,0,0,0.3); otherwise use var(--color-<role>)."))
                continue
            elif fn == "var":
                _check_var(t, prop, out)
            _check_tokens(t.arguments, prop, colour_prop, out)
        elif t.type in ("() block", "[] block", "{} block"):
            _check_tokens(t.content, prop, colour_prop, out)


def _is_black_white_alpha(fn: ast.FunctionBlock) -> bool:
    if fn.lower_name not in ("rgb", "rgba"):
        return False
    nums = [a for a in fn.arguments if a.type in ("number", "percentage", "dimension")]
    if len(nums) < 3:
        return False
    chans = [a.value for a in nums[:3] if a.type == "number"]
    return len(chans) == 3 and (chans == [0, 0, 0] or chans == [255, 255, 255])


def _check_var(fn: ast.FunctionBlock, prop: str, out: list[Violation]) -> None:
    first = next((a for a in fn.arguments if a.type == "ident"), None)
    if first is None:
        return
    n = first.value
    if n.startswith("--color-") and n not in _ROLE_VARS:
        out.append(Violation("css-color-role", f"var({n}) is not a colour role. Roles: {', '.join(sorted(_ROLE_VARS))}."))
    if n.startswith("--font-") and n not in _FONT_VARS:
        out.append(Violation("css-font", f"var({n}) is not a font role (use --font-heading or --font-body)."))


# ---------------------------------------------------------------- HTML x CSS

def _matching_decls(soup: BeautifulSoup, el: Tag, rules: list[_Rule]) -> dict[str, str]:
    merged: dict[str, str] = {}
    for r in rules:
        try:
            if el in soup.select(r.selector):
                merged.update(r.decls)
        except Exception:  # selector the parser can't evaluate: treat as not matching
            continue
    return merged


def _validate_slots_against_css(soup: BeautifulSoup, rules: list[_Rule], out: list[Violation]) -> None:
    for el in slots(soup):
        key = el.get("data-slot")
        if key not in SLOT_NAMES:
            continue
        decls = _matching_decls(soup, el, rules)
        if key == "logo":
            if decls.get("position", "").lower() not in ("absolute", "fixed"):
                out.append(Violation("logo-position", "The logo slot must be absolutely positioned (position: absolute) "
                                                      "so the corner presets work."))
        elif CATALOG[key].kind in ("text", "rating"):
            if not any(p in decls for p in ("height", "max-height")):
                out.append(Violation("text-box", f"Text slot '{key}' must be a fixed-size box: give it a height or "
                                                 "max-height (and width) in CSS so shrink-to-fit works."))
