"""Compiler: revision (html, css, settings, manifest) + values + colours + fonts -> a full HTML document.

The tool fills slots (text/image src) and owns everything outside the AI's `@layer ai`, so controls
always win over AI CSS. AI output contains no template language, so there is nothing to inject into.
"""

import base64
import json
import mimetypes
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup

from . import fonts as font_catalog
from .colors import ColorSet
from .contract import optional_name, parse_html, slots
from .fields import CATALOG, star_glyphs
from .models import CANVAS_SIZE, POSITION_PRESETS, TemplateSettings

_JS = Path(__file__).resolve().parent / "js" / "fit.js"
_FORMAT = {".ttf": "truetype", ".otf": "opentype", ".woff": "woff", ".woff2": "woff2"}


@dataclass(frozen=True)
class FontFaceFile:
    weight: int
    path: Path


@dataclass(frozen=True)
class ResolvedFont:
    family: str
    fallback: str
    faces: tuple[FontFaceFile, ...]

    @property
    def stack(self) -> str:
        return f'"{self.family}", {self.fallback}'


def curated(font_id: str) -> ResolvedFont:
    f = font_catalog.get(font_id)
    return ResolvedFont(f.family, f.fallback, tuple(FontFaceFile(w, f.file(w)) for w in f.weights))


@dataclass
class CompileInput:
    html: str
    css: str
    settings: TemplateSettings
    values: dict[str, str]  # text field values by key
    colors: ColorSet
    product_image: Path | None = None
    logo: Path | None = None
    brand_fonts: dict[str, ResolvedFont] = field(default_factory=dict)  # role -> font
    asset_mode: str = "file"  # "file" (Playwright) or "data" (sandboxed browser preview)
    report_token: str = ""  # data mode only: tags the element rectangles the preview posts to its parent page


def _asset_url(path: Path, mode: str) -> str:
    if mode == "file":
        return path.resolve().as_uri()
    mime = mimetypes.guess_type(path.name)[0] or {".woff2": "font/woff2"}.get(path.suffix, "application/octet-stream")
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _font_face_css(font: ResolvedFont, mode: str) -> str:
    out = []
    for face in font.faces:
        fmt = _FORMAT.get(face.path.suffix.lower(), "woff2")
        out.append(
            f'@font-face{{font-family:"{font.family}";src:url("{_asset_url(face.path, mode)}") format("{fmt}");'
            f"font-weight:{face.weight};font-display:block;}}"
        )
    return "\n".join(out)


def _role_fonts(settings: TemplateSettings, brand_fonts: dict[str, ResolvedFont]) -> dict[str, ResolvedFont]:
    out = {}
    for role, default_id in settings.default_fonts.items():
        out[role] = brand_fonts.get(role) or curated(default_id)
    return out


def _slot_css(settings: TemplateSettings, present: set[str], roles: dict[str, ResolvedFont]) -> tuple[str, list[ResolvedFont]]:
    css: list[str] = []
    extra_fonts: list[ResolvedFont] = []
    for key in sorted(present - {"logo"}):
        f = CATALOG[key]
        sel = f'[data-slot="{key}"]'
        if f.kind in ("text", "rating"):
            s = settings.slot(key)
            if s.font_locked:
                locked = curated(s.locked_font_id or settings.default_fonts[s.font_role])
                extra_fonts.append(locked)
                family = locked.stack
            else:
                family = f"var(--font-{s.font_role})"
            box = settings.layout.get(key)
            placed = ""
            if box:
                if box.dx or box.dy:
                    placed += f"transform:translate({box.dx}px,{box.dy}px);"
                if box.w:
                    placed += f"width:{box.w}px;"
                if box.h:
                    placed += f"height:{box.h}px;"
            css.append(
                f"{sel}{{font-family:{family};font-weight:{s.weight};text-align:{s.align};"
                f"letter-spacing:{s.letter_spacing}em;line-height:{s.line_height};"
                f"text-transform:{'none' if s.text_case == 'none' else {'upper': 'uppercase', 'lower': 'lowercase', 'capitalize': 'capitalize'}[s.text_case]};"
                f"overflow:hidden;{placed}}}"
            )
        elif key == "product_image":
            p = settings.product_image
            dx, dy = POSITION_PRESETS[p.position]
            css.append(
                f"{sel}{{transform:translate(calc({dx}% + {p.offset_x}px),calc({dy}% + {p.offset_y}px)) scale({p.scale});}}"
            )
    if "logo" in present:
        lg = settings.logo
        v, h = lg.corner.split("_")
        opposite = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
        css.append(
            f'[data-slot="logo"]{{position:absolute;{v}:{lg.margin}px;{h}:{lg.margin}px;'
            f"{opposite[v]}:auto;{opposite[h]}:auto;height:{lg.height}px;width:auto;"
            + (f"transform:translate({lg.offset_x}px,{lg.offset_y}px);" if lg.offset_x or lg.offset_y else "")
            + "}"
        )
    return "\n".join(css), extra_fonts


def compile_document(inp: CompileInput) -> str:
    soup = parse_html(inp.html)
    settings = inp.settings

    # Hidden optional elements, and optional elements whose fields are empty.
    for el in soup.find_all(attrs={"data-optional": True}):
        name = optional_name(el)
        inner = [s.get("data-slot") for s in ([el] if el.get("data-slot") else el.find_all(attrs={"data-slot": True}))]
        text_inner = [k for k in inner if k in CATALOG and CATALOG[k].kind != "image"]
        all_empty = bool(text_inner) and not any((inp.values.get(k) or "").strip() for k in text_inner)
        if name in settings.hidden or all_empty:
            el.decompose()

    present: set[str] = set()
    for el in slots(soup):
        key = el["data-slot"]
        f = CATALOG.get(key)
        if key == "logo":
            if inp.logo is None:
                el.decompose()
                continue
            el["src"] = _asset_url(inp.logo, inp.asset_mode)
            present.add(key)
        elif f is None:
            continue
        elif f.kind == "image":
            if inp.product_image is None:
                el.decompose()
                continue
            el["src"] = _asset_url(inp.product_image, inp.asset_mode)
            present.add(key)
        else:
            raw = inp.values.get(key, "") or ""
            el.string = star_glyphs(int(raw or 5)) if f.kind == "rating" else raw
            s = settings.slot(key)
            el["data-fit"] = key
            el["data-max-size"] = str(s.max_size)
            el["data-min-size"] = str(s.min_size)
            present.add(key)

    roles = _role_fonts(settings, inp.brand_fonts)
    slot_css, locked_fonts = _slot_css(settings, present, roles)

    faces, seen = [], set()
    for fnt in [*roles.values(), *locked_fonts]:
        if fnt.family not in seen:
            seen.add(fnt.family)
            faces.append(_font_face_css(fnt, inp.asset_mode))

    w, h = CANVAS_SIZE
    root_vars = (
        inp.colors.with_tone(settings.tone).css_vars()
        + f"--font-heading:{roles['heading'].stack};--font-body:{roles['body'].stack};"
    )
    base = f"html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden;}}*{{box-sizing:border-box;}}"
    body = soup.decode()
    js = _JS.read_text(encoding="utf-8")
    if inp.asset_mode == "data":
        # The browser preview has no Playwright to call fitText(), so the page shrinks its own text.
        js += "\ndocument.fonts.ready.then(function(){window.fitText();});"
        if inp.report_token:
            # The builder page also asks for each slot's rectangle and font size (drag handles, ADR 0006).
            js += (
                "\nfunction reportLayout(token){var r={};document.querySelectorAll('[data-slot]').forEach(function(e){"
                "var b=e.getBoundingClientRect();r[e.getAttribute('data-slot')]={x:b.left,y:b.top,w:b.width,h:b.height,"
                "fontSize:parseFloat(getComputedStyle(e).fontSize)};});"
                "parent.postMessage({type:'layout-rects',token:token,rects:r},'*');}"
                f"\ndocument.fonts.ready.then(function(){{window.fitText();reportLayout({json.dumps(inp.report_token)});}});"
            )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><style>\n"
        + "\n".join(faces)
        + f"\n:root{{{root_vars}}}\n@layer base, ai;\n@layer base{{{base}}}\n@layer ai{{\n{inp.css}\n}}\n"
        + slot_css
        + f"\n</style></head><body>{body}<script>{js}</script></body></html>"
    )
