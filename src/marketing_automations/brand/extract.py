"""Deterministic colour extraction and role suggestion (ADR 0003 #3). Pillow only; no AI, free, same result every time.

Pipeline: orient + drop transparent pixels -> optional crop -> downscale -> median-cut to 16 colours ->
merge near-identical colours (CIE Lab, ΔE76) -> drop tiny ones -> up to 10 swatches -> suggest the 5 core roles.
Every suggested role records where it came from: `image` (a swatch), `derived` (computed from other roles) or
`fallback` (a generic guess, e.g. black text), so the UI can flag the guesses.
"""

import io
import math
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from ..builder.colors import contrast_ratio, mix, to_hex

EXTRACTOR_VERSION = 1


@dataclass(frozen=True)
class Tuning:
    """Every knob in one place, to be tuned against real client images (ADR 0003, open points)."""

    colors: int = 16  # clusters the quantiser produces
    method: Image.Quantize = Image.Quantize.MEDIANCUT
    work_edge: int = 256  # long edge the image is shrunk to before quantising
    # Nearest-neighbour keeps real pixel colours; averaging filters invent in-between colours along every edge
    # (e.g. navy + white -> a grey-blue "secondary" that is not in the design).
    resample: Image.Resampling = Image.Resampling.NEAREST
    merge_delta_e: float = 10.0  # clusters closer than this (ΔE76) are one colour
    min_area: float = 0.005  # swatches under 0.5 % of the area are dropped
    max_swatches: int = 10
    neutral_chroma: float = 12.0  # Lab chroma below this = a grey/white/black
    accent_hue_gap: float = 30.0  # degrees between primary and accent hues
    secondary_mix: float = 0.8  # derived secondary: primary moved this far towards background
    border: float = 0.05  # outer ring used to find the background
    text_min_area: float = 0.01  # a text colour must cover at least 1 % of the area
    text_min_contrast: float = 4.5
    alpha_cutoff: int = 128  # pixels with alpha below this are ignored


TUNING = Tuning()


class ExtractionError(ValueError):
    """The image or crop cannot be used (readable as-is by a non-technical user)."""


# ---------------------------------------------------------------- colour maths

def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _f(t: float) -> float:
    return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    """sRGB (0-255) -> CIE Lab, D65 white point."""
    r, g, b = (_lin(c) for c in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    fx, fy, fz = _f(x), _f(y), _f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e76(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.dist(a, b)


def chroma(lab: tuple[float, float, float]) -> float:
    return math.hypot(lab[1], lab[2])


def hue(lab: tuple[float, float, float]) -> float:
    return math.degrees(math.atan2(lab[2], lab[1])) % 360


def hue_gap(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360
    return min(d, 360 - d)


# ---------------------------------------------------------------- image handling

def parse_crop(crop) -> tuple[float, float, float, float] | None:
    """Normalised [x0, y0, x1, y1] in 0..1, or None for the whole image."""
    if crop is None:
        return None
    try:
        x0, y0, x1, y1 = (float(v) for v in crop)
    except (TypeError, ValueError):
        raise ExtractionError("The selected area is not valid") from None
    if not all(0 <= v <= 1 for v in (x0, y0, x1, y1)) or x1 - x0 < 0.01 or y1 - y0 < 0.01:
        raise ExtractionError("The selected area is too small or outside the image")
    if (x0, y0, x1, y1) == (0, 0, 1, 1):
        return None
    return x0, y0, x1, y1


def open_oriented(data: bytes) -> Image.Image:
    """RGBA image with EXIF orientation applied (so crops match what the browser shows)."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            return ImageOps.exif_transpose(im).convert("RGBA")
    except (UnidentifiedImageError, OSError) as exc:
        raise ExtractionError("The uploaded file is not a readable image") from exc


def crop_image(im: Image.Image, crop: tuple[float, float, float, float] | None) -> Image.Image:
    if crop is None:
        return im
    w, h = im.size
    x0, y0, x1, y1 = crop
    box = (math.floor(x0 * w), math.floor(y0 * h), max(math.ceil(x1 * w), math.floor(x0 * w) + 1),
           max(math.ceil(y1 * h), math.floor(y0 * h) + 1))
    return im.crop(box)


def _working_image(im: Image.Image, t: Tuning) -> Image.Image:
    w, h = im.size
    scale = t.work_edge / max(w, h)
    if scale < 1:
        im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), t.resample)
    return im


# ---------------------------------------------------------------- extraction

@dataclass
class _Cluster:
    rgb: tuple[int, int, int]
    lab: tuple[float, float, float]
    count: int
    border: int = 0


def extract(data: bytes, crop=None, t: Tuning = TUNING) -> dict:
    """Swatches and suggested roles for one image. Pure function of (image bytes, crop, tuning)."""
    crop = parse_crop(crop)
    im = _working_image(crop_image(open_oriented(data), crop), t)
    w, h = im.size
    raw = im.tobytes()  # RGBA

    rgb_bytes, positions = bytearray(), []
    for p in range(w * h):
        r, g, b, a = raw[4 * p: 4 * p + 4]
        if a >= t.alpha_cutoff:
            rgb_bytes += bytes((r, g, b))
            positions.append(p)
    if not positions:
        raise ExtractionError("The image (or the selected area) is fully transparent")

    # Quantise only the opaque pixels, laid out as one row, so transparency never becomes a colour.
    strip = Image.frombytes("RGB", (len(positions), 1), bytes(rgb_bytes))
    q = strip.quantize(colors=t.colors, method=t.method, dither=Image.Dither.NONE)
    palette, indices = q.getpalette() or [], q.tobytes()

    bw, bh = max(1, round(w * t.border)), max(1, round(h * t.border))
    counts: dict[int, list[int]] = {}
    for idx, p in zip(indices, positions):
        x, y = p % w, p // w
        c = counts.setdefault(idx, [0, 0])
        c[0] += 1
        if x < bw or x >= w - bw or y < bh or y >= h - bh:
            c[1] += 1

    clusters = []
    for idx in sorted(counts, key=lambda i: (-counts[i][0], i)):
        rgb = tuple(palette[3 * idx: 3 * idx + 3])
        clusters.append(_Cluster(rgb, rgb_to_lab(rgb), *counts[idx]))

    # Merge near-identical colours into the larger one (it is the more representative pixel colour).
    merged: list[_Cluster] = []
    for c in clusters:
        near = next((m for m in merged if delta_e76(m.lab, c.lab) < t.merge_delta_e), None)
        if near:
            near.count += c.count
            near.border += c.border
        else:
            merged.append(_Cluster(c.rgb, c.lab, c.count, c.border))

    total = len(positions)
    kept = sorted((m for m in merged if m.count / total >= t.min_area), key=lambda m: -m.count)[: t.max_swatches]
    swatches = [{
        "hex": to_hex(m.rgb), "area": round(m.count / total, 4), "lightness": round(m.lab[0], 1),
        "chroma": round(chroma(m.lab), 1), "hue": round(hue(m.lab), 1), "neutral": chroma(m.lab) < t.neutral_chroma,
        "border": m.border,
    } for m in kept]

    roles = suggest_roles(swatches, t)
    for s in swatches:
        del s["border"]  # only needed to find the background
    return {"extractor_version": EXTRACTOR_VERSION, "crop": list(crop) if crop else None,
            "swatches": swatches, "roles": roles}


def _role(hex_: str, source: str, swatch: int | None = None) -> dict:
    return {"hex": hex_.upper(), "source": source, "swatch": swatch}


def suggest_roles(swatches: list[dict], t: Tuning = TUNING) -> dict:
    """Heuristic role suggestions (ADR 0003 #3). Expected to be partly wrong; the user corrects them."""
    if not swatches:
        raise ExtractionError("No colours were found in the image")
    idx = range(len(swatches))
    s = swatches

    # background: most of the outer border ring; else the largest swatch. A border that is entirely transparent
    # (a cut-out logo) has no background to find, so white is used and every swatch stays a brand candidate.
    transparent_edges = "border" in s[0] and not any(x["border"] for x in s)
    if transparent_edges:
        bg, bg_hex = None, "#FFFFFF"
        roles = {"background": _role(bg_hex, "fallback")}
    else:
        bg = max(idx, key=lambda i: (s[i].get("border", 0), s[i]["area"], -i))
        roles = {"background": _role(s[bg]["hex"], "image", bg)}
        bg_hex = s[bg]["hex"]

    # text: best contrast with the background among swatches covering at least 1 %.
    cands = [i for i in idx if i != bg and s[i]["area"] >= t.text_min_area]
    best = max(cands, key=lambda i: (round(contrast_ratio(bg_hex, s[i]["hex"]), 6), -i), default=None)
    if best is not None and contrast_ratio(bg_hex, s[best]["hex"]) >= t.text_min_contrast:
        roles["text"] = _role(s[best]["hex"], "image", best)
    else:
        bw = max(("#000000", "#FFFFFF"), key=lambda c: contrast_ratio(bg_hex, c))
        roles["text"] = _role(bw, "fallback")

    chromatic = [i for i in idx if i != bg and not s[i]["neutral"]]
    if not chromatic:
        # Monochrome brand: primary = darkest neutral that is not the text colour; accent = primary.
        text_i = roles["text"]["swatch"]
        neutrals = [i for i in idx if i not in (bg, text_i)]
        if neutrals:
            p = min(neutrals, key=lambda i: (s[i]["lightness"], i))
            roles["primary"] = _role(s[p]["hex"], "fallback", p)
        else:
            roles["primary"] = _role(roles["text"]["hex"], "fallback", text_i)
        roles["accent"] = _role(roles["primary"]["hex"], "fallback", roles["primary"]["swatch"])
        roles["secondary"] = _role(mix(roles["primary"]["hex"], bg_hex, t.secondary_mix), "derived")
        return _ordered(roles)

    # primary: the most "present" brand colour, area x chroma.
    p = max(chromatic, key=lambda i: (s[i]["area"] * s[i]["chroma"], -i))
    roles["primary"] = _role(s[p]["hex"], "image", p)

    # accent: vivid, a clearly different hue, used sparingly (small areas score higher).
    rest = [i for i in chromatic if i != p]
    score = lambda i: (s[i]["chroma"] * (1 - min(s[i]["area"], 0.5)), -i)  # noqa: E731
    gapped = [i for i in rest if hue_gap(s[i]["hue"], s[p]["hue"]) >= t.accent_hue_gap]
    a = max(gapped, key=score, default=None)
    if a is None:
        a = max(rest, key=score, default=None)
    roles["accent"] = _role(s[a]["hex"], "image", a) if a is not None else _role(s[p]["hex"], "fallback", p)

    # secondary: the next brand colour by area, else primary softened towards the background.
    sec = next((i for i in sorted(rest, key=lambda i: (-s[i]["area"], i)) if i != a), None)
    if sec is not None:
        roles["secondary"] = _role(s[sec]["hex"], "image", sec)
    else:
        roles["secondary"] = _role(mix(s[p]["hex"], bg_hex, t.secondary_mix), "derived")
    return _ordered(roles)


def _ordered(roles: dict) -> dict:
    return {r: roles[r] for r in ("primary", "secondary", "accent", "background", "text")}
