"""SVG logo sanitiser (ADR 0003 #7): allowlist based, stdlib only.

SVG is XML that can carry script and is served from the app's own origin, so only known-safe elements and
presentation attributes survive. References may only point inside the file (`#id`). The result says what was
removed, so the user is told when a logo lost something visible (e.g. an embedded picture).
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"
MAX_SVG_BYTES = 512 * 1024

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

ELEMENTS = {
    "svg", "g", "defs", "symbol", "use", "title", "desc", "style",
    "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "text", "tspan", "textPath",
    "linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern",
}
ATTRIBUTES = {
    "id", "class", "style", "version", "viewBox", "preserveAspectRatio", "width", "height", "x", "y",
    "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "fr", "d", "points", "transform",
    "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
    "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "stroke-opacity", "opacity",
    "clip-path", "clip-rule", "clipPathUnits", "mask", "maskUnits", "maskContentUnits",
    "color", "display", "visibility", "overflow", "vector-effect", "paint-order", "isolation", "mix-blend-mode",
    "font-family", "font-size", "font-weight", "font-style", "font-variant", "letter-spacing", "word-spacing",
    "text-anchor", "dominant-baseline", "alignment-baseline", "baseline-shift", "text-decoration",
    "dx", "dy", "rotate", "textLength", "lengthAdjust", "startOffset",
    "offset", "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod",
    "patternUnits", "patternContentUnits", "patternTransform", "href",
}
_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE)
_DOCTYPE = re.compile(r"<!DOCTYPE[^>\[]*>", re.IGNORECASE)
_CSS_FORBIDDEN = re.compile(r"@import|@font-face|expression\s*\(|javascript:|behavior\s*:|-moz-binding|\\", re.I)


class UnsafeSvg(ValueError):
    """The SVG cannot be made safe (readable as-is by a non-technical user)."""


@dataclass
class SanitisedSvg:
    data: bytes
    removed: list[str] = field(default_factory=list)  # plain-language list of what was dropped


def _local(tag: str) -> tuple[str | None, str]:
    if tag.startswith("{"):
        ns, _, name = tag[1:].partition("}")
        return ns, name
    return None, tag


def _css_ok(css: str) -> bool:
    if _CSS_FORBIDDEN.search(css):
        return False
    return all(m.group(2).strip().startswith("#") for m in _URL.finditer(css))


def sanitise_svg(data: bytes) -> SanitisedSvg:
    if len(data) > MAX_SVG_BYTES:
        raise UnsafeSvg("The SVG logo is larger than 512 KB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UnsafeSvg("The SVG logo is not UTF-8 text") from None
    # Entity declarations (in a DOCTYPE's internal [...] subset) are the dangerous part, so they are rejected.
    # A plain public DOCTYPE, as Illustrator writes it, is harmless (the parser never fetches external DTDs) and
    # is removed so real client logos are accepted.
    if re.search(r"<!ENTITY", text, re.IGNORECASE) or re.search(r"<!DOCTYPE[^>]*\[", text, re.IGNORECASE):
        raise UnsafeSvg("The SVG logo contains a DOCTYPE with entity declarations, which is not allowed")
    text = _DOCTYPE.sub("", text)
    try:
        root = ET.fromstring(text)  # comments and processing instructions are dropped by the parser
    except ET.ParseError as exc:
        raise UnsafeSvg(f"The SVG logo is not valid XML: {exc}") from None
    ns, name = _local(root.tag)
    if name != "svg" or ns not in (SVG_NS, None):
        raise UnsafeSvg("The file is not an SVG image")

    removed: list[str] = []

    def note(what: str) -> None:
        if what not in removed:
            removed.append(what)

    def clean(el: ET.Element) -> None:
        for child in list(el):
            if not isinstance(child.tag, str):
                el.remove(child)
                continue
            cns, cname = _local(child.tag)
            if cns not in (SVG_NS, None) or cname not in ELEMENTS:
                el.remove(child)
                note({"script": "script", "image": "an embedded picture", "foreignObject": "embedded web content",
                      "a": "a link"}.get(cname, f"<{cname}> elements") if cns in (SVG_NS, None) else "editor metadata")
                continue
            if cname == "style" and not _css_ok(child.text or ""):
                el.remove(child)
                note("a stylesheet with external references")
                continue
            clean(child)
        for attr in list(el.attrib):
            ans, aname = _local(attr)
            value = el.attrib[attr]
            ok = (ans is None and aname in ATTRIBUTES) or (ans == XLINK_NS and aname == "href") \
                or (ans == XML_NS and aname == "space")
            if aname.lower().startswith("on"):
                ok = False
                note("script handlers")
            elif aname == "href":
                ok = ok and value.strip().startswith("#")
                if not ok:
                    note("external links")
            elif aname == "style":
                ok = _css_ok(value)
            elif ok and "url(" in value.lower():
                ok = _css_ok(value)
            if not ok:
                del el.attrib[attr]

    clean(root)  # also cleans the root's own attributes
    out = ET.tostring(root, encoding="utf-8", xml_declaration=False)
    return SanitisedSvg(out, removed)
