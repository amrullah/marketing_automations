from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import Browser, Playwright, sync_playwright

_IMAGES_JS = "[...document.images].map(i => ({src: i.currentSrc || i.src, ok: i.complete && i.naturalWidth > 0}))"
_FONTS_JS = "[...document.fonts].map(f => ({family: f.family, status: f.status}))"
_TIMEOUT_MS = 15_000


class RenderError(Exception):
    pass


@dataclass(frozen=True)
class FitResult:
    name: str
    fits: bool
    font_size: float


@dataclass(frozen=True)
class RenderReport:
    fit: list[FitResult]
    images: list[dict]
    fonts: list[dict]
    contrast: list[dict] = field(default_factory=list)


class Renderer:
    """One Chromium instance, reused for every render in a request."""

    def __init__(self) -> None:
        self._pw: Playwright | None = None
        self._browser: Browser | None = None

    def __enter__(self) -> "Renderer":
        try:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()
        except Exception as exc:
            self.__exit__(None, None, None)
            raise RenderError(f"Could not start the browser: {exc}") from exc
        return self

    def __exit__(self, *exc_info) -> None:
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._browser = self._pw = None

    def render(
        self, html_path: Path, png_path: Path, size: tuple[int, int], *, contrast: bool = False
    ) -> RenderReport:
        assert self._browser is not None, "Renderer must be used as a context manager"
        width, height = size
        context = self._browser.new_context(
            viewport={"width": width, "height": height}, device_scale_factor=1
        )
        try:
            # Only the tool's own file:// assets and data: URIs may load (ADR 0002 #1).
            context.route(
                "**/*",
                lambda route: route.continue_()
                if route.request.url.startswith(("file://", "data:", "about:"))
                else route.abort(),
            )
            page = context.new_page()
            page.set_default_timeout(_TIMEOUT_MS)
            page.goto(html_path.as_uri(), wait_until="load")
            page.evaluate("document.fonts.ready.then(() => true)")
            fit = [
                FitResult(r["name"], r["fits"], r["fontSize"])
                for r in page.evaluate("window.fitText()")
            ]
            images = page.evaluate(_IMAGES_JS)
            fonts = page.evaluate(_FONTS_JS)
            page.screenshot(path=str(png_path), clip={"x": 0, "y": 0, "width": width, "height": height})
            checks = page.evaluate("window.checkContrast()") if contrast else []
            return RenderReport(fit=fit, images=images, fonts=fonts, contrast=checks)
        except Exception as exc:
            raise RenderError(f"Render failed: {exc}") from exc
        finally:
            context.close()
