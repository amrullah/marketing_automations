"""Background removal for one image, whatever the method. Stores nothing (ADR 0010 #3)."""

import io
import logging

from PIL import Image, ImageOps

from ..ai.images import InvalidImage, check_image
from .removers import AlreadyTransparent, BackgroundRemover, RemovalFailed, RemoverUnavailable

log = logging.getLogger(__name__)

# Below this share of clear pixels an image still has a background (rounded corners, a stray pixel).
_CLEAR_SHARE = 0.05
_CLEAR_ALPHA = 16


def has_transparent_background(image: Image.Image) -> bool:
    if not image.has_transparency_data:
        return False
    counts = image.convert("RGBA").getchannel("A").histogram()
    return sum(counts[:_CLEAR_ALPHA]) / sum(counts) >= _CLEAR_SHARE


def _open(data: bytes) -> Image.Image:
    try:
        check_image(data)
        with Image.open(io.BytesIO(data)) as image:
            return ImageOps.exif_transpose(image)
    except Image.DecompressionBombError as exc:
        raise InvalidImage("The image has too many pixels") from exc
    except OSError as exc:  # the header is fine but the file is cut off
        raise InvalidImage("The uploaded file is not a readable image") from exc


def _on_white(image: Image.Image) -> Image.Image:
    """Transparent pixels hide an arbitrary colour, often black, that a method would take for content."""
    if not image.has_transparency_data:
        return image.convert("RGB")
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", rgba.size, "white")
    flat.paste(rgba, mask=rgba.getchannel("A"))
    return flat


def remove_background(data: bytes, remover: BackgroundRemover) -> bytes:
    """PNG bytes with a transparent background."""
    image = _open(data)
    if has_transparent_background(image):
        raise AlreadyTransparent("This image already has a transparent background. Nothing was changed.")
    if reason := remover.unavailable_reason():
        raise RemoverUnavailable(reason)
    try:
        result = remover.remove(_on_white(image))
    except RemovalFailed as exc:
        log.warning("Background removal (%s) failed: %s", remover.key, exc)
        raise
    except Exception as exc:
        log.exception("Background removal (%s) crashed", remover.key)
        raise RemovalFailed("The background could not be removed. The image is unchanged.") from exc
    out = io.BytesIO()
    result.convert("RGBA").save(out, "PNG")
    return out.getvalue()
