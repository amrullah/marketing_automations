"""Brand seed import and zip export/import (ADR 0003 #1, #9). The zip doubles as a backup."""

import io
import json
import zipfile
from pathlib import Path

from pydantic import ValidationError

from ..ai.images import InvalidImage, check_image
from ..brand.media import BrandInputError, check_logo, save_logo, save_reference
from ..brand.models import BrandColors, BrandFile, BrandFonts
from ..brand.svg import UnsafeSvg
from ..builder.colors import resolve
from ..builder.seed import SEEDS_DIR
from ..settings import Settings
from .brands import Brand, BrandRepository

BRAND_SEEDS_DIR = SEEDS_DIR / "brands"
FORMAT_VERSION = 1
_MAX_ZIP_BYTES = 30 * 1024 * 1024
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
_LOGO_EXT = (".svg", ".png", ".jpg", ".jpeg", ".webp")


class BrandImportError(Exception):
    """The uploaded brand file (or a seed) is not a valid brand export."""


def _validate(raw: dict) -> tuple[BrandFile, dict, dict]:
    """Same rules as the brand form: hex colours, overrides only on derived roles, curated font ids."""
    try:
        bf = BrandFile.model_validate(raw)
        colors = BrandColors.model_validate(bf.colors.model_dump())
        resolve(colors.core(), colors.overrides)
        fonts = BrandFonts.model_validate(bf.fonts)
    except (ValidationError, ValueError) as exc:
        raise BrandImportError(f"Not a valid brand file: {exc}") from exc
    return bf, colors.model_dump(), fonts.model_dump()


def ensure_brand_seeds(repo: BrandRepository, settings: Settings) -> None:
    """Import the committed seed brands (e.g. Pinespin) on first start, keeping their current look."""
    if not BRAND_SEEDS_DIR.is_dir():
        return
    for folder in sorted(p for p in BRAND_SEEDS_DIR.iterdir() if (p / "brand.json").is_file()):
        if repo.exists(folder.name):
            continue
        bf, colors, fonts = _validate(json.loads((folder / "brand.json").read_text(encoding="utf-8")))
        logo_file = folder / (bf.logo or "logo.svg")
        if logo_file.parent != folder or not logo_file.is_file():
            raise BrandImportError(f"Seed brand '{folder.name}' has no logo file")
        repo.create_draft(bf.name, brand_id=folder.name)
        logo_uri, _ = save_logo(settings, folder.name, logo_file.read_bytes())
        repo.add_revision(folder.name, source="seed", colors=colors, fonts=fonts, logo_uri=logo_uri,
                          note="Starter brand")


def export_brand(repo: BrandRepository, settings: Settings, brand_id: str) -> bytes:
    """The current revision only (history is not exported, as with templates)."""
    brand, rev = repo.get(brand_id), repo.current(brand_id)
    if rev is None:
        raise BrandInputError("Save the brand before exporting it")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("brand.json", json.dumps(
            {"format": FORMAT_VERSION, "name": brand.name, "colors": rev.colors, "fonts": rev.fonts}, indent=2))
        logo = settings.media_path(rev.logo_uri)
        z.write(logo, f"logo{logo.suffix}")
        if rev.reference_image_uri and settings.media_path(rev.reference_image_uri).is_file():
            ref = settings.media_path(rev.reference_image_uri)
            z.write(ref, f"reference{ref.suffix}")
    return buf.getvalue()


def import_brand(repo: BrandRepository, settings: Settings, data: bytes) -> Brand:
    """Untrusted input: validated like the form. Always creates a NEW active brand; never overwrites one."""
    if len(data) > _MAX_ZIP_BYTES:
        raise BrandImportError("The file is too large")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        if sum(i.file_size for i in z.infolist()) > _MAX_ZIP_BYTES * 2:
            raise BrandImportError("The file is too large when unpacked")
        raw = json.loads(z.read("brand.json"))
    except BrandImportError:
        raise
    except Exception as exc:  # bad zip, missing member, bad JSON
        raise BrandImportError(f"Not a valid brand file: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("format") != FORMAT_VERSION:
        raise BrandImportError("Unsupported brand file version")
    bf, colors, fonts = _validate(raw)

    names = z.namelist()
    logo_name = next((n for n in names if n.startswith("logo.") and Path(n).suffix.lower() in _LOGO_EXT), None)
    if logo_name is None:
        raise BrandImportError("The brand file has no logo")
    ref_name = next((n for n in names if n.startswith("reference.") and Path(n).suffix.lower() in _IMAGE_EXT), None)

    # Files are checked again before anything is created: the logo re-verified (SVG sanitised again), the
    # reference image verified.
    logo_bytes, ref_bytes = z.read(logo_name), z.read(ref_name) if ref_name else None
    try:
        check_logo(logo_bytes)
        if ref_bytes is not None:
            check_image(ref_bytes)
    except (BrandInputError, UnsafeSvg, InvalidImage) as exc:
        raise BrandImportError(f"The brand file's images are not valid: {exc}") from exc

    brand = repo.create_draft(bf.name.strip()[:80])
    logo_uri, _ = save_logo(settings, brand.id, logo_bytes)
    ref_uri = thumb = None
    if ref_bytes is not None:
        ref_uri, thumb = save_reference(settings, brand.id, ref_bytes)
    repo.add_revision(brand.id, source="import", colors=colors, fonts=fonts, logo_uri=logo_uri,
                      reference_image_uri=ref_uri, reference_thumb_uri=thumb, note="Imported")
    return repo.get(brand.id)
