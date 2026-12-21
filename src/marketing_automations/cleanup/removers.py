"""What every background removal method looks like, and how it may fail (ADR 0010 #3)."""

from typing import Protocol

from PIL import Image


class RemovalFailed(Exception):
    """The method could not do it. The message is shown to the owner as it is."""


class RemoverUnavailable(RemovalFailed):
    """The method is not set up on this machine."""


class AlreadyTransparent(Exception):
    """There is no background to remove."""


class BackgroundRemover(Protocol):
    key: str           # what the browser sends back
    label: str         # shown in the dropdown
    note: str | None   # shown while this method is selected

    def unavailable_reason(self) -> str | None:
        """Why the method cannot run now, or None."""
        ...

    def remove(self, image: Image.Image) -> Image.Image:
        """The RGB image as RGBA with a transparent background. Raises RemovalFailed with a plain message."""
        ...
