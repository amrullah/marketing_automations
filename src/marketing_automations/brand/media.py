"""Brand files under media_root/brands/<id>/ (ADR 0003 #1, #3, #7).

Files are content-addressed (`logo-<sha256[:16]>.<ext>`) and never overwritten or deleted, so every old
revision still resolves.
"""

import hashlib
import io

from PIL import Image, UnidentifiedImageError

from ..ai.images import MAX_EDGE, check_image
from ..settings import Settings
from .extract import open_oriented
from .svg import sanitise_svg

LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_MAX_EDGE = 4000
_LOGO_EXT = {"PNG": ".png", "WEBP": ".webp", "JPEG": ".jpg"}


class BrandInputError(ValueError):
    """Bad user input for a brand (readable as-is by a non-technical user)."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _write_once(settings: Settings, uri: str, data: bytes) -> None:
    path = settings.media_path(uri)
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def display_copy(data: bytes) -> bytes:
    """PNG with EXIF orientation applied and a long edge of at most 1024 px: shown in the UI, sent to the AI."""
    im = open_oriented(data)
    im.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
    if im.getextrema()[3][0] == 255:  # fully opaque: drop alpha to keep the file small
        im = im.convert("RGB")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def thumb_uri_for(reference_uri: str) -> str:
    stem = reference_uri.rsplit(".", 1)[0]
    return f"{stem}-1024.png"


def save_reference(settings: Settings, brand_id: str, data: bytes) -> tuple[str, str]:
    """Store the original (≤ 5 MB JPEG/PNG/WEBP) and its 1024 px copy; return both media-relative URIs."""
    ext = check_image(data)  # raises InvalidImage
    uri = f"brands/{brand_id}/reference-{_sha(data)}{ext}"
    thumb = thumb_uri_for(uri)
    _write_once(settings, uri, data)
    if not settings.media_path(thumb).is_file():
        _write_once(settings, thumb, display_copy(data))
    return uri, thumb


def looks_like_svg(data: bytes) -> bool:
    # Raster formats start with binary magic bytes, never "<".
    head = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n")
    return head.startswith(b"<") and b"<svg" in data[:4096]


def check_logo(data: bytes) -> tuple[bytes, str, list[str]]:
    """Verify (raster) or sanitise (SVG) a logo without storing it: (bytes to store, extension, what was removed)."""
    if looks_like_svg(data):
        clean = sanitise_svg(data)  # raises UnsafeSvg
        return clean.data, ".svg", clean.removed
    else:
        if len(data) > LOGO_MAX_BYTES:
            raise BrandInputError("The logo is larger than 2 MB")
        try:
            with Image.open(io.BytesIO(data)) as img:
                fmt, size = img.format, img.size
                img.verify()
        except (UnidentifiedImageError, OSError) as exc:
            raise BrandInputError("The logo is not a readable image (use SVG, PNG, WEBP or JPEG)") from exc
        if fmt not in _LOGO_EXT:
            raise BrandInputError("The logo must be an SVG, PNG, WEBP or JPEG file")
        if max(size) > LOGO_MAX_EDGE:
            raise BrandInputError(f"The logo is larger than {LOGO_MAX_EDGE} px on one side")
        return data, _LOGO_EXT[fmt], []


def save_logo(settings: Settings, brand_id: str, data: bytes) -> tuple[str, list[str]]:
    """Check a logo, store it, and return (uri, what was removed from an SVG)."""
    payload, ext, removed = check_logo(data)
    uri = f"brands/{brand_id}/logo-{_sha(payload)}{ext}"
    _write_once(settings, uri, payload)
    return uri, removed


def check_brand_file(settings: Settings, brand_id: str | None, uri: str | None, kind: str) -> str:
    """A stored logo/reference URI the client sent back must be one of ours, and must exist."""
    if not uri:
        raise BrandInputError(f"The {kind} is missing")
    parts = uri.split("/")
    if (len(parts) != 3 or parts[0] != "brands" or not parts[2].startswith(f"{kind}-")
            or (brand_id is not None and parts[1] != brand_id)):
        raise BrandInputError(f"Unknown {kind} file")
    try:
        path = settings.media_path(uri)
    except ValueError:
        raise BrandInputError(f"Unknown {kind} file") from None
    if not path.is_file():
        raise BrandInputError(f"The {kind} file was not found; upload it again")
    return uri

