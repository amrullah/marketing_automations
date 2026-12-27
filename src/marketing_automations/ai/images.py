"""Image intake for AI calls (ADR 0002 #9): verify, size-limit, shrink to a 1024 px long edge."""

import base64
import io

from PIL import Image, UnidentifiedImageError

from ..settings import Settings

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_EDGE = 1024
_EXT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class InvalidImage(Exception):
    pass


class UnsupportedImage(InvalidImage):
    """A real image, but not JPEG, PNG or WEBP."""


def check_image(data: bytes) -> str:
    """Verify a real JPEG/PNG/WEBP within the size limit; return its file extension."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImage("The image is larger than 5 MB")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
            fmt = img.format
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidImage("The uploaded file is not a readable image") from exc
    if fmt not in _EXT:
        raise UnsupportedImage("The image must be a JPEG, PNG or WEBP file")
    return _EXT[fmt]


def shrink(data: bytes) -> bytes:
    """PNG bytes with the long edge at most MAX_EDGE (what the AI sees)."""
    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("RGB") if img.mode not in ("RGB", "RGBA") else img
        img.thumbnail((MAX_EDGE, MAX_EDGE))
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()


def save_reference(settings: Settings, template_id: str, data: bytes) -> tuple[str, str]:
    """Store the original and the shrunk copy under templates/<id>/; return both media-relative URIs."""
    ext = check_image(data)
    uri, thumb = f"templates/{template_id}/reference{ext}", f"templates/{template_id}/reference_small.png"
    settings.media_path(uri).parent.mkdir(parents=True, exist_ok=True)
    settings.media_path(uri).write_bytes(data)
    settings.media_path(thumb).write_bytes(shrink(data))
    return uri, thumb


THUMB_EDGE = 320


def thumbnail(data: bytes) -> bytes:
    """JPEG grid thumbnail with the long edge at most THUMB_EDGE (library cards)."""
    with Image.open(io.BytesIO(data)) as img:
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            flat = Image.new("RGB", img.size, "white")
            flat.paste(img, mask=img.getchannel("A"))
            img = flat
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.thumbnail((THUMB_EDGE, THUMB_EDGE))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=82)
        return out.getvalue()


def save_library_reference(settings: Settings, reference_id: str, data: bytes) -> tuple[str, str, str]:
    """Write original, 1024 px AI copy and thumbnail under references/<id>/; return their media-relative URIs."""
    ext = check_image(data)
    uris = (f"references/{reference_id}/original{ext}", f"references/{reference_id}/ai.png",
            f"references/{reference_id}/thumb.jpg")
    settings.media_path(uris[0]).parent.mkdir(parents=True, exist_ok=True)
    settings.media_path(uris[0]).write_bytes(data)
    settings.media_path(uris[1]).write_bytes(shrink(data))
    settings.media_path(uris[2]).write_bytes(thumbnail(data))
    return uris


def image_block(png: bytes) -> dict:
    """A provider-neutral image for an AI message. Each adapter converts it (ADR 0011 #5)."""
    return {"type": "image", "media_type": "image/png", "data": base64.standard_b64encode(png).decode()}
