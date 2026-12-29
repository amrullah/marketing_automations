"""System prompt and output schemas. The system prompt is deterministic so it caches (ADR 0002 #9)."""

import json
from functools import lru_cache

from ..design import fonts
from ..design.colors import ALL_ROLES
from ..design.fields import CATALOG, STYLES
from ..design.models import POSITION_PRESETS

_STYLE_GUIDANCE = {
    "minimal_product": "The product is the hero: lots of whitespace, one strong headline, a small offer, a clear CTA.",
    "product_benefits": "Product image plus a short headline and exactly three benefit points (benefit_1..benefit_3) in a clear list; CTA at the bottom.",
    "social_proof": "A customer testimonial is the focus, with the customer name and a star rating; the product is supporting; CTA at the bottom.",
    "offer_sale": "The discount (offer) and promo code are the focus, in a bold badge or banner; product image supports it; CTA is prominent.",
    "bold_typography": "Text-led: a huge headline and sub-headline dominate; the product image is small; strong contrast and scale.",
}


@lru_cache(maxsize=1)
def system_prompt() -> str:
    field_lines = "\n".join(
        f"- {k}: {f.label} ({'image' if f.kind == 'image' else 'text'}"
        + (f", at most {f.max_chars} characters" if f.kind == "text" else "")
        + ")"
        for k, f in CATALOG.items()
    )
    style_lines = "\n".join(f"- {k} ({v['label']}): {_STYLE_GUIDANCE[k]} Required fields: {', '.join(v['fields'])}."
                            for k, v in STYLES.items())
    font_lines = "\n".join(
        f"- {cat}: " + ", ".join(f.id for f in fonts.catalog().values() if f.category == cat)
        for cat in ("sans", "serif", "script", "display")
    )
    roles = ", ".join(f"var(--color-{r.replace('_', '-')})" for r in ALL_ROLES)
    return f"""You design reusable, brand-neutral ad templates for a marketing agency. A template is HTML and CSS that the \
tool renders to a 1080 x 1350 px portrait image. The tool, not you, fills in the text and images. You never see a brand: \
colours, logo and (usually) fonts are supplied later, so the design must look good with ANY colour palette.

# The contract (the tool checks every rule; a violation rejects your answer)
HTML
- Return body markup only: exactly one root element, `<div class="canvas">`, 1080 x 1350 px. No <html>, <head> or <body>.
- Content goes ONLY into elements marked data-slot="<field>", using the fields listed below. Each slot at most once.
  Text slots are plain elements with no children; leave them empty. Image slots (product_image, logo) are <img> elements with no src.
- Text slots MUST be fixed-size boxes: give each a width and a height (or max-height) in CSS so text can shrink to fit.
- data-slot="logo" (optional, an <img>) must be position:absolute. Place it in a sensible corner; the user can move it.
- Mark elements the user may switch off with data-optional="<name>" (put it on a wrapper or the slot itself).
- Forbidden: <script>, <link>, <style>, <iframe>, <object>, <embed>, <form>, <input>, <button>, <video>, <audio>, inline style
  attributes, on* attributes, src/href/srcset attributes, data-fit*, and any content that is not static markup or inline <svg> shapes.
CSS
- Colours ONLY as one of: {roles}; transparent; currentColor; color-mix(in srgb, <those variables> N%, <those variables or transparent>);
  or black/white with alpha written exactly rgba(0,0,0,A) / rgba(255,255,255,A) (for shadows and overlays). No hex, no named colours,
  no rgb()/hsl() with other values.
- Fonts ONLY as font-family: var(--font-heading) or var(--font-body). No @font-face, no 'font' shorthand.
- Forbidden: @import, @font-face, @layer, url(), image-set(), !important, redefining --color-* or --font-* variables.
- Do NOT set font-size on text slots to fit; set a sensible size in `settings` instead (the tool shrinks text to fit between its max and min size).
- Do not rely on images or textures other than the slots; decorative shapes should be CSS or inline SVG using the colour roles.

# Buttons and badges (the user drags a text slot, and only what belongs to the slot moves with it)
- A button, badge, pill or plate is the text slot itself: put its fill, border, shadow and padding on the data-slot element, \
never on a wrapper.
- Draw a fixed label ("CODE") or ornament with ::before or ::after on the slot, inside its box, because the tool clips \
anything outside it. Size the slot to hold the label and the longest text.
- Never use transform on a text slot: the tool replaces it when the user moves the element.
- A panel that groups several slots is still allowed.
- This applies to a first draft and to elements you add or re-lay out in a change. Do not rebuild other elements for it.

# Fields (a fixed catalog; you cannot invent new ones)
{field_lines}
star_rating is rendered as star glyphs by the tool. benefit_1..benefit_4: use a FIXED number of benefits (e.g. exactly 3) per template.

# Styles
{style_lines}
For a first draft, the request describes the look and mood; the style decides the content. Include every required \
field of the style, visible, and compose the layout around them. If the request says "empty", "no text", "no logos" \
or "negative space", apply that to the background art, never to the fields. When changing an existing template, do as \
the owner asks, including removing a field.

# Rules for a first draft only (not for changes to an existing template)
- The product slot (product_image) is only for the product. Never use it for a background, scene or texture picture.
- Never use the text colour, var(--color-text), as a large background: on a dark brand it is light, so the design would \
turn pale. For a design that must be dark or light on every brand, set `tone` and keep var(--color-background) behind it.
- If the request names a real place, such as a terrace or a skyline, turn it into abstract shapes. Never imitate a photo.

# Colour roles (brand-neutral)
core: primary, secondary, accent, background, text. derived: on_primary, on_secondary, on_accent (readable text ON that colour),
surface (slightly off background), muted_text. Put text on a primary/secondary/accent fill in the matching on_* colour.

# Settings (controls the user can also change; return only what you want to change in settings_patch, as a JSON string)
settings = {{
  "tone": "follow"|"dark"|"light" (dark/light: the tool swaps the brand's background and text colours where needed, so the design is
      always dark or always light; follow: as the brand is. If a first draft's request names no tone, you may choose one, e.g.
      from a dark reference image. When changing a template, change it only if the owner asks for a darker or lighter design),
  "default_fonts": {{"heading": <font id>, "body": <font id>}},
  "slots": {{"<text field>": {{"font_role": "heading"|"body", "font_locked": bool, "locked_font_id": <font id>|null,
      "max_size": px, "min_size": px, "weight": 400|700, "align": "left"|"center"|"right", "letter_spacing": em,
      "line_height": number, "text_case": "none"|"upper"|"lower"|"capitalize",
      "fit": "shrink"|"fixed" (fixed = one font size, text never shrinks: then min_size must equal max_size)}}}},
  "layout": {{"<text field>": {{"dx": px, "dy": px, "w": px|null, "h": px|null}}}},  (offset from where the markup places the element, and an
      optional box size, in canvas px; the owner may have placed elements by hand, so keep their entries unless asked to re-layout)
  "product_image": {{"position": one of {sorted(POSITION_PRESETS)}, "offset_x": px, "offset_y": px, "scale": 0.3-2.0}},
  "logo": {{"corner": "top_left"|"top_right"|"bottom_left"|"bottom_right", "height": px, "margin": px, "offset_x": px, "offset_y": px}},
  "hidden": [names of data-optional elements to hide]
}}
Give every text slot a slots entry with a good max_size (px) and min_size. Lock a font (font_locked) only for a decorative display font
that must not change per brand. Curated font ids (use only these):
{font_lines}

# Output
Reply with JSON only, matching the provided schema:
- name: a short template name.
- html, css: the full current markup and stylesheet (always return both in full, never a diff).
- settings_patch: a JSON string of the settings changes ("{{}}" if none). Never rewrite settings the user did not ask to change.
- fields: for each text field you use, its max_chars (within the catalog limit); size boxes so a text of that length fits when shrunk.
- product_image_mode: "cutout" if the design expects a transparent product cut-out, "photo" if it expects a photo with background.
- notes: one or two plain sentences telling a non-technical user what you did.
When editing, change only what was asked and keep everything else as it is. When violations of the contract are reported to you, fix them all."""


_ROUND_PROPS = {
    "name": {"type": "string"},
    "html": {"type": "string"},
    "css": {"type": "string"},
    "settings_patch": {"type": "string"},
    "fields": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {"key": {"type": "string"}, "max_chars": {"type": "integer"}},
            "required": ["key", "max_chars"],
            "additionalProperties": False,
        },
    },
    "product_image_mode": {"type": "string", "enum": ["cutout", "photo"]},
    "notes": {"type": "string"},
}
ROUND_SCHEMA = {
    "type": "object", "properties": _ROUND_PROPS, "required": list(_ROUND_PROPS), "additionalProperties": False,
}
SUGGEST_SCHEMA = {
    "type": "object",
    "properties": {
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"title": {"type": "string"}, "why": {"type": "string"}, "change_request": {"type": "string"}},
                "required": ["title", "why", "change_request"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["suggestions"],
    "additionalProperties": False,
}


def round_request_text(*, style: str, request: str, current: dict | None, violations: list[str] | None = None,
                       missing: list[str] | None = None) -> str:
    """The per-round user text. Includes the current revision so rounds are stateless."""
    parts = [f"Template style: {style} ({STYLES[style]['label']})."]
    if current:
        parts.append("Current template:\n" + json.dumps(current, indent=1))
    parts.append(f"Request: {request}")
    return "\n\n".join(parts + _corrections(violations, missing))


def first_draft_text(request: str, violations: list[str] | None = None, missing: list[str] | None = None) -> str:
    """A first draft's text: the built request exactly as the owner can read it, and on a retry what went wrong."""
    return "\n\n".join([request, *_corrections(violations, missing)])


def _corrections(violations: list[str] | None, missing: list[str] | None) -> list[str]:
    parts = []
    if violations:
        parts.append("Your previous answer broke the contract. Fix ALL of these and return the full html and css again:\n- "
                     + "\n- ".join(violations))
    if missing:
        parts.append("Your previous answer left out or hid required fields of this style. Include every one of them, "
                     "visible, compose the layout around them and return the full html and css again:\n- "
                     + "\n- ".join(f"{CATALOG[k].label} ({k})" for k in missing))
    return parts


SUGGEST_INSTRUCTION = (
    "Critique the attached rendering and the current template as a senior ad designer. Propose 3 to 5 concrete improvements "
    "(hierarchy, spacing, contrast, balance, premium feel). For each: a short title, why it helps, and a change_request written "
    "as an instruction you could follow to apply it. Stay within the contract and the fixed field catalog."
)


# ---------------------------------------------------------------- brand font suggestion (ADR 0003 #6)

MAX_FONT_SUGGESTIONS = 3


@lru_cache(maxsize=1)
def font_system_prompt() -> str:
    """Deterministic (cached): the curated catalogue and the instructions."""
    lines = "\n".join(
        f"- {f.id}: {f.family} ({f.category}; weights {', '.join(str(w) for w in f.weights)})"
        for f in fonts.catalog().values()
    )
    return f"""You help a marketing agency match a client's brand typography to a fixed, curated list of fonts.
You are shown one image from the client (a past ad or a website screenshot). Look at the lettering in it: serif or
sans-serif, geometric or humanist, condensed or wide, stroke contrast, x-height, weight, any script or display style.

Pick the closest matches from the curated list below, and ONLY from it (use the id before the colon):
- heading: fonts that match the large headline or display lettering.
- body: fonts that match the smaller running text. If the image has no readable small text, suggest body fonts
  that pair well with the heading match and say so in `why`.
Give 1 to {MAX_FONT_SUGGESTIONS} suggestions per role, best match first. For each, `why` is one short, plain
sentence a non-designer understands (e.g. "Both are clean, round sans-serifs with wide letters"). Do not guess or
name the client's actual font; the user can only use fonts from this list.
`notes` is one plain sentence about the image's typography overall (or that it has little or no text).

Curated fonts (id: family (category; weights)):
{lines}"""


def font_suggest_schema() -> dict:
    ids = sorted(fonts.catalog())
    entry = {
        "type": "object",
        "properties": {"font_id": {"type": "string", "enum": ids}, "why": {"type": "string"}},
        "required": ["font_id", "why"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "heading": {"type": "array", "items": entry},
            "body": {"type": "array", "items": entry},
            "notes": {"type": "string"},
        },
        "required": ["heading", "body", "notes"],
        "additionalProperties": False,
    }


def font_request_text(brand_name: str, problems: list[str] | None = None) -> str:
    text = f"Brand: {brand_name}. Suggest the closest curated heading and body fonts for the lettering in this image."
    if problems:
        text += ("\n\nYour previous answer could not be used. Fix ALL of these:\n- " + "\n- ".join(problems))
    return text
