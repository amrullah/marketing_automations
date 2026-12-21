"""The secondary method: the free nobg service (ADR 0010 #5). API: https://nobg.akshit.io/docs/api/"""

import io

import httpx
from PIL import Image

from .removers import RemovalFailed

URL = "https://api.nobg.akshit.io/api/v1/remove-background"
_TIMEOUT = 60  # seconds

_LIMITS = {
    "rate_limited": "The outside service takes 5 images a minute. Wait a minute and try again, or use Main.",
    "daily_limit_reached": "The daily limit is used up. Try again tomorrow or use Main.",
    "monthly_limit_reached": "The outside service's monthly limit, shared by all its users, is used up. Use Main.",
}
_BAD_IMAGE = {"invalid_request", "invalid_image", "unsupported_format", "payload_too_large"}
_DOWN = "The outside service is not working right now. Try again later or use Main."


def _error_code(response: httpx.Response) -> str | None:
    try:
        return response.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return None


class NobgRemover:
    key, label = "secondary", "Secondary (external API)"
    note = "The image is sent to an outside service (nobg)."

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def unavailable_reason(self) -> str | None:
        return None

    def remove(self, image: Image.Image) -> Image.Image:
        body = io.BytesIO()
        image.save(body, "PNG")
        try:
            with httpx.Client(transport=self._transport, timeout=_TIMEOUT) as client:
                # A generic file name: no client or product name leaves the machine. No retry: failed attempts count.
                response = client.post(URL, files={"image": ("image.png", body.getvalue(), "image/png")},
                                       data={"format": "png"})
        except httpx.HTTPError as exc:
            raise RemovalFailed(_DOWN) from exc
        if response.status_code != 200:
            code = _error_code(response)
            if code in _BAD_IMAGE:
                raise RemovalFailed("The outside service could not read this image. Use Main.")
            raise RemovalFailed(_LIMITS.get(code, _DOWN))
        try:
            with Image.open(io.BytesIO(response.content)) as result:
                return result.convert("RGBA")
        except (OSError, Image.DecompressionBombError) as exc:
            raise RemovalFailed(_DOWN) from exc
