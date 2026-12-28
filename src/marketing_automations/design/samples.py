"""Built-in sample content: product images (generated deterministically with Pillow) and text values."""

import os
import uuid
from pathlib import Path

from PIL import Image, ImageDraw

from .fields import CATALOG, sample_text
from .models import Manifest, TemplateSettings


def _cutout() -> Image.Image:
    img = Image.new("RGBA", (900, 700), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((50, 100, 850, 600), radius=60, fill=(120, 72, 40, 255))
    d.rounded_rectangle((90, 140, 810, 560), radius=40, outline=(220, 180, 120, 255), width=6)
    return img


def _photo() -> Image.Image:
    img = Image.new("RGB", (1200, 900))
    d = ImageDraw.Draw(img)
    for y in range(900):  # soft vertical gradient background
        t = y / 900
        d.line([(0, y), (1200, y)], fill=(int(226 - 40 * t), int(214 - 44 * t), int(196 - 50 * t)))
    d.rounded_rectangle((250, 220, 950, 700), radius=60, fill=(120, 72, 40))
    d.rounded_rectangle((290, 260, 910, 660), radius=40, outline=(220, 180, 120), width=6)
    return img


def sample_product(mode: str, dest_dir: Path) -> Path:
    """Write (if missing) and return the sample image for 'cutout' or 'photo'."""
    if mode not in ("cutout", "photo"):
        raise ValueError(f"Unknown product image mode {mode!r}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / f"sample_{mode}.png"
    if not path.exists():  # written aside and moved, so a parallel draft never reads half a file
        part = dest_dir / f".sample_{mode}-{uuid.uuid4().hex}.png"
        (_cutout() if mode == "cutout" else _photo()).save(part, "PNG")
        os.replace(part, path)
    return path


def sample_values(manifest: Manifest, settings: TemplateSettings, mode: str) -> dict[str, str]:
    hidden = set(settings.hidden)
    values = {}
    for spec in manifest.fields:
        if CATALOG[spec.key].kind == "image" or spec.key in hidden:
            continue
        values[spec.key] = sample_text(spec.key, mode, spec.max_chars or CATALOG[spec.key].default_max)
    return values
