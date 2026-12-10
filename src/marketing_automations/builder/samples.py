"""Built-in sample product images (cut-out and photo), generated deterministically with Pillow."""

from pathlib import Path

from PIL import Image, ImageDraw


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
    if not path.exists():
        (_cutout() if mode == "cutout" else _photo()).save(path, "PNG")
    return path
